"""Staging check: call the real USAspending API through /api/recompetes for each company with
NAICS codes, in 'fit' and 'any' size modes, and print what came back. Writes only to the
recompete cache of the database it runs against. Use on preview environments only.

    COPY_TARGET_IS_PREVIEW=1 python -m scripts.check_recompetes
"""
import os, sys, time
from fastapi.testclient import TestClient
import app.main as m
from app.database import SessionLocal, Company, User

def main():
    if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1":
        sys.exit("[RECOMPETE CHECK] Preview only. Set COPY_TARGET_IS_PREVIEW=1.")
    c = TestClient(m.app)
    se = SessionLocal()
    try:
        targets = []
        for co in se.query(Company).all():
            if not co.naics: continue
            u = se.query(User).filter(User.company_id == co.id).first()
            if u: targets.append((co.name, m.ct(u.id, co.id), co.bonding_capacity or 0))
    finally:
        se.close()
    for name, tok, bond in targets[:6]:
        for size in ("fit", "any"):
            t0 = time.time()
            r = c.get(f"/api/recompetes?size={size}&refresh=true", headers={"Authorization": "Bearer " + tok})
            d = r.json() if r.status_code == 200 else {"error": r.text[:200]}
            ret = d.get("retrieval", {}); f = d.get("filters", {})
            print(f"[RECOMPETE CHECK] {name} size={size} bonding={bond:,.0f} cap={f.get('max_value')} "
                  f"status={r.status_code} found={d.get('total_found')} scanned={ret.get('scanned')} "
                  f"complete={ret.get('complete')} {time.time()-t0:.1f}s note={d.get('note','')}")
            for b in ret.get("bands", []):
                print(f"    band {b['min']:,.0f}-{'any' if b['max'] is None else format(b['max'], ',.0f')}: scanned {b['scanned']} complete={b['complete']} error={b['error']}")
            for x in (d.get("recompetes") or [])[:3]:
                print(f"    {x['end_date']}  ${x['value']:,.0f}  {x['incumbent'][:40]}  {x['agency'][:40]}")

if __name__ == "__main__":
    main()
