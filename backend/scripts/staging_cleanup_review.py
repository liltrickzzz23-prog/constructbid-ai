"""Staging only: remove the temporary review logins and the empty review company used for the Dec 15 link checks."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": sys.exit(0)
from app.database import init_db, SessionLocal, User, Company, Opportunity
init_db(); se = SessionLocal()
try:
    n = se.query(User).filter(User.email.in_(["review-patriot@constructbid.test", "review-other@constructbid.test"])).delete(synchronize_session=False)
    se.query(Opportunity).filter(Opportunity.company_id == "co-review-other").delete(synchronize_session=False)
    c = se.query(Company).filter(Company.id == "co-review-other").delete(synchronize_session=False)
    se.commit(); print(f"[CLEANUP] removed {n} review logins and {c} review company from staging")
finally:
    se.close()
