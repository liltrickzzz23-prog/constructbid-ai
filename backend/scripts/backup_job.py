"""Encrypted database backup and isolated restore test.

  python -m scripts.backup_job backup     dump every table (exact COPY bytes + types) with a checksum manifest, encrypt with the
                                         passphrase in BACKUP_PASSPHRASE (age scrypt), upload to R2 (daily/, plus monthly/ on the 1st)
  python -m scripts.backup_job restore    download the newest backup, decrypt with BACKUP_PASSPHRASE, restore into a scratch
                                         schema of RESTORE_DATABASE_URL (never the live database), verify every table against
                                         the manifest, then drop the scratch schema
  python -m scripts.backup_job demo       both, with a throwaway passphrase generated in memory and no upload (staging proof)

Source database: BACKUP_SOURCE_URL (production, opened READ ONLY). Keep a copy of BACKUP_PASSPHRASE in a password manager:
without it the backups cannot be opened (that is the point).
Any failure exits non-zero and raises an admin alert (when ALERT_* settings are present). Nothing secret is printed.
"""
import os, sys, io, json, tarfile, hashlib, gzip, time, asyncio
from datetime import datetime, timezone, timedelta
import psycopg

def out(*a): print("[BACKUP]", *a, flush=True)

def norm(u):
    for p in ("postgresql+psycopg://", "postgres://"):
        if u.startswith(p): u = "postgresql://" + u[len(p):]
    return u

def q(n): return '"' + n.replace('"', '""') + '"'
CHECK = "SELECT count(*), coalesce(md5(string_agg(md5(t::text), '' ORDER BY md5(t::text))), '') FROM {} t"

def dump(src_url):
    """Returns (tar.gz bytes, manifest). Table data streams through temporary files so memory stays small."""
    import tempfile
    manifest = {"taken_at": datetime.now(timezone.utc).isoformat(), "tables": {}}
    with tempfile.TemporaryFile() as tf:
        with psycopg.connect(norm(src_url)) as s, tarfile.open(fileobj=tf, mode="w:gz") as tar:
            s.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")      # one consistent snapshot
            for (t,) in s.execute("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename").fetchall():
                cols = s.execute("SELECT a.attname, format_type(a.atttypid, a.atttypmod) FROM pg_attribute a WHERE a.attrelid=%s::regclass "
                                 "AND a.attnum>0 AND NOT a.attisdropped ORDER BY a.attnum", (f"public.{q(t)}",)).fetchall()
                with tempfile.TemporaryFile() as data:
                    with s.cursor().copy(f"COPY public.{q(t)} TO STDOUT") as cp:
                        for chunk in cp: data.write(chunk)
                    size = data.tell(); data.seek(0)
                    n, h = s.execute(CHECK.format(f"public.{q(t)}")).fetchone()
                    manifest["tables"][t] = {"rows": n, "checksum": h, "columns": cols}
                    ti = tarfile.TarInfo(f"data/{t}.copy"); ti.size = size; tar.addfile(ti, data)
            mj = json.dumps(manifest).encode(); ti = tarfile.TarInfo("manifest.json"); ti.size = len(mj); tar.addfile(ti, io.BytesIO(mj))
        tf.seek(0); blob = tf.read()
    return blob, manifest

def encrypt(blob, pw):
    from pyrage import passphrase
    return passphrase.encrypt(blob, pw)

def decrypt(blob, pw):
    from pyrage import passphrase
    return passphrase.decrypt(blob, pw)

def _pw():
    pw = os.environ.get("BACKUP_PASSPHRASE", "")
    if len(pw) < 32: fail("backup_failed", "BACKUP_PASSPHRASE is missing or shorter than 32 characters")
    return pw

def _same_db(a, b):
    from urllib.parse import urlparse
    pa, pb = urlparse(norm(a or "")), urlparse(norm(b or ""))
    return bool(a and b) and (pa.hostname, pa.port or 5432, pa.path) == (pb.hostname, pb.port or 5432, pb.path)

