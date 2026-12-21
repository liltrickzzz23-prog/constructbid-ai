"""Staging only: subscription lifecycle against Stripe TEST MODE (a sandbox). No live keys, no real charges.

Runs in the preview pre-deploy when STRIPE_TEST=1 and COPY_TARGET_IS_PREVIEW=1, with STRIPE_TEST_SECRET_KEY set to a
key that starts with sk_test_ (anything else is refused before any call). Uses a Stripe test clock so renewals, trial
expiry and failed payments happen in simulated time, and a throwaway company in staging's copied database.

What is real and what is not:
  REAL   every Stripe object and event: customers, prices, checkout and portal sessions, subscriptions, invoices,
         test-card payments and failures, all created by Stripe's test-mode API.
  REPLAY Stripe's genuine event objects are fetched from the API and posted to ConstructBid's webhook handler in this
         process, signed with a test signing secret and checked by stripe.Webhook.construct_event. Stripe is not
         delivering them over the internet (staging is password-protected), so delivery itself is not tested here.
Prints [STRIPETEST] lines (never keys or secrets). Never fails the deploy. Deletes its test clock (and with it the
test customer) at the end.
"""
import os, sys, json, time, hmac, hashlib, uuid
from datetime import datetime, timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
P = lambda *a: print("[STRIPETEST]", *a, flush=True)
results = []
def _num(x):
    from decimal import Decimal
    if isinstance(x, Decimal): return int(x) if x == int(x) else float(x)
    return str(x)

def check(name, ok, detail=""):
    results.append((name, bool(ok))); P("PASS" if ok else "FAIL", name, detail)

