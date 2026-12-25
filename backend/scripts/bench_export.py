"""Holdout notice selection for a benchmark window. This file is part of the frozen selection rules (RUNBOOK.md).

Usage (read-only): python backend/scripts/bench_export.py <from YYYY-MM-DD> <to YYYY-MM-DD> <out.json>
   with SOURCE_DATABASE_URL pointing at the database that holds ConstructBid's central notice copy (production's
   public_notices table: the daily SAM.gov extract plus SAM.gov's weekly archived-opportunities files).
On staging it runs in the pre-deploy when BENCH_EXPORT=1 (see coverage_audit.py), connected read-only, and prints the
file as gzip+base64 chunks in the logs ([BENCHFIX i/n] lines, then [BENCHFIX-SHA]).

Selection rules (fixed before any window notice is seen):
1. A notice is in the window when its SAM.gov posted date (Eastern date as published) is between from and to, inclusive.
2. Construction scope: NAICS starting 23, the listed service NAICS codes, PSC starting Y or Z, or PSC S207/S208/S222
   (coverage_audit.is_construction, unchanged).
3. Award notices are excluded (ingest.stage_key == "award").
4. Every notice is kept, including amendments and archived notices; grouping into procurements and deduplication
   happen later in run.py's group(), the same way production groups them.
5. Nothing is filtered by any contractor profile, so misses can be counted.
Coverage is reported with the file: notices per posted day and source, and the import runs (sync_runs) in the window,
so missing or failed imports are visible instead of silently shrinking the test."""
import os, sys, json, gzip, base64, hashlib, collections, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
FIELDS = ("sam_notice_id", "title", "agency", "naics", "psc_code", "set_aside", "due_date", "sam_type", "pop_city", "pop_state",
          "pop_zip", "pop_country", "value", "sam_posted_date", "sam_sol_number", "sam_active")


def select(rows, lo, hi):
    """rows: iterable of (notice_id, posted_date, source, data dict, description). Returns (notices, coverage)."""
    from app import ingest as ING
    from coverage_audit import is_construction
    out = []; per_day = collections.Counter(); per_src = collections.Counter(); seen = set()
    for nid, posted, src, d, desc in rows:
        d = dict(d or {}); d.setdefault("sam_notice_id", nid); d.setdefault("sam_posted_date", posted)
        p = (d.get("sam_posted_date") or posted or "")[:10]
        if not (lo <= p <= hi) or nid in seen: continue
        if ING.stage_key(d.get("sam_type"), d.get("title")) == "award" or not is_construction(d): continue
        seen.add(nid); per_day[p] += 1; per_src[src or "extract"] += 1
        out.append({k: d.get(k) for k in FIELDS} | {"desc": " ".join((desc or "").split())[:700], "source": src or "extract"})
    out.sort(key=lambda n: (n["sam_posted_date"] or "", n["sam_notice_id"]))
    return out, {"window": [lo, hi], "notices": len(out), "per_day": dict(sorted(per_day.items())), "per_source": dict(per_src)}


def main(argv):
    if len(argv) != 4: sys.exit(__doc__)
    lo, hi, dst = argv[1], argv[2], argv[3]
    url = os.environ.get("SOURCE_DATABASE_URL") or ""
    if not url: sys.exit("SOURCE_DATABASE_URL is not set.")
    from sqlalchemy import create_engine, text
    eng = create_engine(url, connect_args={"options": "-c default_transaction_read_only=on"} if url.startswith("postgres") else {})
    with eng.connect() as c:
        q = text("SELECT notice_id, posted_date, source, data, description_text FROM public_notices WHERE posted_date >= :lo AND posted_date <= :hi")
        rows = [(r[0], r[1], r[2], r[3] if isinstance(r[3], dict) else json.loads(r[3] or "{}"), r[4]) for r in c.execute(q, {"lo": lo, "hi": hi + "T23:59:59"})]
        runs = [dict(kind=r[0], status=r[1], started=str(r[2])) for r in c.execute(text(
            "SELECT kind, status, started_at FROM sync_runs WHERE started_at >= :lo AND started_at <= :hi ORDER BY started_at"), {"lo": lo, "hi": hi + " 23:59:59"})]
    notices, cov = select(rows, lo, hi)
    cov["import_runs"] = collections.Counter(f"{r['kind']}:{r['status']}" for r in runs)
    cov["failed_runs"] = [r for r in runs if r["status"] == "failed"]
    payload = {"coverage": cov, "notices": notices}
    if dst == "-":
        blob = base64.b64encode(gzip.compress(json.dumps(payload).encode(), 9)).decode()
        for i in range(0, len(blob), 40000):
            print(f"[BENCHFIX {i // 40000 + 1}/{(len(blob) + 39999) // 40000}] {blob[i:i + 40000]}", flush=True)
        print(f"[BENCHFIX-SHA] {hashlib.sha256(blob.encode()).hexdigest()} notices={len(notices)}", flush=True)
    else:
        json.dump(notices, open(dst, "x")); json.dump(cov, open(dst + ".coverage.json", "x"), indent=1, default=str)
    print("[BENCHFIX-COVERAGE]", json.dumps(cov, default=str)[:3000], flush=True)


if __name__ == "__main__":
    main(sys.argv)
