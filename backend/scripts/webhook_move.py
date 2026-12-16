"""Staging: free up Resend's single webhook slot for production by removing staging's endpoint. Prints counts only."""
import os, sys, asyncio
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1" or os.environ.get("WEBHOOK_MOVE") != "1": sys.exit(0)
from app import email_out as EMAIL
async def main():
    r = await EMAIL._resend("GET", "/webhooks")
    hooks = (r.json() or {}).get("data", []) if r.status_code == 200 else []
    mine = [w for w in hooks if "constructbid-preview" in (w.get("endpoint") or "")]
    for w in mine:
        d = await EMAIL._resend("DELETE", f"/webhooks/{w['id']}"); print(f"[WEBHOOK] removed staging webhook: HTTP {d.status_code}")
    print(f"[WEBHOOK] webhooks now: {len(hooks) - len(mine)} (production endpoint present: {any('constructbidai.com/api' in (w.get('endpoint') or '') for w in hooks)})")
asyncio.run(main())