def main():
    if os.environ.get("STRIPE_TEST") != "1" or os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": return
    key = os.environ.get("STRIPE_TEST_SECRET_KEY", "").strip()
    if not key: P("skipped: STRIPE_TEST_SECRET_KEY is not set"); return
    if not key.startswith("sk_test_"): P("REFUSED: the key is not a test-mode key (must start with sk_test_). Nothing was called."); return
    live = os.environ.get("STRIPE_SECRET_KEY", "")
    P("staging STRIPE_SECRET_KEY present:", bool(live), "mode:", "live" if live.startswith(("sk_live", "rk_live")) else "test" if live.startswith(("sk_test", "rk_test")) else "none/other")
    import stripe
    from fastapi.testclient import TestClient
    import app.main as M
    from app.database import SessionLocal, Company, User, CompanyAccess, StripeEvent
    from app import access as ACCESS
    stripe.api_key = key; M.stripe.api_key = key          # every call in this process uses the test key only
    secret = "whsec_staging_" + uuid.uuid4().hex
    M.STRIPE_SECRET = key; M.STRIPE_WEBHOOK_SECRET = secret
    async def no_match(*a, **k): return None
    M.match_one_company = no_match
    acct = stripe.Account.retrieve()
    P("Stripe account reached with the test key:", bool(getattr(acct, "id", "")))
    P("stripe-python", stripe.VERSION, "API version", stripe.api_version)
    # Reproduce production's checkout call (commit 9faaae5) and try the candidate fixes, on a throwaway sandbox customer
    pr = stripe.Price.list(lookup_keys=["cb_staging_test_299"], limit=1).data
    pr = pr[0] if pr else stripe.Price.create(unit_amount=29900, currency="usd", recurring={"interval": "month"}, lookup_key="cb_staging_test_299", product_data={"name": "ConstructBid AI (sandbox test)"})
    rc = stripe.Customer.create(name="repro", metadata={"company_id": "repro"})
    base = dict(customer=rc.id, line_items=[{"price": pr.id, "quantity": 1}], mode="subscription", success_url="https://example.com/s", cancel_url="https://example.com/c", metadata={"company_id": "repro"})
    PROD_API = os.environ.get("PROD_STRIPE_API_VERSION", "2026-11-18.endive")     # what production's stripe 17.1.0 sends
    cases = []
    for ver in (PROD_API, None):
        tag = f"[API {ver}]" if ver else f"[API {stripe.api_version}]"
        v = {"stripe_version": ver} if ver else {}
        cases += [(f"{tag} production call (payment_method_types=['card'])", {"payment_method_types": ["card"], **v}),
                  (f"{tag} fix A: allowed_payment_method_types=['card']", {"allowed_payment_method_types": ["card"], **v}),
                  (f"{tag} fix B: no payment method argument", dict(v))]
    for label, extra in cases:
        try:
            cs = stripe.checkout.Session.create(**base, **extra)
            P("REPRO", label, "-> OK", "methods:", list(getattr(cs, "payment_method_types", []) or []), "mode:", cs.mode,
              "trial in session:", bool(getattr(getattr(cs, "subscription_data", None) or {}, "trial_period_days", None)), "livemode:", cs.livemode)
            stripe.checkout.Session.expire(cs.id)
        except stripe.error.StripeError as e:
            P("REPRO", label, "-> REJECTED", type(e).__name__, "code:", getattr(e, "code", None), "param:", getattr(e, "param", None), "http:", getattr(e, "http_status", None), "message:", (getattr(e, "user_message", None) or str(e))[:220])
    stripe.Customer.delete(rc.id)
    # price: reuse the sandbox's ConstructBid test price, or make one ($299/month, same as the live price)
    prices = stripe.Price.list(lookup_keys=["cb_staging_test_299"], limit=1).data
    price = prices[0] if prices else stripe.Price.create(unit_amount=29900, currency="usd", recurring={"interval": "month"}, lookup_key="cb_staging_test_299",
                                                         product_data={"name": "ConstructBid AI (sandbox test)"})
    check("test price is test mode", price.livemode is False, f"{price.unit_amount/100:.0f} {price.currency}/month")
    M.STRIPE_PRICE_ID = price.id
    client = TestClient(M.app); hdr = {"x-preview-auth": __import__("base64").b64encode(f"x:{os.environ.get('PREVIEW_PASSWORD','')}".encode()).decode()}
    # isolated company and user in staging's copy (never a customer account)
    se = SessionLocal(); cid = "co-stripetest-" + uuid.uuid4().hex[:6]; uid = "u-stripetest-" + uuid.uuid4().hex[:6]
    se.add(Company(id=cid, name="Stripe Sandbox Test Co", plan_status="trial", trial_ends_at=datetime.utcnow() + timedelta(days=14)))
    se.add(User(id=uid, email=f"stripe-sandbox-{uid}@example.test", password_hash="!", name="Sandbox", company_id=cid)); se.commit(); se.close()
    tok = {"Authorization": "Bearer " + M.ct(uid, cid), **hdr}
    def state():
        s = SessionLocal()
        try: c = s.get(Company, cid); return c.plan_status, ACCESS.access_state(c, s)["active"]
        finally: s.close()
    s0 = SessionLocal(); c0 = s0.get(Company, cid); c0.trial_ends_at = datetime.utcnow() - timedelta(days=1); s0.commit(); s0.close()
    check("expired trial without payment is refused premium features", client.post("/api/ask-ai", headers=tok, json={"question": "x"}).status_code == 402)
    other = client.post("/api/billing-portal", headers={**hdr, "Authorization": "Bearer not-a-token"})
    check("billing endpoints refuse a missing or forged sign-in", other.status_code == 401)
    s0 = SessionLocal(); s0.get(Company, cid).trial_ends_at = datetime.utcnow() + timedelta(days=14); s0.commit(); s0.close()
    clock = stripe.test_helpers.TestClock.create(frozen_time=int(time.time()), name="ConstructBid staging lifecycle")
    t0 = int(time.time()) - 5
    try:
        cust = stripe.Customer.create(email=f"stripe-sandbox-{uid}@example.test", name="Stripe Sandbox Test Co", metadata={"company_id": cid}, test_clock=clock.id)
        s = SessionLocal(); s.get(Company, cid).stripe_customer_id = cust.id; s.commit(); s.close()
        # 1. Checkout: ConstructBid's own endpoint creates a real test-mode Checkout Session
        try: r = client.post("/api/create-checkout", headers=tok)
        except Exception as e:
            check("checkout session created in test mode", False, f"{type(e).__name__}: {str(e)[:200]}"); r = None
        if r is None: raise RuntimeError("checkout failed; stopping the lifecycle run")
        url = r.json().get("checkout_url", "") if r.status_code == 200 else ""
        cs = stripe.checkout.Session.list(customer=cust.id, limit=1).data
        check("checkout session created in test mode", r.status_code == 200 and url.startswith("https://checkout.stripe.com") and cs and cs[0].livemode is False and cs[0].mode == "subscription",
              f"status {r.status_code}")
        # an abandoned checkout must not grant a paid plan
        stripe.checkout.Session.expire(cs[0].id)
        # 2. Billing portal
        if not stripe.billing_portal.Configuration.list(limit=1).data:
            stripe.billing_portal.Configuration.create(business_profile={"headline": "ConstructBid AI (sandbox)"},
                features={"invoice_history": {"enabled": True}, "payment_method_update": {"enabled": True}, "subscription_cancel": {"enabled": True, "mode": "at_period_end"}})
        r = client.post("/api/billing-portal", headers=tok)
        check("billing portal session created", r.status_code == 200 and r.json().get("portal_url", "").startswith("https://billing.stripe.com"), f"status {r.status_code}")
        # 3. Subscription with a 14-day trial, paid with Stripe's test Visa
        pm = stripe.PaymentMethod.attach("pm_card_visa", customer=cust.id)
        stripe.Customer.modify(cust.id, invoice_settings={"default_payment_method": pm.id})
        sub = stripe.Subscription.create(customer=cust.id, items=[{"price": price.id}], trial_period_days=14, metadata={"company_id": cid})
        seen = set()
        def deliver(label):
            time.sleep(4)
            evs = [e for e in stripe.Event.list(created={"gte": t0}, limit=100).auto_paging_iter()]
            mine = [e for e in evs if e.id not in seen and cust.id in (getattr(e.data.object, "customer", None), getattr(e.data.object, "id", None))]
            out = []
            for e in sorted(mine, key=lambda e: e.created):
                seen.add(e.id); body = json.dumps(e.to_dict(), default=_num); t = int(time.time())
                sig = hmac.new(secret.encode(), f"{t}.{body}".encode(), hashlib.sha256).hexdigest()
                rr = client.post("/api/stripe-webhook", content=body, headers={"stripe-signature": f"t={t},v1={sig}", "content-type": "application/json", **hdr})
                out.append((e.type, rr.status_code, rr.json().get("applied") if rr.status_code == 200 else None, e, body))
            P(label, [(a, b, c) for a, b, c, _, _ in out]); return out
        def advance(days):
            nonlocal clock
            clock = stripe.test_helpers.TestClock.advance(clock.id, frozen_time=clock.frozen_time + days * 86400)
            for _ in range(60):
                clock = stripe.test_helpers.TestClock.retrieve(clock.id)
                if clock.status == "ready": return
                time.sleep(2)
        ev = deliver("trial start")
        check("abandoned checkout does not activate a plan", any(t == "checkout.session.expired" for t, *_ in ev) and all(a != "active" for t, _, a, _, _ in ev if t.startswith("checkout")))
        check("trial subscription gives access", state() == ("active", True), str(state()))
        advance(15); ev = deliver("trial ends, first charge")
        check("trial expiry charges the card and keeps access", any(t == "invoice.paid" for t, *_ in ev) and state() == ("active", True), str(state()))
        paid = next((x for x in ev if x[0] == "invoice.paid"), None)
        advance(31); ev = deliver("renewal")
        check("monthly renewal paid", any(t == "invoice.paid" for t, *_ in ev) and state() == ("active", True), str(state()))
        # duplicate delivery of a real event is applied once
        if paid:
            t = int(time.time()); sig = hmac.new(secret.encode(), f"{t}.{paid[4]}".encode(), hashlib.sha256).hexdigest()
            rr = client.post("/api/stripe-webhook", content=paid[4], headers={"stripe-signature": f"t={t},v1={sig}", "content-type": "application/json", **hdr})
            check("duplicate event ignored", rr.status_code == 200 and rr.json().get("duplicate") is True)
        # failed payment: switch to Stripe's always-declines test card, then renew
        bad = stripe.PaymentMethod.attach("pm_card_chargeCustomerFail", customer=cust.id)
        stripe.Customer.modify(cust.id, invoice_settings={"default_payment_method": bad.id})
        stripe.Subscription.modify(sub.id, default_payment_method=bad.id)
        advance(31); ev = deliver("failed renewal")
        check("failed payment marks past due, access continues with a warning", any(t == "invoice.payment_failed" for t, *_ in ev) and state() == ("past_due", True), str(state()))
        # Stripe retries the failed invoice on its schedule; a retry that fails again keeps the account past due
        advance(4); ev = deliver("automatic retry")
        inv = stripe.Invoice.list(customer=cust.id, status="open", limit=1).data
        check("payment retry attempted and still past due", bool(inv) and (inv[0].attempt_count or 0) >= 2 and state()[0] == "past_due",
              f"attempts {inv[0].attempt_count if inv else 0}, {state()}")
        # the customer fixes their card and the open invoice is paid: access is restored
        good = stripe.PaymentMethod.attach("pm_card_visa", customer=cust.id)
        stripe.Customer.modify(cust.id, invoice_settings={"default_payment_method": good.id}); stripe.Subscription.modify(sub.id, default_payment_method=good.id)
        if inv: stripe.Invoice.pay(inv[0].id, payment_method=good.id)
        ev = deliver("card fixed, invoice paid")
        check("access restored after a successful payment", any(t == "invoice.paid" for t, *_ in ev) and state() == ("active", True), str(state()))
        # complimentary access survives billing changes
        s = SessionLocal(); s.add(CompanyAccess(company_id=cid, complimentary=True, note="sandbox test", granted_by="stripe_testmode")); s.commit(); s.close()
        stripe.Subscription.cancel(sub.id); ev = deliver("cancel")
        check("cancellation recorded", any(t == "customer.subscription.deleted" for t, *_ in ev) and state()[0] == "cancelled", str(state()))
        check("complimentary access unaffected by cancellation", state()[1] is True)
        s = SessionLocal(); s.delete(s.get(CompanyAccess, cid)); s.commit(); s.close()
        check("cancelled without complimentary access loses premium features", state() == ("cancelled", False) and client.post("/api/ask-ai", headers=tok, json={"question": "x"}).status_code == 402)
        # an older event arriving late can't undo the cancellation
        upd = [e for e in stripe.Event.list(created={"gte": t0}, type="customer.subscription.updated", limit=20).data if getattr(e.data.object, "customer", None) == cust.id]
        if upd:
            e = min(upd, key=lambda e: e.created); body = json.dumps(e.to_dict(), default=_num)
            s = SessionLocal(); s.query(StripeEvent).filter(StripeEvent.id == e.id).delete(); s.commit(); s.close()   # pretend it never arrived
            t = int(time.time()); sig = hmac.new(secret.encode(), f"{t}.{body}".encode(), hashlib.sha256).hexdigest()
            rr = client.post("/api/stripe-webhook", content=body, headers={"stripe-signature": f"t={t},v1={sig}", "content-type": "application/json", **hdr})
            check("late, older event does not undo the cancellation", rr.status_code == 200 and rr.json().get("applied") == "stale" and state()[0] == "cancelled", str(rr.json()))
        rr = client.post("/api/stripe-webhook", content=b'{"id":"evt_forged","type":"invoice.paid"}', headers={"stripe-signature": "t=1,v1=bad", **hdr})
        check("forged webhook refused", rr.status_code == 400)
        invs = stripe.Invoice.list(customer=cust.id, limit=10).data
        check("no live-mode objects created", all(i.livemode is False for i in invs) and cust.livemode is False, f"{len(invs)} test invoices")
        live_delivery_setup(stripe, M, price, hdr)
    except Exception as e:
        P("ERROR", type(e).__name__, str(e)[:300])
    finally:
        try: stripe.test_helpers.TestClock.delete(clock.id); P("test clock and its test customer deleted")
        except Exception as e: P("cleanup failed", type(e).__name__)
        P("SUMMARY", sum(ok for _, ok in results), "of", len(results), "passed")

