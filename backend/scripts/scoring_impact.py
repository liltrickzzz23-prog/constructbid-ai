"""Read-only report: how the integrity fixes change Fit Scores on real data.

Usage (from backend/, with DATABASE_URL pointing at the database to check):
    python -m scripts.scoring_impact            # every company
    python -m scripts.scoring_impact "Sands"    # companies whose name contains "Sands"

Prints each company's services, whether cemetery keywords still apply to it, and every
opportunity whose score or PURSUE/REVIEW/PASS label changes. Never writes to the database.
"""
import sys
from app.database import SessionLocal, Company, Opportunity
from app.main import score, c2d, o2d, CEMETERY_KW
from scripts.legacy_score import score as old_score

def main(name_filter=""):
    if not SessionLocal:
        sys.exit("DATABASE_URL is not set")
    se = SessionLocal()
    try:
        cos = se.query(Company).all()
        for co in cos:
            if name_filter and name_filter.lower() not in (co.name or "").lower():
                continue
            cd = c2d(co)
            does_cem = any(k in " ".join(x.lower() for x in cd.get("services", [])) for k in CEMETERY_KW)
            opps = se.query(Opportunity).filter(Opportunity.company_id == co.id).all()
            changed = []
            for o in opps:
                od = o2d(o)
                a, b = old_score(od, cd), score(od, cd)
                if a["score"] != b["score"] or a["recommendation"] != b["recommendation"]:
                    changed.append((od["title"][:70], a["score"], a["recommendation"], b["score"], b["recommendation"]))
            print(f"\n=== {co.name} ({co.id}) ===")
            print(f"Services: {cd.get('services')}")
            print(f"Regions: {cd.get('regions')}  NAICS: {cd.get('naics')}")
            print(f"Cemetery keywords apply: {'yes' if does_cem else 'no'}")
            print(f"Opportunities: {len(opps)}  Changed: {len(changed)}")
            for t, s0, r0, s1, r1 in sorted(changed, key=lambda x: x[3] - x[1]):
                print(f"  {s0:>3} {r0:<6} -> {s1:>3} {r1:<6}  {t}")
    finally:
        se.close()

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "")
