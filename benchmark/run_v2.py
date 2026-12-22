"""Evaluation of the improved recommendation engine (frozen engine + second-stage assessment). See HOLDOUT2.md.
Usage: python benchmark/run_v2.py <holdout notices.json> <new output.json> <window: H1|H2>

The original benchmark (run.py, FREEZE.md, its notices, judgments and results) is never modified or overwritten.
This script:
- refuses to run unless every engine file matches FREEZE_V2.json (written once by freeze_v2.py before Jan 12, 2027);
- refuses to write over an existing output file;
- refuses notices posted outside the named window, so development-period notices can't be mixed into the test;
- records, for every row, both the frozen engine's label and the improved engine's label, so the two are compared on
  exactly the same notices and the same independent judgments.
The assessment runs without AI analyses (pub=None): the benchmark measures the deterministic engine only, and no paid
AI analysis is spent on it."""
import json, sys, os, collections, datetime, hashlib
HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(HERE, "..", "backend", "app")
WINDOWS = {"H1": ("2026-12-22", "2027-01-11"), "H2": ("2027-01-12", "2027-02-01")}

def sha(f): return hashlib.sha256(open(os.path.join(APP, f), "rb").read()).hexdigest()[:16]

def check_freeze():
    p = os.path.join(HERE, "FREEZE_V2.json")
    if not os.path.exists(p): sys.exit("FREEZE_V2.json is missing: the improved engine has not been frozen, so no fair run is possible. See HOLDOUT2.md.")
    fz = json.load(open(p))
    if fz["frozen_at"][:10] > "2027-01-11": sys.exit("The freeze was recorded after Jan 11, 2027, when holdout notices could already be seen. Not a fair test.")
    for f, h in fz["files"].items():
        if sha(f) != h: sys.exit(f"{f} changed since the improved-engine freeze ({sha(f)} != {h}). See HOLDOUT2.md.")
    return fz

def main(argv):
    if len(argv) != 4 or argv[3] not in WINDOWS: sys.exit(__doc__)
    fz = check_freeze()
    src, dst, win = argv[1], argv[2], argv[3]
    if os.path.exists(dst): sys.exit(f"{dst} already exists; results are never overwritten.")
    lo, hi = WINDOWS[win]
    N = json.load(open(src))
    bad = [n["sam_notice_id"] for n in N if not (lo <= (n.get("sam_posted_date") or "")[:10] <= hi)]
    if bad: sys.exit(f"{len(bad)} notices fall outside the {win} window {lo} to {hi} (first: {bad[0]}).")
    sys.path.insert(0, os.path.join(HERE, "..", "backend"))
    os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/bench_v2.db")
    import app.main as M
    from app import recommend as REC, trades as TR, sync as SYNC, ingest as ING, assess as ASSESS
    P = json.load(open(os.path.join(HERE, "profiles.json")))
    sys.argv = [sys.argv[0]]  # run.py's helpers are reused by reading them, not by running run.py
    ns = {}
    code = open(os.path.join(HERE, "run.py")).read()
    helpers = code[code.index("def group("):code.index("procs = group(N)")]
    exec(compile(helpers, "run.py:helpers", "exec"), {"ING": ING, "M": M, "REC": REC, "datetime": datetime, "os": os}, ns)
    group, as_opp, tier = ns["group"], ns["as_opp"], ns["tier"]
    procs = group(N)
    out = {"window": win, "freeze": fz, "n_notices": len(N), "n_procurements": len(procs), "profiles": {}}
    for pid, cd in P.items():
        ct = {k for k, v in TR.company_trades(cd).items() if v[0] == "service"}
        rows = []
        for grp in procs:
            n = grp[-1]
            by_naics = SYNC._naics_match(n["naics"] or "", cd["naics"])
            prim, _, srcx = TR.notice_scope({"title": n["title"], "naics": n["naics"]}, "")
            by_trade = (SYNC.construction_scope(n["naics"], n["psc_code"]) or SYNC.trade_titled(n)) and srcx.startswith("the title") and bool(prim) and TR.title_covers(ct, prim)
            if not (by_naics or by_trade): continue
            today = datetime.date.fromisoformat((n.get("sam_posted_date") or lo)[:10])
            o = as_opp(n, today)
            r0 = REC.recommend(o, cd, text=n["desc"], today=today)
            r1 = ASSESS.assess(o, cd, dict(r0), pub=None, text=n["desc"], today=today)
            rows.append({"id": n["sam_notice_id"], "title": n["title"], "posted": (n.get("sam_posted_date") or "")[:10],
                         "key_frozen": r0["key"], "tier_frozen": tier(r0), "key_v2": r1["key"], "tier_v2": tier(r1),
                         "eligibility_v2": r1["assess"]["eligibility"], "reason_v2": (r1.get("blocker") or {}).get("text", ""),
                         "sk": REC.sort_key({"rec": r1, "due_date": n["due_date"]})})
        rows.sort(key=lambda x: x["sk"])
        for x in rows: x.pop("sk")
        out["profiles"][pid] = {"name": cd["name"], "rows": rows,
                                "keys_frozen": dict(collections.Counter(x["key_frozen"] for x in rows)), "keys_v2": dict(collections.Counter(x["key_v2"] for x in rows))}
        print(pid, cd["name"][:40], out["profiles"][pid]["keys_v2"])
    json.dump(out, open(dst, "x"))

if __name__ == "__main__":
    main(sys.argv)
