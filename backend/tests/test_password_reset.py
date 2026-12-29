"""Forgot password: a one-hour, one-time link, the same answer for unknown addresses, and the email switch respected."""
import os, re, uuid
import pytest
os.environ["RESET_INLINE"] = "1"
from fastapi.testclient import TestClient
import app.main as m
from app.database import init_db, SessionLocal, EmailLog, PasswordReset
init_db()
client = TestClient(m.app)

@pytest.fixture(autouse=True)
def reset_mail_on(monkeypatch):
    """Reset mail is off unless switched on. These tests are about it being on, with a stand-in for the mail service."""
    monkeypatch.setenv("RESET_EMAIL_WHEN_OFF", "1")

def _signup():
    email = f"reset-{uuid.uuid4().hex[:6]}@example.test"
    r = client.post("/api/signup", json={"email": email, "password": "oldpass123", "name": "R", "company_name": "Reset Co"})
    assert r.status_code == 200
    return email

def test_forgot_then_reset_once(monkeypatch):
    email = _signup()
    sent = {}
    async def fake_send(kind, to, subject, html, text=None, company_id=None, **kw):
        sent.update(kind=kind, to=to, text=text); return "suppressed_off"
    monkeypatch.setattr(m.EMAIL, "send_customer", fake_send)
    r = client.post("/api/password/forgot", json={"email": email.upper()})
    assert r.status_code == 200 and sent["kind"] == "password_reset" and sent["to"] == email
    tok = re.search(r"#reset=([\w-]+)", sent["text"]).group(1)
    se = SessionLocal()
    try: assert se.get(PasswordReset, tok) is None        # only a hash of the token is stored
    finally: se.close()
    assert client.post("/api/password/reset", json={"token": tok, "new_password": "short"}).status_code == 400
    r = client.post("/api/password/reset", json={"token": tok, "new_password": "newpass123"})
    assert r.status_code == 200 and r.json()["token"]
    assert client.post("/api/login", json={"email": email, "password": "newpass123"}).status_code == 200
    assert client.post("/api/login", json={"email": email, "password": "oldpass123"}).status_code == 401
    assert client.post("/api/password/reset", json={"token": tok, "new_password": "another123"}).status_code == 400   # once only

def test_unknown_address_gets_the_same_answer_and_no_email(monkeypatch):
    called = []
    async def fake_send(*a, **k): called.append(a); return "sent"
    monkeypatch.setattr(m.EMAIL, "send_customer", fake_send)
    r = client.post("/api/password/forgot", json={"email": "nobody-here@example.test"})
    assert r.status_code == 200 and "If that email has an account" in r.json()["message"] and not called

class _Resp:
    status_code = 200
    def json(self): return {"id": "sim-" + uuid.uuid4().hex[:8]}

