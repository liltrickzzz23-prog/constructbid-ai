"""Staging only: a verified, byte-exact copy of every production table into a separate schema of the PREVIEW
database (its own volume). Used because Railway's own backups need the Pro plan.

Safety:
- Production is opened READ ONLY; nothing is written to it.
- Only runs where COPY_TARGET_IS_PREVIEW=1, and refuses if source and target are the same database.
- Writes only to schema BACKUP_SCHEMA in the preview database; the preview reset script only drops public tables.
- Each table is copied with COPY (exact bytes) and verified: row count and an order-independent checksum of every
  row must match production. Any mismatch exits non-zero.
"""
import os, sys, hashlib
from datetime import datetime, timezone
import psycopg

def norm(u):
    for p in ("postgresql+psycopg://", "postgres://"):
        if u.startswith(p): u = "postgresql://" + u[len(p):]
    return u

def ident(c):
    i = c.info; return (i.host, i.port, i.dbname)

def q(name): return '"' + name.replace('"', '""') + '"'

CHECK = "SELECT count(*), coalesce(md5(string_agg(md5(t::text), '' ORDER BY md5(t::text))), '') FROM {} t"

def main():
    if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": sys.exit("[BACKUP] not the preview environment. Refusing.")
    src_url, dst_url = os.environ.get("SOURCE_DATABASE_URL", ""), os.environ.get("DATABASE_URL", "")
    if not src_url or not dst_url: sys.exit("[BACKUP] database URLs missing.")
    schema = os.environ.get("BACKUP_SCHEMA") or ("prod_backup_" + datetime.now(timezone.utc).strftime("%Y%m%d_%H%M"))
    with psycopg.connect(norm(src_url)) as s, psycopg.connect(norm(dst_url)) as d:
        if ident(s) == ident(d): sys.exit("[BACKUP] source and target are the same database. Refusing.")
        s.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")   # one consistent, read-only snapshot
        tables = [r[0] for r in s.execute("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename")]
        d.execute(f"CREATE SCHEMA {q(schema)}")
        d.execute(f"CREATE TABLE {q(schema)}._backup_info (tbl text, rows bigint, checksum text, taken_at timestamptz default now())")
        bad = []; total = 0
        for t in tables:
            cols = s.execute("SELECT a.attname, format_type(a.atttypid, a.atttypmod) FROM pg_attribute a "
                             "WHERE a.attrelid = %s::regclass AND a.attnum > 0 AND NOT a.attisdropped ORDER BY a.attnum", (f"public.{q(t)}",)).fetchall()
            d.execute(f"CREATE TABLE {q(schema)}.{q(t)} (" + ", ".join(f"{q(c)} {typ}" for c, typ in cols) + ")")
            with s.cursor().copy(f"COPY public.{q(t)} TO STDOUT") as out, d.cursor().copy(f"COPY {q(schema)}.{q(t)} FROM STDIN") as inp:
                for chunk in out: inp.write(chunk)
            n1, h1 = s.execute(CHECK.format(f"public.{q(t)}")).fetchone()
            n2, h2 = d.execute(CHECK.format(f"{q(schema)}.{q(t)}")).fetchone()
            ok = n1 == n2 and h1 == h2
            d.execute(f"INSERT INTO {q(schema)}._backup_info (tbl, rows, checksum) VALUES (%s, %s, %s)", (t, n2, h2))
            print(f"[BACKUP] {t}: production {n1} rows, backup {n2} rows, checksums {'match' if h1 == h2 else 'DIFFER'}", flush=True)
            total += n2
            if not ok: bad.append(t)
        seqs = s.execute("SELECT sequencename, last_value FROM pg_sequences WHERE schemaname='public'").fetchall()
        d.execute(f"CREATE TABLE {q(schema)}._sequences (name text, last_value bigint)")
        for name, v in seqs: d.execute(f"INSERT INTO {q(schema)}._sequences VALUES (%s, %s)", (name, v))
        if bad:
            d.rollback(); sys.exit(f"[BACKUP] FAILED verification for {bad}. Nothing kept.")
        prev = d.execute("SELECT nspname FROM pg_namespace WHERE nspname LIKE 'prod_backup_%%' AND nspname <> %s ORDER BY nspname DESC LIMIT 1", (schema,)).fetchone()
        if prev:
            old = dict((t, (n, h)) for t, n, h in d.execute(f"SELECT tbl, rows, checksum FROM {q(prev[0])}._backup_info"))
            new = dict((t, (n, h)) for t, n, h in d.execute(f"SELECT tbl, rows, checksum FROM {q(schema)}._backup_info"))
            diff = sorted(t for t in set(old) | set(new) if old.get(t) != new.get(t))
            print(f"[BACKUP] compared with previous backup {prev[0]}: tables_identical={len(set(old) & set(new)) - len([t for t in diff if t in old and t in new])} differing={diff}", flush=True)
        d.commit()
        print(f"[BACKUP] VERIFIED schema={schema} tables={len(tables)} rows={total} sequences={len(seqs)}", flush=True)

if __name__ == "__main__":
    main()
