"""Staging only (PREVIEW_DEMO=1): get the private preview ready after each staging reset.
- The internal verification company co-verify-a becomes the demo company (staging copy only; it has no customer data).
- Stripe sandbox: a $299/month test price (same as the live price shown on the site) and a sandbox webhook endpoint to
  staging, so the subscription screens work in test mode. Never uses live keys. Prints [PREVIEW] lines, no secrets."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import datetime, timedelta

def P(*a): print("[PREVIEW]", *a, flush=True)

def main():
    _setup()
    if os.environ.get("PREVIEW_SEND_LINK") == "1" and os.environ.get("COPY_TARGET_IS_PREVIEW") == "1": send_link()
    if os.environ.get("FOUNDING_VERIFY") == "1" and os.environ.get("COPY_TARGET_IS_PREVIEW") == "1": founding_verify()

def _setup():
    if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": P("not staging; skipped"); return
    from app.database import init_db, SessionLocal, Company, User, Opportunity, StagingSetting
    init_db(); se = SessionLocal()
    try:
        c = se.get(Company, "co-verify-a"); u = se.get(User, "usr-verify-a")
        if not c or not u or u.company_id != "co-verify-a": P("demo company or user missing in the copy"); return
        c.name = "Demo Contractor (preview)"; c.notify_enabled = False; c.digest_frequency = "off"; c.notify_email = ""
        c.plan_status = "trial"; c.trial_ends_at = datetime.utcnow() + timedelta(days=14)
        se.commit()
        today = datetime.utcnow().date().isoformat()
        n = se.query(Opportunity).filter(Opportunity.company_id == c.id).count()
        open_n = se.query(Opportunity).filter(Opportunity.company_id == c.id, Opportunity.due_date >= today).count()
        P("demo company ready:", n, "opportunities,", open_n, "open; trial with 14 days left")
        k = os.environ.get("STRIPE_TEST_SECRET_KEY", "")
        dom = os.environ.get("RAILWAY_PUBLIC_DOMAIN", "")
        if not k.startswith("sk_test_") or not dom: P("Stripe sandbox not configured; subscription screens will say billing is unavailable"); return
        import stripe
        stripe.api_key = k
        dollars = int(os.environ.get("PLAN_PRICE_USD", "299") or 299)
        key = f"cb_preview_monthly_{dollars}" if dollars == 299 else f"cb_founding_monthly_{dollars}"
        price = None
        for pr in stripe.Price.list(lookup_keys=[key], limit=1).data: price = pr
        if not price:
            prod = stripe.Product.create(name="ConstructBid (staging preview)" if dollars == 299 else "ConstructBid Founding (sandbox proposal)")
            price = stripe.Price.create(product=prod.id, unit_amount=dollars * 100, currency="usd", recurring={"interval": "month"}, lookup_key=key)
        if price.livemode: P("refusing: price is live"); return
        url = f"https://{dom}/api/stripe-webhook"
        for ep in stripe.WebhookEndpoint.list(limit=100).auto_paging_iter():
            if ep.url == url: stripe.WebhookEndpoint.delete(ep.id)
        ep = stripe.WebhookEndpoint.create(url=url, description="ConstructBid staging preview (sandbox)", enabled_events=[
            "checkout.session.completed", "customer.subscription.created", "customer.subscription.updated", "customer.subscription.deleted",
            "invoice.paid", "invoice.payment_succeeded", "invoice.payment_failed"])
        for key, v in (("stripe_test_whsec", ep.secret), ("stripe_test_price", price.id)):
            row = se.get(StagingSetting, key) or StagingSetting(key=key); row.value = v; se.merge(row)
        se.commit()
        P("Stripe sandbox ready: test price", price.unit_amount // 100, price.currency, "per month; webhook endpoint to staging set")
    finally:
        se.close()

def founding_verify():
    """Sandbox only: the proposed founding plan end to end. Checkout page terms, a real subscription paid with Stripe's
    test payment method, real webhook delivery, the 14 day first payment refund, cancellation and access. Cleans up."""
    import time, uuid, stripe
    from fastapi.testclient import TestClient
    import app.main as M
    from app.database import SessionLocal, Company, User, StagingSetting
    k = os.environ.get("STRIPE_TEST_SECRET_KEY", ""); stripe.api_key = k
    if not k.startswith("sk_test_"): P("FOUNDING skipped: no sandbox key"); return
    res = []
    def ck(name, ok, detail=""): res.append(ok); P("FOUNDING", "PASS" if ok else "FAIL", name, detail)
    se = SessionLocal(); price = (se.get(StagingSetting, "stripe_test_price") or StagingSetting(value="")).value
    cid = "co-founding-" + uuid.uuid4().hex[:6]; uid = "u-" + cid
    se.add(Company(id=cid, name="Founding Plan Test Co", plan_status="trial", notify_enabled=False))
    se.add(User(id=uid, email=f"{cid}@example.test", password_hash="!", name="Test", company_id=cid)); se.commit(); se.close()
    pr = stripe.Price.retrieve(price)
    ck("sandbox price is the proposed founding price", pr.unit_amount == M.advertised_price() * 100 and not pr.livemode and pr.recurring.interval == "month",
       f"{pr.unit_amount / 100:.0f} USD/{pr.recurring.interval}, site shows {M.advertised_price()}")
    c = TestClient(M.app, base_url="https://" + os.environ.get("RAILWAY_PUBLIC_DOMAIN", "testserver"))
    c.cookies.set("cb_preview", M._hash_pw(os.environ.get("PREVIEW_PASSWORD", "")))
    h = {"Authorization": "Bearer " + M.ct(uid, cid)}
    land = c.get("/").text
    ck("landing shows the same price", f"${M.advertised_price()}" in land and ("$299" not in land or M.advertised_price() == 299))
    r = c.post("/api/create-checkout", headers=h)
    url = r.json().get("checkout_url", "") if r.status_code == 200 else ""
    sess = None
    if url:
        sid = url.split("/pay/")[1].split("#")[0] if "/pay/" in url else ""
        sess = stripe.checkout.Session.retrieve(sid) if sid else None
    msg = getattr(getattr(getattr(sess, "custom_text", None), "submit", None), "message", "") or ""
    ck("checkout session: $ amount, monthly, card only", bool(sess) and sess.amount_total == M.advertised_price() * 100 and sess.mode == "subscription" and list(sess.payment_method_types) == ["card"],
       f"total {(sess.amount_total if sess else 0) / 100:.0f}")
    ck("checkout shows renewal, cancellation, refund and Terms", all(x in msg for x in ("renews automatically", "Manage billing", "first payment within", "/terms")), msg[:160])
    cust = None
    try:
        se = SessionLocal(); co = se.get(Company, cid); cust_id = co.stripe_customer_id; se.close()
        cust = stripe.Customer.retrieve(cust_id)
        pm = stripe.PaymentMethod.attach("pm_card_visa", customer=cust.id)
        stripe.Customer.modify(cust.id, invoice_settings={"default_payment_method": pm.id})
        sub = stripe.Subscription.create(customer=cust.id, items=[{"price": price}], metadata={"company_id": cid})
        def wait(st):
            for _ in range(30):
                time.sleep(5); se = SessionLocal(); v = se.get(Company, cid).plan_status; se.close()
                if v == st: return True
            return False
        ck("paid subscription gives access (real webhook)", wait("active"))
        ch = stripe.Charge.list(customer=cust.id, limit=1).data
        ck("first payment charged at the founding price", bool(ch) and ch[0].amount == M.advertised_price() * 100 and ch[0].paid and not ch[0].livemode)
        rf = stripe.Refund.create(charge=ch[0].id) if ch else None
        ck("full refund of the first payment", bool(rf) and rf.status in ("succeeded", "pending") and rf.amount == ch[0].amount)
        stripe.Subscription.cancel(sub.id)
        ck("cancellation ends access (real webhook)", wait("cancelled"))
        se = SessionLocal()
        from app.database import SentItem
        kinds = sorted(k for (k,) in se.query(SentItem.kind).filter(SentItem.company_id == cid, SentItem.kind.like("billing_%")).all()); se.close()
        ck("billing confirmation and cancellation emails handled once each", kinds == ["billing_cancelled", "billing_started"], str(kinds))
        r = c.get("/api/opportunities", headers=h)
        ck("app still loads for the cancelled company", r.status_code in (200, 402, 403), str(r.status_code))
    except Exception as e:
        ck("run", False, type(e).__name__ + " " + str(e)[:200])
    finally:
        try:
            if cust: stripe.Customer.delete(cust.id)
        except Exception: pass
    P("FOUNDING SUMMARY", sum(res), "of", len(res), "passed; sandbox customer deleted")

def check_link(url, exp):
    """Opens the new link on the live staging address, then reads the walkthrough company through it. Counts only."""
    import httpx, re, json
    base = url.split("/preview/start")[0]; ok = True
    def ck(name, good, detail=""):
        nonlocal ok; ok = ok and bool(good); P("LINK", "PASS" if good else "FAIL", name, detail)
    with httpx.Client(timeout=60) as c:
        ck("site refuses visitors without the link", c.get(base + "/dashboard").status_code in (401, 403))
        ck("altered link refused", c.get(url[:-1] + ("0" if url[-1] != "0" else "1")).status_code in (401, 403))
        ck("altered expiry refused", c.get(url.replace(str(exp), str(exp - 60))).status_code in (401, 403))
        r = c.get(url); ck("link opens", r.status_code == 200)
        m = re.search(r'tour="([^"]+)"', r.text); ck("walkthrough button ready", bool(m)); ck("new contractor button", "Start as a new contractor" in r.text)
        if m:
            h = {"Authorization": "Bearer " + m.group(1)}
            for path in ("/api/me", "/api/today", "/api/opportunities", "/api/proposals", "/api/notifications", "/api/saved", "/api/field-reports", "/api/past-performance",
                         "/api/content-snippets", "/api/recompetes", "/api/documents", "/api/notification-prefs"):
                q = c.get(base + path, headers=h); d = q.json() if q.status_code == 200 else None
                ck(path, q.status_code == 200, f"{len(d)} items" if isinstance(d, list) else (json.dumps({k: len(v) for k, v in d.items() if isinstance(v, (list, dict))})[:200] if isinstance(d, dict) else q.status_code))
        for path in ("/", "/dashboard"): ck("page " + path, c.get(base + path).status_code == 200)
    return ok

def send_link():
    """PREVIEW_SEND_LINK=1: email a preview link (14 days, the most the app accepts) to Mac's approved test address only. The link and the signing
    secret never appear in logs; only the masked address and the send status are printed."""
    import asyncio, hmac, hashlib, time
    from app import email_out as EMAIL
    key = os.environ.get("PREVIEW_LINK_SECRET", ""); dom = os.environ.get("RAILWAY_PUBLIC_DOMAIN", "")
    to = next((a for a in sorted(EMAIL.test_addresses()) if a == "liltrickzzz23@gmail.com"), None)
    if len(key) < 32 or not dom or not to: P("preview link not sent: secret, domain or approved address missing"); return
    exp = int(time.time()) + 14 * 86400
    url = f"https://{dom}/preview/start?t={exp}." + hmac.new(key.encode(), f"preview.{exp}".encode(), hashlib.sha256).hexdigest()
    day = time.strftime("%B %-d, %Y at %H:%M UTC", time.gmtime(exp))
    # One email per approval, even if a deploy is retried
    from app.database import SessionLocal, StagingSetting
    tag = "preview_link_sent_" + (os.environ.get("PREVIEW_SEND_ID") or "default"); se = SessionLocal()
    try:
        if se.get(StagingSetting, tag): P("preview link already sent for this approval; not sending again"); return
        if not check_link(url, exp): P("preview link not sent: the link check failed"); return
        se.add(StagingSetting(key=tag, value=str(exp))); se.commit()
    finally: se.close()
    html = (f"<div style='font-family:system-ui,sans-serif;font-size:16px;line-height:1.5;max-width:520px'>"
            f"<p>Here is your private ConstructBid preview.</p>"
            f"<p><a href='{url}' style='display:inline-block;background:#c2410c;color:#fff;padding:14px 22px;border-radius:10px;text-decoration:none;font-weight:600'>Open the preview</a></p>"
            f"<p>It works until {day} and only unlocks the private staging site in the browser where you open it. "
            f"Stripe is in test mode there, so nothing charges money, and no emails go to customers.</p>"
            f"<p>Please don't forward this email. The link can be turned off at any time.</p></div>")
    st = asyncio.run(EMAIL.send_customer("preview_link", to, "Your private ConstructBid preview", html, test=True))
    P("preview link email to", EMAIL.mask(to), "->", st, "| valid until", day)

if __name__ == "__main__":
    try:
        main()
    except Exception as e: P("ERROR", type(e).__name__, str(e)[:300])
