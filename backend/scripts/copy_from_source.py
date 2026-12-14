"""One-time copy of a source database into this environment's database, for preview environments.

    SOURCE_DATABASE_URL=<production url> DATABASE_URL=<preview url> python -m scripts.copy_from_source

Safety:
- The source is opened in a READ ONLY transaction, so nothing can be written to it.
- Refuses to run if source and target are the same database.
- Only runs when COPY_TARGET_IS_PREVIEW=1 is set on the service, so it can never run on the live app.
- Only copies into an empty target (no users yet), unless COPY_FORCE=1. Runs as a pre-deploy
  step, so later deploys of the preview skip the copy instead of overwriting test changes.
"""
import os, sys
from sqlalchemy import create_engine, text, inspect, select
from sqlalchemy.engine import make_url
from app.database import Base, engine as target_engine, init_db

def norm(u):
    if u.startswith("postgres://"): u = u.replace("postgres://", "postgresql+psycopg://", 1)
    elif u.startswith("postgresql://"): u = u.replace("postgresql://", "postgresql+psycopg://", 1)
    return u

def ident(u):
    x = make_url(u); return (x.host, x.port, x.database)

def main():
    src = os.environ.get("SOURCE_DATABASE_URL", "")
    if not src:
        print("[COPY] No SOURCE_DATABASE_URL set, skipping."); return
    if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1":
        sys.exit("[COPY] COPY_TARGET_IS_PREVIEW=1 is not set. Refusing.")
    if target_engine is None:
        sys.exit("[COPY] DATABASE_URL is not set.")
    src = norm(src)
    if ident(src) == ident(str(target_engine.url)):
        sys.exit("[COPY] Source and target are the same database. Refusing.")
    init_db()
    with target_engine.connect() as t:
        n = t.execute(text("SELECT count(*) FROM users")).scalar()
    if n and os.environ.get("COPY_FORCE") != "1":
        print(f"[COPY] Target already has {n} users. Skipping copy."); return
    source_engine = create_engine(src, pool_pre_ping=True)
    tables = list(Base.metadata.sorted_tables)
    insp = inspect(source_engine)
    with source_engine.connect() as s, target_engine.begin() as t:
        if source_engine.dialect.name == "postgresql":
            s.execute(text("SET TRANSACTION READ ONLY"))
        for tbl in reversed(tables):
            t.execute(tbl.delete())
        for tbl in tables:
            src_cols = {c["name"] for c in insp.get_columns(tbl.name)} if insp.has_table(tbl.name) else set()
            cols = [c for c in tbl.columns if c.name in src_cols]
            if not cols:
                print(f"[COPY] {tbl.name}: not in source, skipped"); continue
            rows = s.execute(select(*cols)).mappings().all()
            if rows:
                t.execute(tbl.insert(), [dict(r) for r in rows])
            print(f"[COPY] {tbl.name}: {len(rows)} rows")
    print("[COPY] Done.")

if __name__ == "__main__":
    main()
