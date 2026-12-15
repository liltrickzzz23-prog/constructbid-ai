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
