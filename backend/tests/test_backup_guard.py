"""Backups can never be restored over the production database."""
import pytest
from scripts import backup_job as B

def test_restore_never_targets_the_production_database(monkeypatch):
    prod = "postgresql://u:p@prod.internal:5432/railway"
    monkeypatch.setenv("BACKUP_SOURCE_URL", prod); monkeypatch.delenv("COPY_TARGET_IS_PREVIEW", raising=False)
    with pytest.raises(SystemExit): B.restore_and_verify(b"", prod)
    with pytest.raises(SystemExit): B.restore_and_verify(b"", "postgres://other:x@prod.internal/railway")   # same server and database, other login
    monkeypatch.setenv("COPY_TARGET_IS_PREVIEW", "1")
    with pytest.raises(SystemExit): B.restore_and_verify(b"", prod)
    assert not B._same_db(prod, "postgresql://u:p@staging.internal:5432/railway")

def test_passphrase_encryption_round_trip_and_wrong_passphrase():
    blob = b"x" * 5000; pw = "p" * 48
    enc = B.encrypt(blob, pw)
    assert enc.startswith(b"age-encryption.org/v1") and B.decrypt(enc, pw) == blob
    with pytest.raises(Exception): B.decrypt(enc, "q" * 48)

def test_retention_keeps_recent_and_held_backups(monkeypatch):
    moto = pytest.importorskip("moto")
    import boto3
    from datetime import datetime, timezone, timedelta
    with moto.mock_aws():
        s3 = boto3.client("s3", region_name="us-east-1"); s3.create_bucket(Bucket="cb-test")
        for k in ("daily/old.age", "daily/new.age", "monthly/2025-01.age", "hold/old.age"): s3.put_object(Bucket="cb-test", Key=k, Body=b"x")
        later = datetime.now(timezone.utc) + timedelta(days=36)
        assert B.prune(s3, "cb-test", now=later) == 2          # both daily files are now past 35 days; monthly and hold stay
        keys = sorted(o["Key"] for o in s3.list_objects_v2(Bucket="cb-test")["Contents"])
        assert keys == ["hold/old.age", "monthly/2025-01.age"]

def test_storage_client_prefers_railway_bucket(monkeypatch):
    monkeypatch.setenv("BACKUP_S3_ENDPOINT", "https://t3.storageapi.dev"); monkeypatch.setenv("BACKUP_S3_ACCESS_KEY_ID", "a")
    monkeypatch.setenv("BACKUP_S3_SECRET_ACCESS_KEY", "b"); monkeypatch.setenv("BACKUP_S3_BUCKET", "cb-backups")
    c = B._r2(); assert c.meta.endpoint_url == "https://t3.storageapi.dev" and B._bucket() == "cb-backups"
