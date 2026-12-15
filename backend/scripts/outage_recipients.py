"""Read-only: facts for personalizing the outage-credit emails. Opens production READ ONLY; prints masked addresses only."""
import os, sys
from datetime import date
import psycopg
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import email_out as EMAIL

IDS = ["co-47174cf3", "co-5ee82118", "co-f462e76e", "co-e2654562"]

def norm(u):
    for p in ("postgresql+psycopg://", "postgres://"):
        if u.startswith(p): u = "postgresql://" + u[len(p):]
    return u

def main():
    if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": return
    today = date.today().isoformat()
    with psycopg.connect(norm(os.environ["SOURCE_DATABASE_URL"])) as c:
        c.execute("SET TRANSACTION READ ONLY")
        for cid in IDS:
            co = c.execute("SELECT name, notify_email, notify_enabled, naics, regions, created_at FROM companies WHERE id=%s", (cid,)).fetchone()
            us = c.execute("SELECT name, email, created_at FROM users WHERE company_id=%s ORDER BY created_at", (cid,)).fetchall()
            acc = c.execute("SELECT expires_at FROM company_access WHERE company_id=%s", (cid,)).fetchone()
            cs = c.execute("SELECT last_backfill_at FROM company_sync WHERE company_id=%s", (cid,)).fetchone()
            n_open = c.execute("SELECT count(*) FROM opportunities WHERE company_id=%s AND due_date >= %s", (cid, today)).fetchone()[0]
            n_new = c.execute("SELECT count(*) FROM opportunities WHERE company_id=%s AND created_at >= %s", (cid, cs[0] if cs and cs[0] else today)).fetchone()[0] if cs else 0
            n_new = c.execute("SELECT count(*) FROM opportunities WHERE company_id=%s AND created_at >= '2026-12-15'", (cid,)).fetchone()[0]
            soon = c.execute("SELECT count(*) FROM opportunities WHERE company_id=%s AND due_date >= %s AND due_date <= to_char(current_date + 21, 'YYYY-MM-DD')", (cid, today)).fetchone()[0]
            last_seen = c.execute("SELECT max(created_at) FROM opportunities WHERE company_id=%s AND created_at < '2026-12-15'", (cid,)).fetchone()[0]
            print(f"[OUTAGE] {cid} {co[0]!r} users={[(u[0], EMAIL.mask(u[1]), str(u[2])[:10]) for u in us]} notify={EMAIL.mask(co[1])} alerts_on={co[2]} "
                  f"naics={co[3]} regions={co[4]} signed_up={str(co[5])[:10]} access_until={acc[0] if acc else None} open_now={n_open} added_dec15={n_new} "
                  f"due_in_21_days={soon} last_pre_outage_match={last_seen}", flush=True)

if __name__ == "__main__":
    main()