def live_delivery_setup(stripe, M, price, hdr):
    """Real delivery: a sandbox webhook endpoint pointing at staging, its signing secret saved for the running staging app,
    and one Stripe-hosted checkout link for a throwaway staging company, to be paid by hand with Stripe's test card."""
    import uuid
    from fastapi.testclient import TestClient
    from app.database import SessionLocal, Company, User, StagingSetting
    dom = os.environ.get("RAILWAY_PUBLIC_DOMAIN") or os.environ.get("PREVIEW_PUBLIC_DOMAIN")
    if not dom: P("live delivery skipped: no public domain known"); return
    url = f"https://{dom}/api/stripe-webhook"
    for ep in stripe.WebhookEndpoint.list(limit=100).auto_paging_iter():
        if ep.url == url: stripe.WebhookEndpoint.delete(ep.id)
    ep = stripe.WebhookEndpoint.create(url=url, description="ConstructBid staging (sandbox)", enabled_events=[
        "checkout.session.completed", "customer.subscription.created", "customer.subscription.updated", "customer.subscription.deleted",
        "invoice.paid", "invoice.payment_succeeded", "invoice.payment_failed"])
    se = SessionLocal()
    for k, v in (("stripe_test_whsec", ep.secret), ("stripe_test_price", price.id)):
        row = se.get(StagingSetting, k) or StagingSetting(key=k); row.value = v; se.merge(row)
    cid = "co-sandbox-checkout-" + uuid.uuid4().hex[:6]; uid = "u-sandbox-checkout-" + uuid.uuid4().hex[:6]
    se.add(Company(id=cid, name="Sandbox Checkout Test Co", plan_status="trial", trial_ends_at=datetime.utcnow() + timedelta(days=14)))
    se.add(User(id=uid, email=f"sandbox-checkout-{uid}@example.test", password_hash="!", name="Sandbox", company_id=cid)); se.commit(); se.close()
    M.STRIPE_SECRET = ""        # use the same staging configuration the running app will use
    c = TestClient(M.app, base_url=f"https://{dom}")
    r = c.post("/api/create-checkout", headers={"Authorization": "Bearer " + M.ct(uid, cid), **hdr})
    P("live delivery: webhook endpoint created for", url, "| events:", len(ep.enabled_events))
    ok = r.status_code == 200 and str(r.json().get("checkout_url", "")).startswith("https://checkout.stripe.com/")
    P("hosted checkout session created through the app:", ok, "(paying on that page needs a person in a browser; not automated)")
    live_delivery_run(stripe, cid, price, ep)

