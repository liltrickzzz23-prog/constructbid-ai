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


def test_document_upload_limits():
    import uuid
    c = TestClient(m.app)
    e = f"docs-{uuid.uuid4().hex[:6]}@example.test"
    tok = c.post("/api/signup", json={"email": e, "password": "docpass123", "name": "D", "company_name": "Docs Co"}).json()["token"]
    h = {"Authorization": "Bearer " + tok}
    assert c.post("/api/documents", headers=h, json={"name": "cap", "file_data": "QUJD", "file_type": "application/pdf"}).json()["ok"]
    assert c.post("/api/documents", headers=h, json={"name": "big", "file_data": "A" * 14_000_001, "file_type": "application/pdf"}).status_code == 413
    assert c.post("/api/documents", headers=h, json={"name": "exe", "file_data": "QUJD", "file_type": "application/x-msdownload"}).status_code == 415


def test_legal_pages_draft_only(monkeypatch):
    monkeypatch.delenv("PREVIEW_PASSWORD", raising=False)
    monkeypatch.setenv("COPY_TARGET_IS_PREVIEW", "0"); monkeypatch.delenv("LEGAL_PAGES_LIVE", raising=False)
    c = TestClient(m.app)
    assert c.get("/terms").status_code == 404 and c.get("/privacy").status_code == 404     # production: off until approved
    assert "/terms" not in c.get("/").text
    monkeypatch.setenv("COPY_TARGET_IS_PREVIEW", "1")
    for p, t in (("/terms", "Terms of Service"), ("/privacy", "Privacy Policy")):
        r = c.get(p); assert r.status_code == 200 and t in r.text and "Draft for review" in r.text and "noindex" in r.text
    assert 'href="/terms"' in c.get("/").text
