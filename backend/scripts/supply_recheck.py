"""Staging only, stores nothing (SUPPLY_RECHECK=1). Repeats the Dec 21 supply assessment (benchmark/supply_90d.json) with
the archived notices that assessment could not see.

The original read SAM.gov's daily public file, every trade included. That file drops a notice once it is archived, so
older weeks were thin. This adds SAM.gov's public archived file for the same 90 days (Sep 22 to Dec 21, 2026).
A row posted on or after Dec 22 (the benchmark holdout windows) is dropped on its date before anything else is read.
Same frozen engine, grouping and as-of-posting-day rule as benchmark/run.py. Prints counts only, as [RECHECK] lines."""
import os, sys, json, asyncio, tempfile, collections, statistics
from datetime import date
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..")); sys.path.insert(0, HERE)
FROM, TO = "2026-09-22", "2026-12-21"
def P(*a): print("[RECHECK]", *a, flush=True)


def read(path, src, keep):
    from app import sync as SYNC, ingest as ING
    from coverage_audit import is_construction
    c = collections.Counter()
    f, rd, mapping, missing = SYNC._mapped_rows(path)
    if missing: P(src, "missing columns", missing); return c
    pcol = [k for k, v in mapping.items() if v == "posted"][0]
    with f:
        for raw in rd:
            c["rows"] += 1
            day = (raw.get(pcol) or "").strip()[:10]
            if not (FROM <= day <= TO): continue
            try: n = SYNC.row_to_notice({mapping[k]: v for k, v in raw.items() if k in mapping and mapping[k]})
            except Exception: c["bad"] += 1; continue
            if not n or ING.stage_key(n.get("sam_type"), n.get("title")) == "award" or not is_construction(n): continue
            c["construction"] += 1
            if n["sam_notice_id"] in keep: c["already"] += 1; continue
            keep[n["sam_notice_id"]] = {k: n.get(k) for k in ("sam_notice_id", "title", "agency", "naics", "psc_code", "set_aside", "due_date", "sam_type", "pop_city",
                "pop_state", "pop_zip", "pop_country", "value", "sam_posted_date", "sam_sol_number")} | {"desc": " ".join((n.get("_description_full") or "").split())[:700], "src": src}
    return c


def group(notices):
    from app import ingest as ING
    by = {}
    for n in sorted(notices, key=lambda x: x.get("sam_posted_date") or ""):
        k = ING.group_key({"sam_sol_number": n.get("sam_sol_number"), "agency": n.get("agency"), "sam_notice_id": n["sam_notice_id"]})
        g = by.setdefault(k, [])
        for grp in g:
            if ING.same_procurement(grp[-1], n): grp.append(n); break
        else: g.append([n])
    return [grp for gs in by.values() for grp in gs]


def as_opp(n, today):
    import app.main as M
    from app import ingest as ING
    o = {"title": n["title"] or "", "naics": n["naics"] or "", "set_aside": n["set_aside"] or "", "due_date": n["due_date"] or "", "location": n["pop_state"] or "",
         "pop_state": n["pop_state"] or "", "pop_city": n["pop_city"] or "", "pop_zip": n["pop_zip"] or "", "pop_country": n["pop_country"] or "", "value": n["value"] or 0,
         "sam_type": n["sam_type"] or "", "sam_posted_date": n.get("sam_posted_date") or "", "psc_code": n.get("psc_code") or "", "scope": "", "agency": n["agency"] or ""}
    o["stage"] = M.stage_info(o); o["stage"]["open"] = ING.is_open(o, today)
    return o


def evaluate(notices, profiles):
    """{profile: [(posted day, key, naics, source)]} with the same candidate rule as benchmark/run.py."""
    from app import recommend as REC, trades as TR, sync as SYNC
    procs = group(notices); out = {}
    for pid, cd in profiles.items():
        ct = {k for k, v in TR.company_trades(cd).items() if v[0] == "service"}; rows = []
        for grp in procs:
            n = grp[-1]
            prim, _, src = TR.notice_scope({"title": n["title"], "naics": n["naics"]}, "")
            by_trade = (SYNC.construction_scope(n["naics"], n["psc_code"]) or SYNC.trade_titled(n)) and src.startswith("the title") and bool(prim) and TR.title_covers(ct, prim)
            if not (SYNC._naics_match(n["naics"] or "", cd["naics"]) or by_trade): continue
            day = n["sam_posted_date"][:10]; today = date.fromisoformat(day)
            r = REC.recommend(as_opp(n, today), cd, text=n["desc"], today=today)
            rows.append((day, r["key"], n["naics"] or "", n.get("src")))
        out[pid] = rows
    return len(procs), out