def live_delivery_run(stripe, cid, price, ep):
    """Real Stripe -> staging delivery without a browser: a subscription created through the API with Stripe's official
    test payment method makes Stripe send real signed events to the staging endpoint. Afterwards everything is removed."""
    from app.database import SessionLocal, Company, StripeEvent
    def co():
        se = SessionLocal(); c = se.get(Company, cid); st = (c.plan_status, c.stripe_subscription_id); se.close(); return st
    def wait_for(want, secs=150):
        for _ in range(secs // 5):
            time.sleep(5)
            if co()[0] == want: return True
        return False
    cust = sub = None
    try:
        cust = stripe.Customer.create(name="Sandbox Live Delivery Co", email=f"live-delivery-{cid}@example.test", metadata={"company_id": cid})
        pm = stripe.PaymentMethod.attach("pm_card_visa", customer=cust.id)
        stripe.Customer.modify(cust.id, invoice_settings={"default_payment_method": pm.id})
        sub = stripe.Subscription.create(customer=cust.id, items=[{"price": price.id}], metadata={"company_id": cid})
        P("LIVE subscription", sub.status, "livemode", sub.livemode)
        got = wait_for("active")
        st = co()
        check("LIVE: real Stripe delivery to staging made the company active", got and st[1] == sub.id, str(st))
        sub = stripe.Subscription.cancel(sub.id)
        got = wait_for("cancelled")
        check("LIVE: real cancellation delivery to staging", got, str(co()))
        time.sleep(10)
        evs = [e for e in stripe.Event.list(created={"gte": int(time.time()) - 900}, limit=100).auto_paging_iter()
               if getattr(e.data.object, "customer", None) == cust.id or getattr(e.data.object, "id", None) == cust.id]
        pend = [e.type for e in evs if e.pending_webhooks]
        check("LIVE: Stripe reports no undelivered events for the test customer", not pend, f"{len(evs)} events, pending {pend}")
        se = SessionLocal(); n = se.query(StripeEvent).filter(StripeEvent.company_id == cid).count(); se.close()
        check("LIVE: staging recorded the signed events", n >= 2, f"{n} events")
    except Exception as e:
        check("LIVE: run", False, type(e).__name__ + " " + str(e)[:200])
    finally:
        try:
            if cust: stripe.Customer.delete(cust.id)
            stripe.WebhookEndpoint.delete(ep.id)
            from app.database import StagingSetting
            se = SessionLocal(); r = se.get(StagingSetting, "stripe_test_whsec")
            if r: se.delete(r)
            se.commit(); se.close()
            P("LIVE cleanup: test customer, its subscription and the sandbox webhook endpoint deleted; signing secret removed")
        except Exception as e: P("LIVE cleanup failed", type(e).__name__)

if __name__ == "__main__":
    try: main()
    except Exception as e: P("ERROR", type(e).__name__, str(e)[:300])
