import os, sys, hmac, hashlib, time, tempfile
os.environ.setdefault("DATABASE_URL", "sqlite:///" + os.path.join(tempfile.mkdtemp(), "t.db"))
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from fastapi.testclient import TestClient
import app.main as m
from app.database import init_db
init_db()

KEY = "k" * 40

def link(exp, key=KEY):
    return f"{exp}." + hmac.new(key.encode(), f"preview.{exp}".encode(), hashlib.sha256).hexdigest()

def test_preview_link(monkeypatch):
    monkeypatch.setenv("PREVIEW_PASSWORD", "pw-for-test"); monkeypatch.setenv("COPY_TARGET_IS_PREVIEW", "1"); monkeypatch.setenv("PREVIEW_LINK_SECRET", KEY)
    c = TestClient(m.app, base_url="https://testserver")
    assert c.get("/dashboard").status_code == 401                      # staging stays locked
    good = link(int(time.time()) + 3600)
    r = c.get("/preview/start?t=" + good)
    assert r.status_code == 200 and "cb_preview" in r.headers.get("set-cookie", "") and r.headers["cache-control"] == "no-store"
    assert c.get("/dashboard").status_code == 200                      # the cookie opens staging in this browser
    for bad in (link(int(time.time()) - 5), link(int(time.time()) + 30 * 86400), link(int(time.time()) + 3600, "x" * 40), "garbage", ""):
        assert TestClient(m.app).get("/preview/start?t=" + bad).status_code == 403
    monkeypatch.setenv("COPY_TARGET_IS_PREVIEW", "0")                   # never on production
    assert TestClient(m.app).get("/preview/start?t=" + good).status_code in (401, 403)
    monkeypatch.setenv("COPY_TARGET_IS_PREVIEW", "1"); monkeypatch.setenv("PREVIEW_LINK_SECRET", "short")
    assert TestClient(m.app).get("/preview/start?t=" + good).status_code == 403
