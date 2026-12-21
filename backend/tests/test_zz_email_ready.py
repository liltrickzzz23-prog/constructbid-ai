"""Launch readiness for customer email: switching the email switch on never releases a backlog or a duplicate, and the
billing emails go out once per subscription event through the same switch."""
import os, asyncio, uuid, tempfile
os.environ.setdefault("DATABASE_URL", "sqlite:///" + os.path.join(tempfile.mkdtemp(), "t.db"))
import app.main as m
import app.email_out as EMAIL
from app.database import init_db, SessionLocal, Company, User, SentItem, EmailLog
init_db()

class _Resp:
    status_code = 200
    def json(self): return {"id": "em_1"}
    text = ""

def _client(calls):
    class C:
        def __init__(self, *a, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def post(self, url, headers=None, json=None): calls.append(json); return _Resp()
    return C

def _company():
    cid = "co-mail-" + uuid.uuid4().hex[:6]
    se = SessionLocal()
    se.add(Company(id=cid, name="Mail Test Co", plan_status="trial", notify_enabled=True, notify_email="owner@mailtest.example"))
    se.add(User(id="u-" + cid, email=cid + "@mailtest.example", password_hash="!", name="Owner", company_id=cid))
    se.commit(); se.close()
    return {"id": cid, "name": "Mail Test Co", "notify_enabled": True, "notify_email": "owner@mailtest.example"}

def test_switching_email_on_sends_no_backlog_and_no_duplicates(monkeypatch):
    calls = []
    monkeypatch.setattr(EMAIL.httpx, "AsyncClient", _client(calls)); monkeypatch.setenv("RESEND_API_KEY", "re_test")
    monkeypatch.setattr(m.FIT, "email_order", lambda opps, company: list(opps))
    monkeypatch.setattr(m.TPL, "notification", lambda c, opps, **k: ("s", "<p>" + ",".join(o["id"] for o in opps) + "</p>", "t"))
    monkeypatch.setattr(m.TPL, "digest", lambda c, opps, label, **k: ("s", "<p>" + ",".join(o["id"] for o in opps) + "</p>", "t"))
    co = _company()
    old = [{"id": f"old-{i}", "sam_notice_id": f"old-{i}"} for i in range(5)]
    monkeypatch.setenv("CUSTOMER_EMAIL_MODE", "off")
    assert asyncio.run(m.send_notif(co, old[:2])) == "suppressed_off"
    assert asyncio.run(m.send_opportunity_digest(co, old, "today")) == "suppressed_off"
    assert calls == []
    monkeypatch.setenv("CUSTOMER_EMAIL_MODE", "on")
    assert asyncio.run(m.send_notif(co, old[:2])) is None                 # already handled while off: never sent later
    assert asyncio.run(m.send_opportunity_digest(co, old, "today")) is None
    assert calls == []
    new = [{"id": "new-1", "sam_notice_id": "new-1"}]
    assert asyncio.run(m.send_notif(co, old[:2] + new)) == "sent"
    assert len(calls) == 1 and "new-1" in calls[0]["html"] and "old-0" not in calls[0]["html"]
    assert asyncio.run(m.send_notif(co, new)) is None                     # the same opportunity is never alerted twice
    assert len(calls) == 1

def test_billing_emails_once_and_behind_the_switch(monkeypatch):
    calls = []
    monkeypatch.setattr(EMAIL.httpx, "AsyncClient", _client(calls)); monkeypatch.setenv("RESEND_API_KEY", "re_test")
    co = _company()
    monkeypatch.setenv("CUSTOMER_EMAIL_MODE", "off")
    assert asyncio.run(m.send_billing(co["id"], "billing_started", "sub_1", amt=9900)) == "suppressed_off" and calls == []
    monkeypatch.setenv("CUSTOMER_EMAIL_MODE", "on")
    assert asyncio.run(m.send_billing(co["id"], "billing_started", "sub_1", amt=9900)) is None   # recorded while off
    assert asyncio.run(m.send_billing(co["id"], "billing_cancelled", "sub_1", until="February 1, 2027")) == "sent"
    assert asyncio.run(m.send_billing(co["id"], "billing_cancelled", "sub_1")) is None
    assert asyncio.run(m.send_billing(co["id"], "billing_started", "sub_2", amt=9900)) == "sent"
    assert len(calls) == 2
    started = calls[1]["html"]
    assert "$99 a month" in started and "Manage billing" in started and "14 days" in started and "renews automatically" in started
    assert "Unsubscribe" not in started                                   # transactional

def test_templates_render():
    for f in (lambda: m.TPL.subscription_started("Co", 29900, "c"), lambda: m.TPL.subscription_cancelled("Co", "March 3, 2027", "c"),
              lambda: m.TPL.payment_failed("Co", "c")):
        s, h, t = f(); assert s and "<" in h and t