def _simulated_resend(monkeypatch):
    """Simulated delivery: the real send path runs, but the HTTP call to Resend is captured instead of made."""
    sent = []
    class FakeClient:
        def __init__(self, *a, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def post(self, url, headers=None, json=None):
            sent.append({"url": url, "to": json["to"], "subject": json["subject"], "text": json.get("text", "")}); return _Resp()
    monkeypatch.setattr(m.EMAIL.httpx, "AsyncClient", FakeClient)
    monkeypatch.setenv("RESEND_API_KEY", "re_simulated")
    return sent

def _logrow(kind):
    se = SessionLocal()
    try: return se.query(EmailLog).filter(EmailLog.kind == kind).order_by(EmailLog.created_at.desc()).first()
    finally: se.close()

def test_requested_reset_is_delivered_while_customer_email_is_off_and_nothing_else_is(monkeypatch):
    monkeypatch.setenv("CUSTOMER_EMAIL_MODE", "off")
    sent = _simulated_resend(monkeypatch)
    m._RESET_IP_HITS.clear()
    email = _signup()
    client.post("/api/password/forgot", json={"email": email})
    assert len(sent) == 1 and sent[0]["to"] == [email] and _logrow("password_reset").status != "suppressed_off"
    tok = re.search(r"#reset=([\w-]+)", sent[0]["text"]).group(1)
    assert client.post("/api/password/reset", json={"token": tok, "new_password": "brandnew123"}).status_code == 200
    assert client.post("/api/password/reset", json={"token": tok, "new_password": "again12345"}).status_code == 400
    # any other customer email is still suppressed, even if a caller asks for the exception
    import asyncio
    st = asyncio.run(m.EMAIL.send_customer("digest", email, "Digest", "<p>x</p>", "x", requested_reset=True))
    assert st == "suppressed_off" and len(sent) == 1

def test_kill_switch_and_expiry(monkeypatch):
    monkeypatch.setenv("CUSTOMER_EMAIL_MODE", "off"); monkeypatch.setenv("RESET_EMAIL_WHEN_OFF", "0")
    sent = _simulated_resend(monkeypatch); m._RESET_IP_HITS.clear()
    email = _signup()
    client.post("/api/password/forgot", json={"email": email})
    assert not sent and _logrow("password_reset").status == "suppressed_off"
    se = SessionLocal()
    try:
        u = se.query(m.User).filter(m.User.email == email).first()
        import hashlib, datetime as dt
        tok = "expired-" + uuid.uuid4().hex
        se.add(PasswordReset(id=hashlib.sha256(tok.encode()).hexdigest(), user_id=u.id, expires_at=dt.datetime.utcnow() - dt.timedelta(minutes=1))); se.commit()
    finally: se.close()
    assert client.post("/api/password/reset", json={"token": tok, "new_password": "brandnew123"}).status_code == 400

def test_rate_limits_and_same_answer(monkeypatch):
    monkeypatch.setenv("CUSTOMER_EMAIL_MODE", "off")
    sent = _simulated_resend(monkeypatch); m._RESET_IP_HITS.clear()
    email = _signup()
    answers = {client.post("/api/password/forgot", json={"email": email}).json()["message"] for _ in range(5)}
    answers.add(client.post("/api/password/forgot", json={"email": "nobody-" + uuid.uuid4().hex[:6] + "@example.test"}).json()["message"])
    assert len(answers) == 1                    # known and unknown addresses get the same answer
    assert len(sent) == 3                       # at most three links per account per hour
    m._RESET_IP_HITS.clear()
    for i in range(12): client.post("/api/password/forgot", json={"email": f"x{i}-{uuid.uuid4().hex[:4]}@example.test"})
    assert len(m._RESET_IP_HITS.get("testclient", [])) == 10   # the eleventh and later requests from one IP are dropped

def _login(email, pw):
    r = client.post("/api/login", json={"email": email, "password": pw}); assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}

def test_reset_ends_every_other_session_and_bad_tokens_fail(monkeypatch):
    monkeypatch.setenv("CUSTOMER_EMAIL_MODE", "off")
    sent = _simulated_resend(monkeypatch); m._RESET_IP_HITS.clear()
    email = _signup()
    laptop = _login(email, "oldpass123"); phone = _login(email, "oldpass123")
    assert client.get("/api/me", headers=laptop).status_code == 200 and client.get("/api/me", headers=phone).status_code == 200
    client.post("/api/password/forgot", json={"email": email})
    tok = re.search(r"#reset=([\w-]+)", sent[-1]["text"]).group(1)
    assert client.post("/api/password/reset", json={"token": tok[:-2] + "xx", "new_password": "brandnew123"}).status_code == 400   # wrong token
    r = client.post("/api/password/reset", json={"token": tok, "new_password": "brandnew123"}); assert r.status_code == 200
    fresh = {"Authorization": "Bearer " + r.json()["token"]}
    m._SV.clear()
    assert client.get("/api/me", headers=laptop).status_code == 401 and client.get("/api/me", headers=phone).status_code == 401   # old sessions end
    assert client.get("/api/me", headers=fresh).status_code == 200
    assert client.post("/api/login", json={"email": email, "password": "oldpass123"}).status_code == 401
    assert client.post("/api/password/reset", json={"token": tok, "new_password": "another123"}).status_code == 400      # reused link
    # changing the password in settings keeps this device signed in and ends the others
    other = _login(email, "brandnew123")
    r = client.post("/api/account/password", headers=fresh, json={"current_password": "brandnew123", "new_password": "third12345"})
    assert r.status_code == 200 and r.json()["token"]
    m._SV.clear()
    assert client.get("/api/me", headers={"Authorization": "Bearer " + r.json()["token"]}).status_code == 200
    assert client.get("/api/me", headers=other).status_code == 401 and client.get("/api/me", headers=fresh).status_code == 401
