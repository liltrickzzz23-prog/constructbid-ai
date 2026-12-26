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


def file_vs_stored(frm="2026-12-08"):
    """Downloads today's PUBLIC SAM.gov extract (the same file production imports) and compares, by posted day, the
    construction notices in it with the notices production stored. Ids are compared in memory; only counts are printed."""
    if os.environ.get("COLLECTION_AUDIT") != "1" or os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": return
    import asyncio, tempfile
    from sqlalchemy import create_engine, text
    from app import sync as SYNC, ingest as ING
    from coverage_audit import is_construction
    url = os.environ.get("SOURCE_DATABASE_URL") or ""
    eng = create_engine(url, connect_args={"options": "-c default_transaction_read_only=on"} if url.startswith("postgres") else {})
    with eng.connect() as c:
        stored = {r[0] for r in c.execute(text("SELECT notice_id FROM public_notices WHERE posted_date >= :f"), {"f": frm})}
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".csv"); tmp.close()
    ok, attempts, info = asyncio.run(SYNC.download_extract(tmp.name))
    P("public_file", "ok" if ok else "failed", attempts, json.dumps(info if isinstance(info, dict) else str(info))[:200])
    if not ok: return
    # NAICS codes listed by the 22 benchmark profiles (benchmark/profiles.json; only backend/ is deployed)
    PROFILE_NAICS = {"236220", "237110", "237310", "237990", "238110", "238160", "238210", "238220", "238320", "238330", "238910", "238990", "561730", "562910"}
    per = collections.defaultdict(collections.Counter); sols = collections.defaultdict(list); naics_missing = collections.Counter(); active_ids = set()
    f, rd, mapping, missing = SYNC._mapped_rows(tmp.name)
    with f:
        for raw in rd:
            n = SYNC.row_to_notice({mapping[k]: v for k, v in raw.items() if k in mapping and mapping[k]})
            if not n: continue
            day = (n.get("sam_posted_date") or "")[:10]
            if day < frm: continue
            con = is_construction(n) and ING.stage_key(n.get("sam_type"), n.get("title")) != "award"
            nid = n["sam_notice_id"]; ins = nid in stored; active_ids.add(nid)
            per[day]["file_all"] += 1; per[day]["file_construction"] += con
            per[day]["stored_all"] += ins; per[day]["stored_construction"] += (con and ins)
            if con: sols[ING.group_key(n)].append(day)
            if con and not ins: naics_missing[(n.get("naics") or "none")[:6]] += 1
    os.unlink(tmp.name)
    later = collections.Counter()
    for g, days in sols.items():
        days.sort()
        for d in days[1:]: later[d] += 1
    for day in sorted(per):
        P("file_vs_stored", day, json.dumps(dict(per[day])), "construction_later_notices_of_an_earlier_procurement", later.get(day, 0))
    P("construction_not_stored_by_naics_top25", json.dumps(naics_missing.most_common(25)))
    archive_check(eng, stored, active_ids, frm)
    P("benchmark_profile_naics_not_stored", json.dumps({k: v for k, v in naics_missing.items() if k in PROFILE_NAICS}))


def archive_check(eng, stored, active_ids, frm):
    """Is SAM.gov's public archived-opportunities file (FY2027, refreshed weekly) a usable recovery source? Counts only."""
    import asyncio, tempfile
    from sqlalchemy import text
    from app import sync as SYNC, ingest as ING, archive as ARCH
    from coverage_audit import is_construction
    with eng.connect() as c:
        inactive = {r[0] for r in c.execute(text("SELECT notice_id FROM public_notices WHERE posted_date >= :f AND active = 'No'"), {"f": frm})}
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".csv"); tmp.close()
    got = asyncio.run(ARCH.download("FY2027_archived_opportunities.csv", tmp.name))
    P("archive_file", got)
    if not isinstance(got, int): return
    per = collections.defaultdict(collections.Counter); arch_ids = set()
    f, rd, mapping, missing = SYNC._mapped_rows(tmp.name)
    with f:
        for raw in rd:
            try: n = SYNC.row_to_notice({mapping[k]: v for k, v in raw.items() if k in mapping and mapping[k]})
            except Exception: continue
            if not n: continue
            day = (n.get("sam_posted_date") or "")[:10]
            if day < frm: continue
            nid = n["sam_notice_id"]; arch_ids.add(nid)
            con = is_construction(n) and ING.stage_key(n.get("sam_type"), n.get("title")) != "award"
            per[day]["archived_construction"] += con; per[day]["archived_construction_not_in_production"] += (con and nid not in stored)
            per[day]["archived_construction_with_description"] += (con and bool(n.get("_description_full")))
    os.unlink(tmp.name)
    for day in sorted(per): P("archive_by_posted_day", day, json.dumps(dict(per[day])))
    P("production_inactive_since_frm", len(inactive), "found_in_archive_file", len(inactive & arch_ids), "still_in_active_file", len(inactive & active_ids),
      "in_neither", len(inactive - arch_ids - active_ids))
    P("production_stored_since_frm", len(stored), "in_neither_public_file", len(stored - arch_ids - active_ids))


if __name__ == "__main__":
    main(); file_vs_stored()
