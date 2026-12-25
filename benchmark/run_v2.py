"""Evaluation of the improved recommendation engine (frozen engine + second-stage assessment). See HOLDOUT2.md.
Usage: python benchmark/run_v2.py <holdout notices.json> <new output.json> <window: H1|H2>

The original benchmark (run.py, FREEZE.md, its notices, judgments and results) is never modified or overwritten.
This script:
- refuses to run unless benchmark/freeze_v2/ (written once by freeze_v2.py before Jan 12, 2027) is intact, and evaluates
  the frozen snapshot inside it rather than the live code;
- refuses to write over an existing output file;
- refuses notices posted outside the named window, so development-period notices can't be mixed into the test;
- records, for every row, both the frozen engine's label and the improved engine's label, so the two are compared on
  exactly the same notices and the same independent judgments.
The assessment runs without AI analyses (pub=None): the benchmark measures the deterministic engine only, and no paid
AI analysis is spent on it."""
import json, sys, os, collections, datetime, hashlib
HERE = os.path.dirname(os.path.abspath(__file__))
WINDOWS = {"H1": ("2026-12-22", "2027-01-11"), "H2": ("2027-01-12", "2027-02-01")}

def sha_full(p): return hashlib.sha256(open(p, "rb").read()).hexdigest()

ORIGINAL = {"recommend.py": "c1c14f5662f37174", "trades.py": "356cc69d651a7a15", "geo.py": "eb2dc44b5fb671f8", "ingest.py": "4789373c9fddd742"}

def check_freeze():
    """Verify the freeze manifest and snapshot, then unpack the snapshot. The evaluation imports the snapshot,
    never the live code, so development after the freeze cannot change what is measured."""
    import tarfile, tempfile
    d = os.path.join(HERE, "freeze_v2"); p = os.path.join(d, "FREEZE_V2.json"); tz = os.path.join(d, "engine_v2.tar.gz")
    if not os.path.exists(p) or not os.path.exists(tz):
        sys.exit("benchmark/freeze_v2/ is missing: the improved engine was not frozen, so no fair run is possible. See HOLDOUT2.md.")
    fz = json.load(open(p))
    if fz["frozen_at"][:10] > "2027-01-11": sys.exit("The freeze was recorded after Jan 11, 2027, when holdout notices could already be seen. Not a fair test.")
    if sha_full(tz) != fz["snapshot"]["sha256"]: sys.exit("engine_v2.tar.gz does not match the manifest's SHA-256. Stop.")
    root = tempfile.mkdtemp(prefix="engine_v2_")
    with tarfile.open(tz) as tf: tf.extractall(root, filter="data")
    for rel, h in fz["snapshot"]["files"].items():
        if sha_full(os.path.join(root, rel)) != h: sys.exit(f"{rel} in the snapshot differs from the manifest. Stop.")
    for f, h in ORIGINAL.items():
        if sha_full(os.path.join(root, "backend", "app", f))[:16] != h: sys.exit(f"{f} in the snapshot is not the original Dec 21 file. Stop.")
    return fz, root

def main(argv):
    if len(argv) != 4 or argv[3] not in WINDOWS: sys.exit(__doc__)
    fz, SNAP = check_freeze()
    src, dst, win = argv[1], argv[2], argv[3]
    if os.path.exists(dst): sys.exit(f"{dst} already exists; results are never overwritten.")
    lo, hi = WINDOWS[win]
    N = json.load(open(src))
    bad = [n["sam_notice_id"] for n in N if not (lo <= (n.get("sam_posted_date") or "")[:10] <= hi)]
    if bad: sys.exit(f"{len(bad)} notices fall outside the {win} window {lo} to {hi} (first: {bad[0]}).")
    sys.path.insert(0, os.path.join(SNAP, "backend"))
    os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/bench_v2.db")
    import app.main as M
    from app import recommend as REC, trades as TR, sync as SYNC, ingest as ING, assess as ASSESS
    P = json.load(open(os.path.join(SNAP, "benchmark", "profiles.json")))
    sys.argv = [sys.argv[0]]  # run.py's helpers are reused by reading them, not by running run.py
    ns = {}
    code = open(os.path.join(SNAP, "benchmark", "run.py")).read()
    helpers = code[code.index("def group("):code.index("procs = group(N)")]
    exec(compile(helpers, "run.py:helpers", "exec"), {"ING": ING, "M": M, "REC": REC, "datetime": datetime, "os": os}, ns)
    group, as_opp, tier = ns["group"], ns["as_opp"], ns["tier"]
    procs = group(N)
    days = collections.Counter((n.get("sam_posted_date") or "")[:10] for n in N)
    d0 = datetime.date.fromisoformat(lo); d1 = datetime.date.fromisoformat(hi)
    empty = [(d0 + datetime.timedelta(i)).isoformat() for i in range((d1 - d0).days + 1) if days[(d0 + datetime.timedelta(i)).isoformat()] == 0]
    coverage = {"notices_per_day": dict(sorted(days.items())), "days_with_no_notices": empty,
                "note": "Weekend days are often empty. A weekday with no notices suggests a missing import and must be reported."}
    out = {"window": win, "freeze": fz, "coverage": coverage, "imported_from": "snapshot " + fz["snapshot"]["sha256"][:16], "n_notices": len(N), "n_procurements": len(procs), "profiles": {}}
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
            rows.append({"id": n["sam_notice_id"], "title": n["title"], "posted": (n.get("sam_posted_date") or "")[:10], "agency": (n["agency"] or "")[-60:],
                         "naics": n["naics"], "psc": n["psc_code"], "sa": n["set_aside"], "type": n["sam_type"], "due": n["due_date"],
                         "place": f"{n['pop_city'] or ''} {n['pop_state'] or n['pop_country'] or ''}".strip(), "desc": (n["desc"] or "")[:600], "geo_state": n["pop_state"] or "",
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
