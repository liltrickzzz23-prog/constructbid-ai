"""Staging only. 1) Refresh staging's copy with today's SAM.gov file and re-match (no emails: background jobs are off),
measuring how many open opportunities have a location before and after. 2) Send the four redesigned emails, rendered for the
account that owns REVIEW_OWNER_EMAIL, to approved test addresses only. Links point at this staging site (PUBLIC_BASE_URL)."""
import os, sys, asyncio
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": sys.exit(0)
from datetime import date
from app.database import init_db, SessionLocal, Company, Opportunity, User
import app.main as m
from app import sync as SYNC, email_out as EMAIL, fit as FIT

def out(*a): print("[REVIEW]", *a, flush=True)

def loc_counts(se):
    t = date.today().isoformat()
    rows = se.query(Opportunity.location).filter(Opportunity.source == "sam.gov", Opportunity.due_date >= t).all()
    return len(rows), sum(1 for (l,) in rows if not (l or "").strip())

async def main():
    init_db(); se = SessionLocal()
    if os.environ.get("REVIEW_REFRESH") == "1":
        n, miss = loc_counts(se); out(f"before refresh: {miss} of {n} open SAM.gov opportunities have no location ({100*miss/max(n,1):.0f}%)")
        se.close(); r = await SYNC.run_extract_sync("staging-review"); out("import:", {k: r.get(k) for k in ("status", "id")} if isinstance(r, dict) else r)
        se = SessionLocal(); t = await m.run_matching(se, trigger="staging-review"); out("matching:", {k: t.get(k) for k in ("companies", "added", "updated")})
        n, miss = loc_counts(se); out(f"after refresh: {miss} of {n} open SAM.gov opportunities have no location ({100*miss/max(n,1):.0f}%)")
    owner = os.environ.get("REVIEW_OWNER_EMAIL", "")
    u = se.query(User).filter(User.email == owner.lower()).first() if owner else None
    if not u: out("no review account found"); return
    comp = se.get(Company, u.company_id); cd = m.c2d(comp); today = date.today().isoformat()
    opps = [m.o2d(o) for o in se.query(Opportunity).filter(Opportunity.company_id == comp.id).all() if (o.due_date or "") >= today]
    for o in opps: o.update(m.score(o, cd))
    ranked = FIT.email_order(opps, cd)
    labels = {}
    for o in ranked[:15]: a = FIT.assess(o, cd); labels[a["label"]] = labels.get(a["label"], 0) + 1
    out(f"review account: {len(opps)} open opportunities; labels of the top 15: {labels}")
    if os.environ.get("REVIEW_SEND") != "1": return
    for addr in sorted(a for a in EMAIL.test_addresses() if a != "support@constructbidai.com"):
        res = {"notification": await m.send_notif(cd, ranked[:5], test_to=addr),
               "digest": await m.send_opportunity_digest(cd, ranked[:8], "Daily Digest", test_to=addr, test_preview=True),
               "onboarding": await m.send_onboarding(comp.name, u.name or "", addr, comp.id, test=True),
               "weekly": await m.send_weekly_report(se, comp, cd, test_to=addr)}
        out(f"sent to {EMAIL.mask(addr)}: {res}")
    se.close()

asyncio.run(main())
