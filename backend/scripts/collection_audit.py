"""Staging only, read only, aggregate only. How the SAM.gov notice collection that both benchmarks depend on has been
running (Dec 26 assignment, Phase 1).

Connects to SOURCE_DATABASE_URL (production's central notice copy) with a read-only transaction and prints counts and
import-run metadata. It never prints a notice id, title, agency, description or any company data, so no individual
holdout notice is looked at. Runs in the staging pre-deploy when COLLECTION_AUDIT=1 and COPY_TARGET_IS_PREVIEW=1.

Output lines start with [COLLECT]."""
import os, sys, json, collections
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..")); sys.path.insert(0, HERE)


def P(*a): print("[COLLECT]", *a, flush=True)


def main(frm="2026-12-08"):
    if os.environ.get("COLLECTION_AUDIT") != "1" or os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": return
    url = os.environ.get("SOURCE_DATABASE_URL") or ""
    if not url: P("SOURCE_DATABASE_URL is not set"); return
    from sqlalchemy import create_engine, text
    from coverage_audit import is_construction
    eng = create_engine(url, connect_args={"options": "-c default_transaction_read_only=on"} if url.startswith("postgres") else {})
    with eng.connect() as c:
        P("read_only", c.execute(text("SHOW transaction_read_only")).scalar() if url.startswith("postgres") else "n/a")
        P("now_utc", c.execute(text("SELECT now()" if url.startswith("postgres") else "SELECT CURRENT_TIMESTAMP")).scalar())
        # 1. Every import run since frm (metadata and counts only)
        for r in c.execute(text("SELECT kind, trigger, status, started_at, finished_at, counts, error_kind, attempts, "
                                "substr(coalesce(error_detail,''),1,140) FROM sync_runs WHERE started_at >= :f AND kind IN ('extract','archive','api','recovery') "
                                "ORDER BY started_at"), {"f": frm}):
            k = r[5] if isinstance(r[5], dict) else json.loads(r[5] or "{}")
            keep = {x: k.get(x) for x in ("rows", "kept", "new", "updated", "unchanged", "skipped", "deactivated", "deactivation_skipped",
                                          "with_description", "added", "days", "files", "seconds", "last_modified", "size") if x in k}
            P("run", r[0], r[1], r[2], str(r[3])[:19], str(r[4])[:19] if r[4] else None, json.dumps(keep, default=str), r[6] or "", r[7], r[8])
        # 2. Notices by the day they were first stored, and by the day they last changed (UTC), with source
        for label, col in (("first_seen", "first_seen_at"), ("last_changed", "last_changed_at")):
            rows = c.execute(text(f"SELECT date({col}) d, coalesce(source,'extract') s, count(*) FROM public_notices WHERE {col} >= :f GROUP BY 1,2 ORDER BY 1,2"), {"f": frm})
            P(label, json.dumps([[str(a), b, n] for a, b, n in rows]))
        # 3. Notices by posted date column, all and construction scope (counted here, never printed), plus date agreement
        per = collections.defaultdict(collections.Counter)
        mism = collections.Counter(); pruned = collections.Counter()
        for posted, src, active, d, has_desc in c.execute(text(
                "SELECT posted_date, source, active, data, description_text IS NOT NULL FROM public_notices WHERE posted_date >= :f"), {"f": frm}):
            d = d if isinstance(d, dict) else json.loads(d or "{}")
            day = (posted or "")[:10]; dp = (d.get("sam_posted_date") or "")[:10]
            con = is_construction(d)
            per[day]["all"] += 1; per[day]["construction"] += con; per[day][src or "extract"] += 1
            per[day]["inactive"] += (active == "No")
            if con and not has_desc: pruned[day] += 1
            if dp and dp != day:
                key = ("data_date_later" if dp > day else "data_date_earlier") + ("_crosses_dec22" if (day < "2026-12-22") != (dp < "2026-12-22") else "") \
                      + ("_crosses_jan12" if (day < "2027-01-12") != (dp < "2027-01-12") else "")
                mism[key] += 1; mism["construction_" + key] += con
            if not dp: mism["no_data_posted_date"] += 1
        for day in sorted(per): P("posted", day, json.dumps(dict(per[day])), "construction_without_description", pruned.get(day, 0))
        P("posted_date_column_vs_data", json.dumps(dict(mism)))
        # 4. Whole-table retention picture
        for r in c.execute(text("SELECT coalesce(source,'extract'), coalesce(active,'?'), count(*), sum(CASE WHEN description_text IS NULL THEN 1 ELSE 0 END), "
                                "min(posted_date), max(posted_date) FROM public_notices GROUP BY 1,2 ORDER BY 1,2")):
            P("table", r[0], "active=" + r[1], "rows", r[2], "no_description", r[3], "posted", (r[4] or "")[:10], "to", (r[5] or "")[:10])


if __name__ == "__main__":
    main()
