"""Staging only: fill in the last ~120 days of construction notices that were archived before ConstructBid began
storing notices centrally (Dec 15), from SAM.gov's public archived-opportunities files (Data Services, refreshed weekly).

Runs in the preview pre-deploy when HIST_BACKFILL=1 and COPY_TARGET_IS_PREVIEW=1. Adds rows to public_notices only
(source="archive", active="No"); never changes an existing row; never touches company data. Never fails the deploy.
Prints [HISTBF] lines.
"""
import os, sys, json, asyncio, tempfile, collections
from datetime import date, datetime, timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
P = lambda *a: print("[HISTBF]", *a, flush=True)
BASE = "https://sam.gov/api/prod/fileextractservices/v1/api"
DAYS = int(os.environ.get("HIST_BACKFILL_DAYS", "120"))

async def list_files():
    import httpx
    async with httpx.AsyncClient(timeout=60, follow_redirects=True) as c:
        for dom in ("Contract%20Opportunities/Archived%20Data", "Contract%20Opportunities"):
            try:
                r = await c.get(f"{BASE}/listfiles?domain={dom}&privacy=Public")
                P("list", dom, r.status_code, r.text[:600].replace("\n", " "))
            except Exception as e: P("list failed", dom, type(e).__name__)

async def fetch(name, path):
    import httpx
    url = f"{BASE}/download/Contract%20Opportunities/Archived%20Data/{name}?privacy=Public"
    async with httpx.AsyncClient(timeout=httpx.Timeout(60, read=600), follow_redirects=True) as c:
        async with c.stream("GET", url) as r:
            if r.status_code != 200: return f"HTTP {r.status_code}"
            with open(path, "wb") as f:
                async for chunk in r.aiter_bytes(1 << 20): f.write(chunk)
    return os.path.getsize(path)

def main():
    if os.environ.get("HIST_BACKFILL") != "1" or os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": return
    from app import archive as ARCH
    from app.database import SessionLocal
    from sqlalchemy import text
    se = SessionLocal()
    try:
        size = lambda: se.execute(text("SELECT pg_total_relation_size('public_notices')")).scalar() if se.bind.dialect.name == "postgresql" else 0
        before = size(); t = datetime.utcnow()
        c = asyncio.run(ARCH.run(se, DAYS, trigger="staging"))
        P("result", json.dumps(c), "seconds", round((datetime.utcnow() - t).total_seconds(), 1))
        P("public_notices size MB before/after", round(before / 1e6, 1), round(size() / 1e6, 1))
        P("database size MB", round(se.execute(text("SELECT pg_database_size(current_database())")).scalar() / 1e6, 1) if se.bind.dialect.name == "postgresql" else 0)
    except Exception as e: P("failed", type(e).__name__, str(e)[:300])
    finally: se.close()

if __name__ == "__main__":
    try: main()
    except Exception as e: P("failed", type(e).__name__, str(e)[:300])
