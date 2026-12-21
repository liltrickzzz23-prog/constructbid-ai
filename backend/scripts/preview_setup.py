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
        price = None
        for pr in stripe.Price.list(lookup_keys=["cb_preview_monthly_299"], limit=1).data: price = pr
        if not price:
            prod = stripe.Product.create(name="ConstructBid (staging preview)")
            price = stripe.Price.create(product=prod.id, unit_amount=29900, currency="usd", recurring={"interval": "month"}, lookup_key="cb_preview_monthly_299")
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

def send_link():
    """PREVIEW_SEND_LINK=1: email a 7-day preview link to Mac's approved test address only. The link and the signing
    secret never appear in logs; only the masked address and the send status are printed."""
    import asyncio, hmac, hashlib, time
    from app import email_out as EMAIL
    key = os.environ.get("PREVIEW_LINK_SECRET", ""); dom = os.environ.get("RAILWAY_PUBLIC_DOMAIN", "")
    to = next((a for a in sorted(EMAIL.test_addresses()) if a == "liltrickzzz23@gmail.com"), None)
    if len(key) < 32 or not dom or not to: P("preview link not sent: secret, domain or approved address missing"); return
    exp = int(time.time()) + 7 * 86400
    url = f"https://{dom}/preview/start?t={exp}." + hmac.new(key.encode(), f"preview.{exp}".encode(), hashlib.sha256).hexdigest()
    day = time.strftime("%B %-d", time.gmtime(exp))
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