def restore_and_verify(tar_bytes, restore_url):
    """Restore into a fresh scratch schema and compare every table with the manifest. Never touches public tables.
    Safeguards: the restore target can never be the production database, and the scratch schema name can't collide."""
    src = os.environ.get("BACKUP_SOURCE_URL") or os.environ.get("SOURCE_DATABASE_URL", "")
    if _same_db(restore_url, src) and os.environ.get("COPY_TARGET_IS_PREVIEW") != "1":
        raise SystemExit("[BACKUP] refusing to restore into the production database; restore tests run against staging only")
    if _same_db(restore_url, src): raise SystemExit("[BACKUP] restore target is the backup source; refusing")
    schema = "restore_test_" + datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    with tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r:gz") as tar:
        manifest = json.loads(tar.extractfile("manifest.json").read())
        with psycopg.connect(norm(restore_url)) as d:
            d.execute(f"CREATE SCHEMA {q(schema)}")
            bad = []
            try:
                for t, meta in manifest["tables"].items():
                    d.execute(f"CREATE TABLE {q(schema)}.{q(t)} (" + ", ".join(f"{q(c)} {typ}" for c, typ in meta["columns"]) + ")")
                    with d.cursor().copy(f"COPY {q(schema)}.{q(t)} FROM STDIN") as cp: cp.write(tar.extractfile(f"data/{t}.copy").read())
                    n, h = d.execute(CHECK.format(f"{q(schema)}.{q(t)}")).fetchone()
                    ok = n == meta["rows"] and h == meta["checksum"]
                    out(f"restore {t}: {n}/{meta['rows']} rows, checksum {'match' if h == meta['checksum'] else 'DIFFERS'}")
                    if not ok: bad.append(t)
            finally:
                d.execute(f"DROP SCHEMA {q(schema)} CASCADE"); d.commit()
    return bad, manifest

def _r2():
    """S3-compatible storage. A Railway bucket (BACKUP_S3_* referencing the bucket's own variables) or Cloudflare R2 (R2_*)."""
    import boto3
    from botocore.config import Config
    if os.environ.get("BACKUP_S3_ENDPOINT"):
        return boto3.client("s3", endpoint_url=os.environ["BACKUP_S3_ENDPOINT"], aws_access_key_id=os.environ["BACKUP_S3_ACCESS_KEY_ID"],
                            aws_secret_access_key=os.environ["BACKUP_S3_SECRET_ACCESS_KEY"], region_name=os.environ.get("BACKUP_S3_REGION") or "auto",
                            config=Config(s3={"addressing_style": os.environ.get("BACKUP_S3_ADDRESSING", "virtual")}))
    return boto3.client("s3", endpoint_url=f"https://{os.environ['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com",
                        aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"], aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"], region_name="auto")

def _bucket():
    return os.environ.get("BACKUP_S3_BUCKET") or os.environ["R2_BUCKET"]

def prune(s3, bucket, now=None, dry=False):
    """Retention in code too, so it holds even without bucket lifecycle rules: daily/ 35 days, monthly/ 400 days. hold/ is never touched.
    dry=True only reports what would be removed at `now`."""
    now = now or datetime.now(timezone.utc); gone = 0
    for prefix, days in (("daily/", 35), ("monthly/", 400)):
        for o in s3.list_objects_v2(Bucket=bucket, Prefix=prefix).get("Contents", []):
            if (now - o["LastModified"]).days > days:
                if not dry: s3.delete_object(Bucket=bucket, Key=o["Key"])
                gone += 1
    return gone

async def _alert(kind, msg):
    try:
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        from app.database import SessionLocal
        from app import sync as SYNC
        se = SessionLocal()
        try: await SYNC.alert(se, kind, msg)
        finally: se.close()
    except Exception as e:
        out(f"alert could not be recorded ({type(e).__name__})")

def fail(kind, msg):
    out("FAILED:", msg); asyncio.run(_alert(kind, msg)); sys.exit(1)

def retention_report(s3, bucket):
    now = datetime.now(timezone.utc)
    objs = {p: s3.list_objects_v2(Bucket=bucket, Prefix=p).get("Contents", []) for p in ("daily/", "monthly/", "hold/")}
    out("stored:", {p: len(v) for p, v in objs.items()}, "| cleanup dry run (nothing deleted now): " + ", ".join(
        f"in {d} days removes {prune(s3, bucket, now + timedelta(days=d), dry=True)}" for d in (0, 34, 36, 401)))

