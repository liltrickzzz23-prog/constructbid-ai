"""Staging only: two review logins for automated browser checks, never in production.
review-patriot@constructbid.test joins the account that owns REVIEW_OWNER_EMAIL (so the review emails' links belong to it);
review-other@constructbid.test gets its own empty company (the wrong-account case). Password: REVIEW_PASSWORD."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1" or not os.environ.get("PREVIEW_PASSWORD"): sys.exit(0)
from datetime import datetime, timedelta
from app.database import init_db, SessionLocal, User, Company
import app.main as m
pw = os.environ.get("REVIEW_PASSWORD", "")
if len(pw) < 16: print("[REVIEWACCT] REVIEW_PASSWORD missing"); sys.exit(0)
init_db(); se = SessionLocal()
owner = se.query(User).filter(User.email == os.environ.get("REVIEW_OWNER_EMAIL", "").lower()).first()
if owner:
    for email, cid in (("review-patriot@constructbid.test", owner.company_id), ("review-other@constructbid.test", "co-review-other")):
        if cid == "co-review-other" and not se.get(Company, cid):
            se.add(Company(id=cid, name="Review Other Co", plan_status="trial", trial_ends_at=datetime.utcnow() + timedelta(days=30)))
        u = se.query(User).filter(User.email == email).first() or User(id="usr-" + email.split("@")[0][:12], email=email, name="Review")
        u.company_id = cid; u.password_hash = m.hp(pw); se.merge(u)
    se.commit()
    print("[REVIEWACCT] ready: review-patriot ->", se.get(Company, owner.company_id).name, "; review-other -> Review Other Co")
print("[REVIEWACCT] entry key valid today:", bool(m.preview_entry_token()))
se.close()
