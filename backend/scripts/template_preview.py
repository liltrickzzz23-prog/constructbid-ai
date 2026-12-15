"""Staging only: render the redesigned templates from real (copied) data, optionally send them to approved test addresses,
and print the HTML as a compressed bundle so it can be shown on a review page. Sends nothing to customers."""
import os, sys, json, gzip, base64, asyncio
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": sys.exit(0)
from datetime import date
from app.database import init_db, SessionLocal, Company, Opportunity, User
import app.main as m
from app import email_templates as TPL, email_out as EMAIL

async def main():
    init_db(); se = SessionLocal(); cid = os.environ.get("EMAIL_TEST_COMPANY", "default")
    comp = se.get(Company, cid); cd = m.c2d(comp); today = date.today().isoformat()
    opps = sorted([m.o2d(o) | m.score(m.o2d(o), cd) for o in se.query(Opportunity).filter(Opportunity.company_id == cid).all() if (o.due_date or "") >= today], key=lambda x: -x["score"])
    stats = m.weekly_stats(se, cid, cd)
    out = {"notification": TPL.notification(cd, opps[:5], unsubscribe_url=EMAIL.unsubscribe_url(cid, "notification")),
           "digest": TPL.digest(cd, opps[:8], "Daily Digest", unsubscribe_url=EMAIL.unsubscribe_url(cid, "digest"), test_preview=True),
           "onboarding": TPL.onboarding(comp.name, "Mac Knight", cid),
           "weekly": TPL.weekly(cd, stats, unsubscribe_url=EMAIL.unsubscribe_url(cid, "weekly"))}
    blob = base64.b64encode(gzip.compress(json.dumps({k: {"subject": v[0], "html": v[1]} for k, v in out.items()}).encode())).decode()
    print(f"[TPLPREVIEW] company={cid} open={len(opps)} weekly_stats={ {k: v for k, v in stats.items() if k != 'upcoming'} } chunks={len(blob)//900+1}", flush=True)
    for i in range(0, len(blob), 900): print(f"[TPLB] {i//900:03d} {blob[i:i+900]}", flush=True)
    if os.environ.get("TEMPLATE_PREVIEW_SEND") == "1":
        for addr in sorted(a for a in EMAIL.test_addresses() if a != "support@constructbidai.com"):
            res = {"notification": await m.send_notif(cd, opps[:5], test_to=addr),
                   "digest": await m.send_opportunity_digest(cd, opps[:8], "Daily Digest", test_to=addr, test_preview=True),
                   "onboarding": await m.send_onboarding(comp.name, "Mac Knight", addr, cid, test=True),
                   "weekly": await m.send_weekly_report(se, comp, cd, test_to=addr)}
            print(f"[TPLPREVIEW] sent to {EMAIL.mask(addr)}: {res}", flush=True)
    se.close()
asyncio.run(main())