def summary(tag, res, stored=None):
    from app import sync as SYNC
    per = {}
    for pid, rows in res.items():
        s = [r for r in rows if r[1] == "strong"]
        per[pid] = {"strong": len(s), "per_month": round(len(s) / 3, 1), "m1": sum(r[0] < "2026-10-22" for r in s), "m2": sum("2026-10-22" <= r[0] < "2026-11-21" for r in s),
                    "m3": sum(r[0] >= "2026-11-21" for r in s), "review": sum(r[1] == "review" for r in rows), "from_archive": sum(r[3] == "archive" for r in s)}
        if stored is not None: per[pid]["strong_in_stored_trades"] = sum(SYNC._naics_match(r[2], stored) for r in s)
        P(tag, pid, json.dumps(per[pid]))
    v = [p["strong"] / 3 for p in per.values()]
    P(tag, "median_per_month", round(statistics.median(v), 2), "under_one", sum(x < 1 for x in v), "none", sum(x == 0 for x in v), "of", len(v))


def main():
    if os.environ.get("SUPPLY_RECHECK") != "1" or os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": return
    from app import sync as SYNC, archive as ARCH
    profiles = json.load(open(os.path.join(HERE, "cov_profiles.json")))
    stored = None
    try:
        from sqlalchemy import create_engine, text
        u = os.environ.get("SOURCE_DATABASE_URL") or ""
        u = u.replace("postgres://", "postgresql+psycopg://", 1) if u.startswith("postgres://") else u.replace("postgresql://", "postgresql+psycopg://", 1)
        with create_engine(u, connect_args={"options": "-c default_transaction_read_only=on"}).connect() as c:
            k = c.execute(text("SELECT counts FROM sync_runs WHERE kind='extract' AND status IN ('success','success_zero') AND counts::text LIKE '%naics_filter%' ORDER BY started_at DESC LIMIT 1")).scalar()
            stored = (k if isinstance(k, dict) else json.loads(k))["naics_filter"]; P("production trade filter before D2:", len(stored), "codes")
    except Exception as e: P("stored filter unavailable", type(e).__name__)
    keep = {}
    def one(name, dl, src):
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".csv"); tmp.close()
        try:
            got = asyncio.run(dl(tmp.name)); P("file", name, got if isinstance(got, (int, str)) else got[0])
            if isinstance(got, str) or (isinstance(got, tuple) and not got[0]): return
            P(name, json.dumps(dict(read(tmp.name, src, keep))))
        finally: os.unlink(tmp.name)
    one("active", SYNC.download_extract, "active")
    active_only = list(keep.values())
    for fy in ARCH.files_for(date.fromisoformat(FROM), date.fromisoformat(TO)): one(fy, lambda p, fy=fy: ARCH.download(fy, p), "archive")
    allr = list(keep.values())
    bad = [n for n in allr if not (FROM <= n["sam_posted_date"][:10] <= TO)]
    if bad: P("STOP: rows outside the window", len(bad)); return
    P("last posted day used", max(n["sam_posted_date"][:10] for n in allr))
    wk = collections.defaultdict(collections.Counter)
    for n in allr:
        d = date.fromisoformat(n["sam_posted_date"][:10]).isocalendar(); wk[f"{d[0]}-W{d[1]:02d}"][n["src"]] += 1
    for w in sorted(wk): P("week", w, json.dumps(dict(wk[w])))
    if stored is not None:
        P("construction notices", len(allr), "in production's stored trades", sum(SYNC._naics_match(n["naics"] or "", stored) for n in allr))
    n, res = evaluate(allr, profiles); P("procurements", n); summary("full", res, stored)
    pn, pres = evaluate([x for x in allr if stored is None or SYNC._naics_match(x["naics"] or "", stored)], profiles); summary("stored_trades_only", pres)
    P("done; nothing stored")
