"""Production: keep two isolated internal verification companies for post-release checks.

They are separate companies with their own logins (never logins inside a customer account), alerts and digests off,
and their names say they are internal. Passwords come from VERIFY_PASSWORD (a Railway-generated secret) and are never
printed. Safe to run on every deploy: it only creates or refreshes these two companies, and never exits with an error,
so it cannot block a deploy."""
import os, sys, asyncio
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

VERIFY = [("co-verify-a", "ConstructBid Verification A (internal)", "verify-a@constructbid.invalid"),
          ("co-verify-b", "ConstructBid Verification B (internal)", "verify-b@constructbid.invalid")]

def out(*a): print("[VERIFYSETUP]", *a, flush=True)

def main():
    pw = os.environ.get("VERIFY_PASSWORD", "")
    if len(pw) < 24: out("VERIFY_PASSWORD not set; skipping"); return
    from datetime import datetime, timedelta
    from app.database import init_db, SessionLocal, Company, User, Opportunity
    import app.main as m
    init_db(); se = SessionLocal()
    try:
        for cid, name, email in VERIFY:
            c = se.get(Company, cid)
            if not c:
                c = Company(id=cid, name=name, plan_status="trial", trial_ends_at=datetime.utcnow() + timedelta(days=3650))
                se.add(c)
            c.name = name; c.notify_enabled = False; c.digest_frequency = "off"; c.notify_email = ""
            if cid == "co-verify-a":
                c.naics = ["236220", "238220"]; c.services = ["HVAC", "renovation", "roofing"]; c.regions = ["VA", "MD", "DC"]
                c.certifications = []; c.bonding_capacity = 2_000_000
            if c.trial_ends_at is None or c.trial_ends_at < datetime.utcnow() + timedelta(days=30): c.trial_ends_at = datetime.utcnow() + timedelta(days=3650)
            u = se.query(User).filter(User.email == email).first()
            other = u and u.company_id != cid
            if other: out(f"refusing: {email} belongs to another company"); continue
            if not u: u = User(id="usr-" + cid[3:], email=email, name="Verification", company_id=cid); se.add(u)
            # Rehash only when the stored hash doesn't already match VERIFY_PASSWORD, so routine deploys leave it alone.
            try: ok = bool(u.password_hash) and m.vp(pw, u.password_hash)
            except Exception: ok = False
            if not ok: u.password_hash = m.hp(pw)
        se.commit()
        n = se.query(Opportunity).filter(Opportunity.company_id == "co-verify-a").count()
        if n == 0:
            asyncio.run(m.run_matching(se, trigger="verification-setup", company_ids={"co-verify-a"}))
            n = se.query(Opportunity).filter(Opportunity.company_id == "co-verify-a").count()
        out(f"verification companies ready; A has {n} opportunities, B has {se.query(Opportunity).filter(Opportunity.company_id == 'co-verify-b').count()}")
    except Exception as e:
        se.rollback(); out(f"setup skipped ({type(e).__name__})")
    finally:
        se.close()

if __name__ == "__main__":
    try: main()
    except Exception as e: print(f"[VERIFYSETUP] skipped ({type(e).__name__})")
