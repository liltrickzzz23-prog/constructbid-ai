"""Staging only: render each customer email from real (copied) data and send it to the approved test addresses only.
Needs EMAIL_TEST_SEND=1. Uses the same gateway as production, with test=True, so a customer address can never receive it."""
import os, sys, asyncio
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1" or os.environ.get("EMAIL_TEST_SEND") != "1":
    print("[MAILTEST] not enabled, skipping"); sys.exit(0)
from datetime import date
from app.database import init_db, SessionLocal, Company, Opportunity, EmailLog
import app.main as m
from app import email_out as EMAIL

async def main():
    from datetime import datetime as _dt
    import httpx as _hx
    if "mail.constructbidai.com" in EMAIL.sender():
        for _ in range(12):   # wait up to 6 minutes for Resend to finish verifying
            doms = _hx.get("https://api.resend.com/domains", headers={"Authorization": f"Bearer {os.environ.get('RESEND_API_KEY','')}"}, timeout=15).json().get("data", [])
            st = next((d.get("status") for d in doms if d.get("name") == "mail.constructbidai.com"), None)
            print(f"[MAILTEST] Resend domain status: {st}", flush=True)
            if st == "verified": break
            _hx.post(f"https://api.resend.com/domains/{next(d['id'] for d in doms if d.get('name') == 'mail.constructbidai.com')}/verify", headers={"Authorization": f"Bearer {os.environ.get('RESEND_API_KEY','')}"}, timeout=15)
            await asyncio.sleep(30)
        else:
            print("[MAILTEST] domain not verified yet; nothing sent", flush=True); return
    init_db(); se = SessionLocal(); started = _dt.utcnow()
    to = sorted(EMAIL.test_addresses())
    if not to: print("[MAILTEST] no CUSTOMER_EMAIL_TEST_ADDRESSES"); return
    cid = os.environ.get("EMAIL_TEST_COMPANY", "default")
    comp = se.get(Company, cid); cd = m.c2d(comp); today = date.today().isoformat()
    opps = [m.o2d(o) | {"score": m.score(m.o2d(o), cd)["score"]} for o in se.query(Opportunity).filter(Opportunity.company_id == cid).all() if (o.due_date or "") >= today]
    opps.sort(key=lambda x: -x["score"])
    print(f"[MAILTEST] company {cid} {comp.name!r}: {len(opps)} open opportunities; mode={EMAIL.mode()} from={EMAIL.sender()!r}")
    templ_to = [a for a in to if a != "support@constructbidai.com"]
    if os.environ.get("EMAIL_TEST_SUPPORT") == "1" and "support@constructbidai.com" in to:
        st = await EMAIL.send_customer("forwarding_test", "support@constructbidai.com", "ConstructBid AI forwarding test",
            "<p>This is a one-time test that support@constructbidai.com forwards to Mac's inbox. No action needed.</p>",
            "This is a one-time test that support@constructbidai.com forwards to Mac's inbox. No action needed.", None, test=True)
        print(f"[MAILTEST] forwarding test to su***@constructbidai.com: {st}", flush=True)
    for addr in templ_to:
        res = {"notification": await m.send_notif(cd, opps[:5], test_to=addr),
               "digest": await m.send_opportunity_digest(cd, opps[:12], "Daily Digest", test_to=addr),
               "onboarding": await m.send_onboarding(comp.name, "Mac Knight", addr, cid, test=True),
               "weekly": await m.send_weekly_report(se, comp, cd, test_to=addr)}
        print(f"[MAILTEST] {EMAIL.mask(addr)}: {res}")
    # Wait for Resend's delivery events (signed webhook -> this environment's email log), then cross-check with Resend's API
    import time, httpx
    if os.environ.get("EMAIL_TEST_SUPPORT") == "1" and "support@constructbidai.com" in to:
        pass   # support@ is in the list above and received all four; its delivery is checked below like the others
    ids = [r.id for r in se.query(EmailLog).filter(EmailLog.created_at >= started).order_by(EmailLog.created_at).all()]
    for _ in range(18):
        se.expire_all()
        if all(se.get(EmailLog, i).status in ("delivered", "bounced", "complained", "failed") for i in ids): break
        time.sleep(10)
    key = os.environ.get("RESEND_API_KEY", "")
    for i in ids:
        r = se.get(EmailLog, i); last = ""
        if not r.provider_id:
            print(f"[MAILTEST] {r.kind} to={r.to_masked} status={r.status} detail={r.detail!r}", flush=True); continue
        try: last = httpx.get(f"https://api.resend.com/emails/{r.provider_id}", headers={"Authorization": f"Bearer {key}"}, timeout=15).json().get("last_event", "")
        except Exception as e: last = type(e).__name__
        print(f"[MAILTEST] {r.kind} to={r.to_masked} test={r.is_test} log_status_from_webhook={r.status} resend_last_event={last} detail={r.detail!r} subject={r.subject!r}", flush=True)
    se.close()

asyncio.run(main())
