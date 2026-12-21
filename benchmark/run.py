"""Independent historical benchmark. Usage: python benchmark/run.py <notices.json> <out.json>
Notices are grouped into procurements the way production groups them (same office, number and agreeing titles; the
latest notice stands for the group). Each procurement is evaluated as of the day its latest notice was posted.
Tiers: recommended = strong fit, or worth reviewing with the place in the contractor's states; speculative = other
worth-reviewing, watch and blocker items (the Opportunities list); not shown = subcontract, weak, outside, ineligible, closed."""
import json, sys, os, re, collections, datetime
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/bench.db")
import app.main as M
from app import recommend as REC, trades as TR, sync as SYNC, ingest as ING
import hashlib
FROZEN = {"recommend.py": "c1c14f5662f37174", "trades.py": "356cc69d651a7a15", "geo.py": "eb2dc44b5fb671f8", "ingest.py": "4789373c9fddd742"}
if os.environ.get("BENCH_ALLOW_UNFROZEN") != "1":
    for f, h in FROZEN.items():
        got = hashlib.sha256(open(os.path.join(os.path.dirname(__file__), "..", "backend", "app", f), "rb").read()).hexdigest()[:16]
        if got != h: sys.exit(f"{f} changed since the 2026-12-21 freeze ({got} != {h}); this run would not be a fair test. See FREEZE.md.")
P = json.load(open(os.path.join(os.path.dirname(__file__), "profiles.json")))
N = json.load(open(sys.argv[1]))

def group(notices):
    by = {}
    for n in sorted(notices, key=lambda x: x.get("sam_posted_date") or ""):
        k = ING.group_key({"sam_sol_number": n.get("sam_sol_number"), "agency": n.get("agency"), "sam_notice_id": n["sam_notice_id"]})
        g = by.setdefault(k, [])
        for grp in g:
            if ING.same_procurement(grp[-1], n): grp.append(n); break
        else: g.append([n])
    return [grp for gs in by.values() for grp in gs]

def as_opp(n, today=None):
    o = {"title": n["title"] or "", "naics": n["naics"] or "", "set_aside": n["set_aside"] or "", "due_date": n["due_date"] or "", "location": n["pop_state"] or "",
         "pop_state": n["pop_state"] or "", "pop_city": n["pop_city"] or "", "pop_zip": n["pop_zip"] or "", "pop_country": n["pop_country"] or "", "value": n["value"] or 0,
         "sam_type": n["sam_type"] or "", "sam_posted_date": n.get("sam_posted_date") or "", "psc_code": n.get("psc_code") or "", "scope": "", "agency": n["agency"] or ""}
    o["stage"] = M.stage_info(o)
    if today: o["stage"]["open"] = ING.is_open(o, today)       # as of the evaluation day, not the day the benchmark runs
    return o

def tier(r):
    k = r["key"]; g = r["geo"]["class"]
    if k == "strong" or (k == "review" and g == "in_area"): return "recommended"
    if k in ("review", "watch", "blocker"): return "speculative"
    return "not_shown"

procs = group(N)
out = {"n_notices": len(N), "n_procurements": len(procs), "profiles": {}}
for pid, cd in P.items():
    ct = {k for k, v in TR.company_trades(cd).items() if v[0] == "service"}
    rows = []
    for grp in procs:
        n = grp[-1]
        by_naics = SYNC._naics_match(n["naics"] or "", cd["naics"])
        prim, _, src = TR.notice_scope({"title": n["title"], "naics": n["naics"]}, "")
        by_trade = (SYNC.construction_scope(n["naics"], n["psc_code"]) or SYNC.trade_titled(n)) and src.startswith("the title") and bool(prim) and TR.title_covers(ct, prim)
        if not (by_naics or by_trade): continue
        today = datetime.date.fromisoformat(os.environ["BENCH_TODAY"]) if os.environ.get("BENCH_TODAY") else datetime.date.fromisoformat((n.get("sam_posted_date") or "2026-12-01")[:10])
        r = REC.recommend(as_opp(n, today), cd, text=n["desc"], today=today)
        rows.append({"id": n["sam_notice_id"], "versions": len(grp), "title": n["title"], "agency": (n["agency"] or "")[-60:], "naics": n["naics"], "psc": n["psc_code"],
                     "sa": n["set_aside"], "type": n["sam_type"], "posted": (n.get("sam_posted_date") or "")[:10], "due": n["due_date"],
                     "place": f"{n['pop_city'] or ''} {n['pop_state'] or n['pop_country'] or ''}".strip(), "desc": n["desc"][:600],
                     "key": r["key"], "label": r["label"], "tier": tier(r), "trade": r["trade"]["score"], "geo": r["geo"]["class"], "geo_state": r["geo"]["state"],
                     "geo_src": r["geo"]["source"], "sk": REC.sort_key({"rec": r, "due_date": n["due_date"]})})
    rows.sort(key=lambda x: x["sk"])
    for x in rows: x.pop("sk")
    out["profiles"][pid] = {"name": cd["name"], "rows": rows, "tiers": dict(collections.Counter(x["tier"] for x in rows)), "keys": dict(collections.Counter(x["key"] for x in rows))}
    print(pid, cd["name"][:40], out["profiles"][pid]["keys"])
json.dump(out, open(sys.argv[2], "w"))
