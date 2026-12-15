"""One-time: the approved 30-day outage credit, written exactly as PUT /api/admin/companies/{cid}/access does
(complimentary=True, note, granted_by, expires_at = now + 30 days). Runs from the preview service against production.

Safety:
- Only the four approved company IDs, hard-coded. Anything else is refused.
- Only runs when GRANT_OUTAGE_CREDIT=1 and COPY_TARGET_IS_PREVIEW=1 are set, and only once per company: an existing
  complimentary record is left untouched.
- Writes only the company_access table. Plans, trial dates, Stripe fields and customer data are not touched.
- Sends nothing. The live app's next matching run fills these dashboards silently (recovery mode).
"""
import os, sys
from datetime import datetime, timedelta, timezone
import psycopg

APPROVED = {"co-47174cf3": "SandsEnterprise LLC", "co-5ee82118": "TRINITY EQUIPMENT INC",
            "co-f462e76e": "KMC SOLUTIONS, LLC", "co-e2654562": "AMS Networks"}
NOTE = "Outage credit: 30 days after SAM.gov discovery was restored (Dec 2026)"

def norm(u):
    for p in ("postgresql+psycopg://", "postgres://"):
        if u.startswith(p): u = "postgresql://" + u[len(p):]
    return u

def main():
    if os.environ.get("GRANT_OUTAGE_CREDIT") != "1" or os.environ.get("COPY_TARGET_IS_PREVIEW") != "1":
        print("[GRANT] not enabled, skipping"); return
    now = datetime.now(timezone.utc).replace(tzinfo=None); end = now + timedelta(days=30)
    with psycopg.connect(norm(os.environ["SOURCE_DATABASE_URL"])) as c:
        for cid, name in APPROVED.items():
            row = c.execute("SELECT name, plan_status, trial_ends_at, stripe_customer_id, stripe_subscription_id FROM companies WHERE id=%s", (cid,)).fetchone()
            if not row: print(f"[GRANT] {cid} not found, skipped"); continue
            ex = c.execute("SELECT complimentary, expires_at FROM company_access WHERE company_id=%s", (cid,)).fetchone()
            if ex and ex[0]: print(f"[GRANT] {cid} {row[0]!r} already complimentary until {ex[1]}, left unchanged"); continue
            if ex:
                c.execute("UPDATE company_access SET complimentary=true, note=%s, granted_by=%s, expires_at=%s, updated_at=%s WHERE company_id=%s",
                          (NOTE, "liltrickzzz23@gmail.com", end, now, cid))
            else:
                c.execute("INSERT INTO company_access (company_id, complimentary, note, granted_by, granted_at, expires_at, updated_at) VALUES (%s, true, %s, %s, %s, %s, %s)",
                          (cid, NOTE, "liltrickzzz23@gmail.com", now, end, now))
            after = c.execute("SELECT name, plan_status, trial_ends_at, stripe_customer_id, stripe_subscription_id FROM companies WHERE id=%s", (cid,)).fetchone()
            assert after == row, "company record changed"
            print(f"[GRANT] {cid} {row[0]!r}: complimentary until {end.isoformat(timespec='minutes')} UTC; plan={row[1]} trial_ends={row[2]} stripe unchanged", flush=True)
        c.commit()

if __name__ == "__main__":
    main()
