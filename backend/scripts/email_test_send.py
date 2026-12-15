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
    init_db(); se = SessionLocal()
    to = sorted(EMAIL.test_addresses())
    if not to: print("[MAILTEST] no CUSTOMER_EMAIL_TEST_ADDRESSES"); return
    cid = os.environ.get("EMAIL_TEST_COMPANY", "default")
    comp = se.get(Company, cid); cd = m.c2d(comp); today = date.today().isoformat()
    opps = [m.o2d(o) | {"score": m.score(m.o2d(o), cd)["score"]} for o in se.query(Opportunity).filter(Opportunity.company_id == cid).all() if (o.due_date or "") >= today]
    opps.sort(key=lambda x: -x["score"])
    print(f"[MAILTEST] company {cid} {comp.name!r}: {len(opps)} open opportunities; mode={EMAIL.mode()} from={EMAIL.sender()!r}")
    for addr in to:
        res = {"notification": await m.send_notif(cd, opps[:5], test_to=addr),
               "digest": await m.send_opportunity_digest(cd, opps[:12], "Daily Digest", test_to=addr),
               "onboarding": await m.send_onboarding(comp.name, "Mac Knight", addr, cid, test=True),
               "weekly": await m.send_weekly_report(se, comp, cd, test_to=addr)}
        print(f"[MAILTEST] {EMAIL.mask(addr)}: {res}")
    for r in se.query(EmailLog).order_by(EmailLog.created_at.desc()).limit(8):
        print(f"[MAILTEST] log {r.kind} {r.status} {r.to_masked} {r.subject!r} {r.detail!r}")
    se.close()

asyncio.run(main())