def main():
    mode = (sys.argv[1] if len(sys.argv) > 1 else "").lower()
    out(f"{mode or 'no mode'} starting")
    src = os.environ.get("BACKUP_SOURCE_URL") or os.environ.get("SOURCE_DATABASE_URL", "")
    t0 = time.time()
    if mode == "demo":
        if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": sys.exit("[BACKUP] demo runs in staging only")
        import secrets
        pw = secrets.token_urlsafe(48)                                    # throwaway, in memory only
        tarb, man = dump(src); enc = encrypt(tarb, pw)
        out(f"dump {len(man['tables'])} tables, {sum(v['rows'] for v in man['tables'].values())} rows, {len(tarb)/1e6:.1f} MB compressed, "
            f"{len(enc)/1e6:.1f} MB encrypted, {time.time()-t0:.0f}s")
        try:
            decrypt(enc, secrets.token_urlsafe(48)); out("WRONG KEY DECRYPTED: encryption check failed"); sys.exit(1)
        except Exception: out("a different passphrase cannot decrypt it: ok")
        if not enc.startswith(b"age-encryption.org/v1") or b"usr-" in enc or b"manifest.json" in enc: out("encrypted file check FAILED"); sys.exit(1)
        out("file is age-encrypted and shows no table names or user ids: ok")
        bad, _ = restore_and_verify(decrypt(enc, pw), os.environ["DATABASE_URL"])
        if bad: out("RESTORE VERIFICATION FAILED:", bad); sys.exit(1)
        out(f"DEMO PASSED: encrypted backup restored into an isolated scratch schema, every table verified, scratch schema dropped ({time.time()-t0:.0f}s)")
        return
    if mode == "backup":
        pw = _pw()
        try:
            tarb, man = dump(src); enc = encrypt(tarb, pw)
            day = datetime.now(timezone.utc); key = f"daily/{day:%Y-%m-%d}.tar.gz.age"; s3 = _r2(); bucket = _bucket()
            rows = sum(v["rows"] for v in man["tables"].values())
            prev = sorted(s3.list_objects_v2(Bucket=bucket, Prefix="daily/").get("Contents", []), key=lambda o: o["LastModified"])
            if prev:
                pm = s3.head_object(Bucket=bucket, Key=prev[-1]["Key"]).get("Metadata", {})
                prows = int(pm.get("rows") or 0)
                if prows and rows < prows * 0.8:
                    # Something deleted a lot of data. Keep this backup, but also keep the previous one where the 35-day cleanup can't reach it.
                    s3.copy_object(Bucket=bucket, CopySource={"Bucket": bucket, "Key": prev[-1]["Key"]}, Key="hold/" + prev[-1]["Key"].split("/", 1)[1])
                    asyncio.run(_alert("backup_shrank", f"Tonight's backup has {rows} rows, down from {prows}. The previous backup was copied to hold/ and is kept until removed by hand."))
            s3.put_object(Bucket=bucket, Key=key, Body=enc, Metadata={"tables": str(len(man["tables"])), "rows": str(rows), "sha256": hashlib.sha256(enc).hexdigest()})
            if day.day == 1: s3.put_object(Bucket=bucket, Key=f"monthly/{day:%Y-%m}.tar.gz.age", Body=enc)
            head = s3.head_object(Bucket=bucket, Key=key)
            if head["ContentLength"] != len(enc): fail("backup_failed", f"uploaded size mismatch for {key}")
            removed = prune(s3, bucket)
            out(f"removed {removed} backups past their retention") if removed else None
            out(f"uploaded {key}: {len(enc)/1e6:.1f} MB, {len(man['tables'])} tables, {sum(v['rows'] for v in man['tables'].values())} rows in {time.time()-t0:.0f}s")
        except SystemExit: raise
        except Exception as e:
            fail("backup_failed", f"nightly backup failed: {type(e).__name__}")
        return
    if mode == "restore":
        try:
            s3 = _r2(); bucket = _bucket()
            objs = s3.list_objects_v2(Bucket=bucket, Prefix="daily/").get("Contents", [])
            if not objs: fail("restore_test_failed", "no backups found in R2")
            newest = max(objs, key=lambda o: o["LastModified"])
            age_h = (datetime.now(timezone.utc) - newest["LastModified"]).total_seconds() / 3600
            if age_h > 30: fail("backup_stale", f"newest backup {newest['Key']} is {age_h:.0f} hours old")
            enc = s3.get_object(Bucket=bucket, Key=newest["Key"])["Body"].read()
            bad, man = restore_and_verify(decrypt(enc, _pw()), os.environ["RESTORE_DATABASE_URL"])
            if bad: fail("restore_test_failed", f"restore of {newest['Key']} did not match its manifest for {bad}")
            out(f"restore test passed for {newest['Key']} ({age_h:.0f}h old), {len(man['tables'])} tables verified in {time.time()-t0:.0f}s")
            retention_report(s3, bucket)
        except SystemExit: raise
        except Exception as e:
            fail("restore_test_failed", f"weekly restore test failed: {type(e).__name__}")
        return
    if mode == "retention-check":
        retention_report(_r2(), _bucket()); return
    if mode == "alert-test":
        fail("backup_monitor_test", "Test of the backup failure alert. No action needed: this confirms a failed backup or restore test reaches you.")
    sys.exit("usage: backup | restore | retention-check | alert-test | demo")

if __name__ == "__main__":
    main()
