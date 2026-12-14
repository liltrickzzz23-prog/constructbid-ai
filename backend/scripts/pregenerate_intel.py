"""Preview helper: run the same pre-generation the production refresh does, for one company.

    COPY_TARGET_IS_PREVIEW=1 PREGEN_COMPANY_ID=co-xxx PREGEN_LIMIT=10 python -m scripts.pregenerate_intel
"""
import os, sys, asyncio
from app.database import SessionLocal, Company
import app.main as m

async def main():
    if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": sys.exit("[PREGEN] Preview only.")
    se = SessionLocal()
    try:
        for cid in [c for c in os.environ.get("PREGEN_COMPANY_ID", "").split(",") if c]:
            co = se.query(Company).filter(Company.id == cid).first()
            if not co: print(f"[PREGEN] {cid} not found"); continue
            cd = m.c2d(co)
            if not cd.get("sam_api_key"): cd["sam_api_key"] = os.environ.get("AUDIT_SAM_KEY", "")
            n = await m.pregenerate_intel(se, cd, limit=int(os.environ.get("PREGEN_LIMIT", "10")))
            print(f"[PREGEN] {co.name}: analyzed {n}")
    finally:
        se.close()

if __name__ == "__main__":
    asyncio.run(main())
