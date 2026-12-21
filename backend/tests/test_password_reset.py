"""Forgot password: a one-hour, one-time link, the same answer for unknown addresses, and the email switch respected."""
import os, re, uuid
from fastapi.testclient import TestClient
import app.main as m
from app.database import init_db, SessionLocal, EmailLog, PasswordReset
init_db()
client = TestClient(m.app)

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

def test_email_switch_off_suppresses_the_reset_email(monkeypatch):
    monkeypatch.setenv("CUSTOMER_EMAIL_MODE", "off")
    email = _signup()
    client.post("/api/password/forgot", json={"email": email})
    se = SessionLocal()
    try:
        row = se.query(EmailLog).filter(EmailLog.kind == "password_reset").order_by(EmailLog.created_at.desc()).first()
        assert row and row.status == "suppressed_off"
    finally: se.close()
