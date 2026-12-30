import os, sys, importlib, uuid, json
os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/cb_harden.db"); os.environ.setdefault("JWT_SECRET", "test-secret"); os.environ["DISABLE_SCHEDULER"] = "1"; os.environ["CUSTOMER_EMAIL_MODE"] = "off"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import pytest, jwt
from fastapi.testclient import TestClient
from app import harden as H, signin
from app.main import app, JWT_SECRET
from app.database import SessionLocal, User
GOOD = "maple-anchor-river"
@pytest.fixture(autouse=True)
def fresh(): H._ups.clear(); signin._hits.clear(); [os.environ.pop(k, None) for k in list(os.environ) if k.startswith("HARDEN_")]; yield; [os.environ.pop(k, None) for k in list(os.environ) if k.startswith("HARDEN_")]; os.environ.update(HARDEN_SIGNUP="0", HARDEN_PASSWORD="0")
from app.database import Base, engine; Base.metadata.create_all(engine)
c = TestClient(app)
def up(ip="10.0.0.1", pw=GOOD, email=None):
    e = email or f"t{uuid.uuid4().hex[:8]}@example.com"; return e, c.post("/api/signup", json={"email": e, "password": pw, "company_name": "Test Co Fictional", "name": "T"}, headers={"x-real-ip": ip})
A = lambda t: {"Authorization": "Bearer " + t}

def test_signup_limits_one_connection_and_not_another():
    assert [up()[1].status_code for _ in range(6)] == [200] * 5 + [429]; assert up("10.0.0.2")[1].status_code == 200
def test_signup_total_for_a_day():
    H._ups["*"] = [__import__("time").time()] * 100; assert up("10.0.0.9")[1].status_code == 429
def test_a_refused_password_does_not_use_up_a_signup():
    for _ in range(9): assert up(pw="short")[1].status_code == 400
    assert up()[1].status_code == 200
@pytest.mark.parametrize("pw,ok", [("short", 0), ("password123", 0), ("aaaaaaaaaaaa", 0), ("testcofictional", 0), (GOOD, 1), ("x" * 80, 0)])
def test_password_rules(pw, ok): assert (up(pw=pw)[1].status_code == 200) == bool(ok)
def test_password_change_ends_other_sessions_and_keeps_this_one():
    e, r = up(); a = r.json()["token"]; b = c.post("/api/login", json={"email": e, "password": GOOD}).json()["token"]
    assert c.get("/api/me", headers=A(b)).status_code == 200
    n = c.post("/api/update-account", json={"password": "another-good-phrase"}, headers=A(a)).json()["token"]
    assert c.get("/api/me", headers=A(n)).status_code == 200 and c.get("/api/me", headers=A(b)).status_code == 401 and c.get("/api/me", headers=A(a)).status_code == 401
    assert c.post("/api/login", json={"email": e, "password": "another-good-phrase"}).status_code == 200
def test_a_removed_member_is_out_at_once():
    e, r = up(); a = r.json()["token"]; m = f"m{uuid.uuid4().hex[:6]}@example.com"; i = c.post("/api/invite-member", json={"email": m, "password": GOOD + "x"}, headers=A(a)).json()["id"]
    t = c.post("/api/login", json={"email": m, "password": GOOD + "x"}).json()["token"]; assert c.get("/api/opportunities", headers=A(t)).status_code == 200
    c.post("/api/remove-member", json={"member_id": i}, headers=A(a)); assert c.get("/api/opportunities", headers=A(t)).status_code == 401
def test_sessions_from_before_the_release_still_work():
    e, r = up(); u = r.json()["user"]; old = jwt.encode({"user_id": u["id"], "company_id": u["company_id"], "exp": 4102444800}, JWT_SECRET, algorithm="HS256"); assert c.get("/api/me", headers=A(old)).status_code == 200
def test_body_limits():
    e, r = up(); t = A(r.json()["token"]); big = "x" * (3 << 20)
    assert c.post("/api/content-snippets", json={"title": big}, headers=t).status_code == 413
    assert c.post("/api/documents", json={"name": "d", "file_data": big}, headers=t).status_code == 200
    assert c.post("/api/documents", json={"name": "d", "file_data": "x" * (17 << 20)}, headers=t).status_code == 413
    def lie():
        for _ in range(40): yield b"y" * 65536
    assert c.post("/api/login", content=lie()).status_code == 413
def test_document_count(monkeypatch):
    monkeypatch.setattr(H, "MAX_DOCS", 2); e, r = up(); t = A(r.json()["token"]); assert [c.post("/api/documents", json={"name": "d"}, headers=t).status_code for _ in range(3)] == [200, 200, 400]
def test_no_public_docs_and_no_framing():
    assert [c.get(p).status_code for p in ("/docs", "/redoc", "/openapi.json")] == [404] * 3; h = c.get("/").headers; assert h["x-frame-options"] == "DENY" and "frame-ancestors" in h["content-security-policy"]
def test_each_part_switches_off_alone():
    os.environ["HARDEN_PASSWORD"] = "0"; assert up(pw="sixsix")[1].status_code == 200; os.environ["HARDEN_SIGNUP"] = "0"; assert all(up()[1].status_code == 200 for _ in range(8))
def test_webhook_body_reaches_the_handler_unchanged(): assert c.post("/api/webhooks/resend", content=b'{"a":1}').status_code == 401
