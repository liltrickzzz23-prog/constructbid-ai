"""Subscription lifecycle, MOCKED: Stripe's API calls are replaced with stand-ins, but webhooks go through Stripe's real
signature verification (stripe.Webhook.construct_event) with a test signing secret. No Stripe account, keys or charges."""
import os, json, time, hmac, hashlib, uuid
from datetime import datetime, timedelta
import pytest
from fastapi.testclient import TestClient
import app.main as m
import app.database as D
from app.database import Company, CompanyAccess, StripeEvent
D.init_db()
client = TestClient(m.app)
SECRET = "whsec_test_" + uuid.uuid4().hex

class Obj(dict):
    __getattr__ = dict.get

@pytest.fixture
def stripe_mock(monkeypatch):
    calls = {"customers": [], "sessions": [], "portal": []}
    monkeypatch.setattr(m, "STRIPE_SECRET", "sk_test_mock"); monkeypatch.setattr(m, "STRIPE_PRICE_ID", "price_mock")
    monkeypatch.setattr(m, "STRIPE_WEBHOOK_SECRET", SECRET)
    def cust(**k): calls["customers"].append(k); return Obj(id="cus_" + uuid.uuid4().hex[:10])
    def sess(**k): calls["sessions"].append(k); return Obj(id="cs_mock", url="https://checkout.stripe.test/cs_mock")
    def portal(**k): calls["portal"].append(k); return Obj(url="https://billing.stripe.test/p_mock")
    monkeypatch.setattr(m.stripe.Customer, "create", cust)
    monkeypatch.setattr(m.stripe.checkout.Session, "create", sess)
    monkeypatch.setattr(m.stripe.billing_portal.Session, "create", portal)
    async def no_match(*a, **k): return None
    monkeypatch.setattr(m, "match_one_company", no_match)
    return calls

def signup():
    email = f"bill-{uuid.uuid4().hex[:6]}@example.test"
    r = client.post("/api/signup", json={"email": email, "password": "billpass123", "name": "B", "company_name": "Billing Test Co"})
    assert r.status_code == 200
    j = r.json(); return {"Authorization": "Bearer " + j["token"]}, j["user"]["company_id"]

def send(event, secret=SECRET, tamper=False):
    payload = json.dumps(event); t = int(time.time())
    sig = hmac.new(secret.encode(), f"{t}.{payload}".encode(), hashlib.sha256).hexdigest()
    if tamper: payload = payload.replace("paid", "paxd")
    return client.post("/api/stripe-webhook", content=payload, headers={"stripe-signature": f"t={t},v1={sig}", "content-type": "application/json"})

def ev(typ, obj, created=None):
    return {"id": "evt_" + uuid.uuid4().hex[:14], "object": "event", "type": typ, "created": created or int(time.time()), "data": {"object": obj}}

def co(cid):
    se = D.SessionLocal()
    try: c = se.get(Company, cid); return c.plan_status, m.ACCESS.access_state(c, se)
    finally: se.close()

def premium_gate(h):
    """A premium endpoint with a made-up id: 404 means the access gate let it through, 402 means it was blocked."""
    return client.post("/api/ask-ai", headers=h, json={"opportunity_id": "nope", "question": "x"}).status_code

def test_full_lifecycle(stripe_mock):
    h, cid = signup()
    assert co(cid)[1]["reason"] == "trial" and premium_gate(h) == 404
    # checkout
    r = client.post("/api/create-checkout", headers=h); assert r.status_code == 200 and r.json()["checkout_url"].startswith("https://checkout.stripe.test")
    s = stripe_mock["sessions"][0]
    assert s["mode"] == "subscription" and s["line_items"] == [{"price": "price_mock", "quantity": 1}] and s["metadata"]["company_id"] == cid
    cus = stripe_mock["customers"][0]["metadata"]["company_id"] == cid
    se = D.SessionLocal(); cust = se.get(Company, cid).stripe_customer_id; se.close()
    # successful subscription
    t0 = int(time.time())
    done = ev("checkout.session.completed", {"object": "checkout.session", "mode": "subscription", "payment_status": "paid", "metadata": {"company_id": cid}, "subscription": "sub_mock1", "customer": cust}, t0)
    assert send(done).json()["applied"] == "active" and co(cid)[0] == "active" and premium_gate(h) == 404
    # duplicate delivery of the same event
    assert send(done).json().get("duplicate") is True
    # a forged or tampered event is refused
    assert send(done, secret="whsec_wrong").status_code == 400 and send(ev("invoice.paid", {"customer": cust}), tamper=False, secret="x").status_code == 400
    # failed renewal payment: access continues while Stripe retries
    assert send(ev("invoice.payment_failed", {"object": "invoice", "customer": cust, "subscription": "sub_mock1"}, t0 + 10)).json()["applied"] == "past_due"
    assert co(cid)[1] == {"active": True, "reason": "past_due"} and premium_gate(h) == 404
    # renewal succeeds on retry
    assert send(ev("invoice.paid", {"object": "invoice", "customer": cust, "subscription": "sub_mock1"}, t0 + 20)).json()["applied"] == "active"
    # an older failure delivered late does not undo it
    assert send(ev("invoice.payment_failed", {"object": "invoice", "customer": cust, "subscription": "sub_mock1"}, t0 + 15)).json()["applied"] == "stale"
    assert co(cid)[0] == "active"
    # billing portal
    r = client.post("/api/billing-portal", headers=h); assert r.status_code == 200 and stripe_mock["portal"][0]["customer"] == cust
    # cancellation: access ends, saved work stays readable
    assert send(ev("customer.subscription.deleted", {"object": "subscription", "id": "sub_mock1", "customer": cust, "status": "canceled"}, t0 + 30)).json()["applied"] == "cancelled"
    assert co(cid)[1]["active"] is False and premium_gate(h) == 402
    assert client.get("/api/opportunities", headers=h).status_code == 200 and client.get("/api/company", headers=h).status_code == 200

