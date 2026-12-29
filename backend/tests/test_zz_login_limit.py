"""Guessing passwords is slowed down, without locking the owner out from another connection."""
import os, tempfile, time, uuid
os.environ.setdefault("DATABASE_URL", "sqlite:///" + os.path.join(tempfile.mkdtemp(), "t.db"))
from fastapi.testclient import TestClient
import app.main as m
from app.database import init_db
init_db(); C = TestClient(m.app)

def test_wrong_passwords_are_limited_and_the_right_one_works_elsewhere(monkeypatch):
    m._FAILS.clear(); e = f"lim-{uuid.uuid4().hex[:8]}@example.invalid"; assert C.post("/api/signup", json={"email": e, "password": "right-pass-1", "name": "L", "company_name": "L"}).status_code == 200
    ip = {"v": "1.1.1.1"}; monkeypatch.setattr(m, "_ip", lambda r: ip["v"]); go = lambda p: C.post("/api/login", json={"email": e, "password": p}).status_code
    assert [go("nope-nope") for _ in range(7)] == [401] * 7 and go("right-pass-1") == 200          # a success starts the count again
    assert [go("nope-nope") for _ in range(8)] == [401] * 8 and go("right-pass-1") == 429
    ip["v"] = "2.2.2.2"; assert go("right-pass-1") == 200
    ip["v"] = "1.1.1.1"; now = time.time(); monkeypatch.setattr(time, "time", lambda: now + 901); assert go("right-pass-1") == 200
    m._FAILS.clear()

def test_an_unknown_address_gets_the_same_answer():
    m._FAILS.clear(); r = C.post("/api/login", json={"email": "nobody@example.invalid", "password": "x" * 9}); assert r.status_code == 401 and r.json()["detail"] == "Invalid credentials"; m._FAILS.clear()
