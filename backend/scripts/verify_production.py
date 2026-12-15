"""Read-only production verification after the release. Runs from the preview service.

Opens production READ ONLY. Compares with the verified pre-release backup in the preview database (BACKUP_SCHEMA).
Prints [VERIFY] lines; changes nothing anywhere.
"""
import os, sys, json
from collections import Counter
from datetime import date
import psycopg
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import sync as SYNC

def norm(u):
    for p in ("postgresql+psycopg://", "postgres://"):
        if u.startswith(p): u = "postgresql://" + u[len(p):]
    return u

def out(*a): print("[VERIFY]", *a, flush=True)

def main():
    if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": sys.exit("[VERIFY] not the preview environment")
    bk = os.environ.get("BACKUP_SCHEMA", "prod_backup_20261215_0459")
    today = date.today().isoformat()
    with psycopg.connect(norm(os.environ["SOURCE_DATABASE_URL"])) as p, psycopg.connect(norm(os.environ["DATABASE_URL"])) as b:
        p.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        for r in p.execute("SELECT kind, status, trigger, started_at, finished_at, error_kind, counts FROM sync_runs ORDER BY started_at"):
            c = {k: v for k, v in (r[6] or {}).items() if k not in ("naics_filter",)}
            out(f"run {r[0]} {r[1]} trigger={r[2]} started={r[3]:%Y-%m-%d %H:%M:%S} finished={r[4]} error={r[5]} counts={json.dumps(c, default=str)[:400]}")
        for r in p.execute("SELECT company_id, first_matched_at, last_success_at, last_backfill_at, paused_since, last_counts FROM company_sync ORDER BY company_id"):
            out(f"company_sync {r[0]} first={r[1]} last_ok={r[2]} backfill={r[3]} paused={r[4]} counts={r[5]}")
        for r in p.execute("SELECT kind, delivered, created_at, left(message, 140) FROM admin_alerts ORDER BY created_at"):
            out(f"alert {r[0]} delivered={r[1]} at={r[2]:%H:%M:%S} {r[3]!r}")
        try:
            for r in p.execute("SELECT kind, status, is_test, count(*) FROM email_log GROUP BY 1,2,3 ORDER BY 1,2"): out(f"email_log {r}")
        except Exception as e: out(f"email_log not readable: {type(e).__name__}"); p.rollback(); p.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        for r in p.execute("SELECT company_id, complimentary, expires_at, note FROM company_access ORDER BY company_id"):
            out(f"access {r[0]} complimentary={r[1]} expires={r[2]} note={r[3]!r}")

        # Preservation against the verified pre-release backup
        cols = "id, status, notes, outcome, outcome_value, value, company_id"
        before = {r[0]: r for r in b.execute(f"SELECT {cols}, due_date, sam_notice_id, sam_sol_number, title, agency FROM {bk}.opportunities")}
        after = {r[0]: r for r in p.execute(f"SELECT {cols}, due_date, sam_notice_id, sam_sol_number, title, agency, source FROM opportunities")}
        missing = [i for i in before if i not in after]
        user_changed = [i for i in before if i in after and before[i][:7] != after[i][:7]]
        moved = [i for i in before if i in after and before[i][8] != after[i][8]]
        due_changed = [i for i in before if i in after and before[i][7] != after[i][7]]
        cb = {r[0]: r for r in b.execute(f"SELECT id, plan_status, trial_ends_at, stripe_customer_id, stripe_subscription_id FROM {bk}.companies")}
        ca = {r[0]: r for r in p.execute("SELECT id, plan_status, trial_ends_at, stripe_customer_id, stripe_subscription_id FROM companies")}
        ub = b.execute(f"SELECT count(*) FROM {bk}.users").fetchone()[0]
        ua = p.execute("SELECT count(*) FROM users").fetchone()[0]
        out(f"preservation opportunities_before={len(before)} after={len(after)} deleted={len(missing)} user_fields_changed={len(user_changed)} "
            f"company_plan_trial_stripe_changed={sum(1 for k in cb if cb[k] != ca.get(k))} companies={len(cb)}->{len(ca)} users={ub}->{ua}")
        # Merge audit against the incoming notice itself
        bad = 0; nf = 0
        for i in moved:
            d = p.execute("SELECT data FROM public_notices WHERE notice_id=%s", (after[i][8],)).fetchone()
            if not d: nf += 1; continue
            d = d[0] or {}
            if not (SYNC._same_office(before[i][11], d.get("agency")) and SYNC._sol_base(before[i][9]) == SYNC._sol_base(d.get("sam_sol_number"))
                    and SYNC._titles_agree(before[i][10], d.get("title"))): bad += 1
        out(f"merge_audit_vs_incoming_notice moved={len(moved)} violations={bad} incoming_not_found={nf} deadlines_changed_on_existing_rows={len(due_changed)}")
        # Deadlines vs the source, upcoming and past; duplicates among new rows
        pn = {r[0]: (r[1] or {}) for r in p.execute("SELECT notice_id, data FROM public_notices")}
        up = upm = pa = pam = 0
        for i, r in after.items():
            if r[12] != "sam.gov" or r[8] not in pn: continue
            due = pn[r[8]].get("due_date") or ""
            if not (due or r[7]): continue
            past = bool(due) and due < today
            if past: pa += 1
            else: up += 1
            if due != (r[7] or ""):
                if past: pam += 1
                else: upm += 1
        new = [r for i, r in after.items() if i not in before]
        groups = Counter((r[6], SYNC._agency_top(r[11]), SYNC._sol_base(r[9]), SYNC._sol(r[9]), (r[10] or "").strip().lower()) for r in new if r[9])
        exact_dups = sum(1 for v in groups.values() if v > 1)
        nid_dups = sum(1 for v in Counter((r[6], r[8]) for r in new if r[8]).values() if v > 1)
        out(f"deadlines upcoming_match={up-upm}/{up} past_match={pa-pam}/{pa}")
        out(f"new_rows={len(new)} per_company={dict(Counter(r[6] for r in new))} duplicate_same_number_and_title={exact_dups} duplicate_notice_ids={nid_dups}")
        stored = p.execute("SELECT count(*), count(*) FILTER (WHERE active <> 'No') FROM public_notices").fetchone()
        out(f"public_notices stored={stored[0]} active={stored[1]} db_size_mb={round(p.execute('SELECT pg_database_size(current_database())').fetchone()[0]/1e6,1)}")

if __name__ == "__main__":
    main()