def test_unpaid_subscription_expires_and_unsigned_events_are_refused(stripe_mock, monkeypatch):
    h, cid = signup()
    send(ev("checkout.session.completed", {"mode": "subscription", "payment_status": "paid", "metadata": {"company_id": cid}, "subscription": "sub_mock2", "customer": "cus_mock2"}))
    assert send(ev("customer.subscription.updated", {"id": "sub_mock2", "customer": "cus_mock2", "status": "unpaid"}, int(time.time()) + 5)).json()["applied"] == "expired"
    assert premium_gate(h) == 402
    monkeypatch.setattr(m, "STRIPE_WEBHOOK_SECRET", ""); monkeypatch.delenv("STRIPE_WEBHOOK_SECRET", raising=False)
    r = client.post("/api/stripe-webhook", content=json.dumps(ev("checkout.session.completed", {"mode": "subscription", "payment_status": "paid", "metadata": {"company_id": cid}})))
    assert r.status_code == 503 and co(cid)[0] == "expired"        # no secret: nothing is accepted

def test_unpaid_checkout_does_not_activate(stripe_mock):
    h, cid = signup()
    assert send(ev("checkout.session.completed", {"mode": "subscription", "payment_status": "unpaid", "metadata": {"company_id": cid}, "subscription": "sub_x", "customer": "cus_x"})).json()["applied"] == "ignored"
    assert co(cid)[0] == "trial"

def test_trial_expiry_and_complimentary_access(stripe_mock):
    h, cid = signup()
    se = D.SessionLocal()
    try: se.get(Company, cid).trial_ends_at = datetime.utcnow() - timedelta(minutes=1); se.commit()
    finally: se.close()
    assert co(cid)[1]["reason"] == "trial_expired" and premium_gate(h) == 402
    assert client.get("/api/opportunities", headers=h).status_code == 200      # saved work stays available
    se = D.SessionLocal()
    try: se.add(CompanyAccess(company_id=cid, complimentary=True, note="test grant")); se.commit()
    finally: se.close()
    assert co(cid)[1]["reason"] == "complimentary" and premium_gate(h) == 404
    # a billing event never removes complimentary access
    send(ev("customer.subscription.deleted", {"id": "sub_none", "customer": "cus_none", "metadata": {"company_id": cid}, "status": "canceled"}))
    assert co(cid)[1]["reason"] == "complimentary"


def test_invoice_with_new_api_shape_finds_company(stripe_mock):
    """Newer Stripe API versions carry an invoice's subscription and its metadata under parent.subscription_details."""
    h, cid = signup()
    inv = {"object": "invoice", "customer": "cus_new_shape", "parent": {"type": "subscription_details",
           "subscription_details": {"subscription": "sub_new_shape", "metadata": {"company_id": cid}}}}
    r = send(ev("invoice.paid", inv)); assert r.status_code == 200 and r.json()["applied"] == "active"
    se = D.SessionLocal()
    try: c = se.get(Company, cid); assert c.stripe_subscription_id == "sub_new_shape" and c.stripe_customer_id == "cus_new_shape"
    finally: se.close()
    r = send(ev("invoice.payment_failed", {"object": "invoice", "customer": "cus_other", "parent": {"subscription_details": {"subscription": "sub_new_shape"}}}))
    assert r.json()["applied"] == "past_due"


def test_checkout_shows_price_renewal_cancel_and_refund_terms(stripe_mock, monkeypatch, capsys):
    monkeypatch.setattr(m.stripe.Price, "retrieve", lambda pid, api_key=None: Obj(unit_amount=9900))
    monkeypatch.setenv("PLAN_PRICE_USD", "99"); monkeypatch.setenv("REFUND_POLICY_DAYS", "14"); monkeypatch.setenv("COPY_TARGET_IS_PREVIEW", "1")
    h, cid = signup()
    r = client.post("/api/create-checkout", headers=h); assert r.status_code == 200
    k = stripe_mock["sessions"][-1]
    msg = k["custom_text"]["submit"]["message"]
    assert "$99 a month" in msg and "renews automatically" in msg and "Manage billing" in msg and "within 14 days" in msg and "/terms" in msg
    assert k["subscription_data"]["metadata"]["company_id"] == cid and k["allowed_payment_method_types"] == ["card"]
    assert "[PRICE-MISMATCH]" not in capsys.readouterr().out
    home = client.get("/").text                                        # no public price until Mac has approved one
    assert "$99" not in home and "$299" not in home
    monkeypatch.setenv("PLAN_PRICE_USD", "299")
    client.post("/api/create-checkout", headers=h)
    assert "[PRICE-MISMATCH]" in capsys.readouterr().out
    monkeypatch.delenv("REFUND_POLICY_DAYS"); monkeypatch.setenv("COPY_TARGET_IS_PREVIEW", "0")
    client.post("/api/create-checkout", headers=h)
    msg = stripe_mock["sessions"][-1]["custom_text"]["submit"]["message"]
    assert "refund" not in msg and "/terms" not in msg
