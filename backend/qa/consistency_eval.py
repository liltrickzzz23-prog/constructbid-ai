"""How well the consistency check finds planted mistakes and leaves good text alone. python3 qa/consistency_eval.py [first|second]"""
import sys, os, copy, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "tests"), os.path.dirname(HERE)]
os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/cb_ce.db")
from four_scenarios_data import CASES
import consistency_cases as K
from app import propgen as G, crosscheck as X, package as PK, consistency as CK
KEY = {"roof": "volumes", "elec": "two_part", "reno": "renovation", "small_roof": "small_roof", "boiler": "boiler", "quote": "quote", "conflict": "conflict"}

def build(name):
    c = CASES[KEY[name]]; req = G.requirement_items(c["opp"], c["company"], {}, c["text"]); pps = [{**p, "id": f"pp{i}"} for i, p in enumerate(c["pp"])]
    ans = dict(c["answers"])
    for p in pps:
        v = next((v for k, v in ans.items() if k.startswith("REL__") and p["project_name"].lower().replace(" ", "").startswith(k[5:])), "")
        if v: ans["rel_" + p["id"]] = v
    rv = {"sol_number": c["opp"].get("sam_sol_number") or c["opp"].get("solicitation_number"), "title": c["opp"]["title"]}; secs = []
    for s in G.plan(req, None):
        if name in ("roof", "reno", "elec") and G.base_key(s["key"], s["title"]) in ("subcontracting", "quality", "compliance"): s["included"] = True
        if s["included"]: secs.append({**s, "body": G.draft(s["key"], s["title"], req, c["company"], ans, {"past_performance": pps}, rv, c["price"], c["opp"].get("agency", ""))[0]})
    p = {"title": c["opp"]["title"], "sections": secs, "answers": ans, "price_lines": copy.deepcopy(c["price"]), "acks": {"amendments": [i["id"][6:] for i in req["items"] if i["id"].startswith("amend_")]}, "_sol": rv["sol_number"], "due_date": c["opp"].get("due_date"), "package": {}}
    docs = {}
    for r in PK.rows(p, req, {}): d = "f" + r["id"]; docs[d] = {"name": r["name"].split(" (")[0] + " - FICTIONAL.pdf"}; p["package"][r["id"]] = {"files": [d], "status": "signed"}
    return p, req, c, pps, docs

def add(p, sec, text):
    s = next((s for s in p["sections"] if G.base_key(s["key"], s["title"]) == sec), None) or next(s for s in p["sections"] if G.base_key(s["key"], s["title"]) in ("technical", "capability", "cover", "quote_letter")); s["body"] = (s["body"] or "") + "\n\n" + text

def run(p, req, c, pps, docs):
    rows = PK.rows(p, req, docs); out = [f for f in X.review(p, req, c["company"], c["text"], rows, pps) if not f["answered"]]
    out += [{"kind": "contradiction", "text": x["text"], "id": x["id"]} for x in CK.checks({**p, "_notice": c["text"]}, req, c["company"], G.price_total(p["price_lines"])[0] or None)]
    return out

def evaluate(cases, clean, show=True):
    B = {}; hit = 0; right_kind = 0; miss = []; extra = []
    def base(n):
        if n not in B: B[n] = build(n)
        return copy.deepcopy(B[n][0]), *B[n][1:]
    bf = {n: {f["text"] for f in run(*base(n))} for n in KEY}
    for name, b, ch, kind, words in cases:
        p, req, c, pps, docs = base(b)
        for k, v in ch.items():
            if k == "answers":
                p["answers"].update(v)
                for s in p["sections"]: s["body"] = G.draft(s["key"], s["title"], req, c["company"], p["answers"], {"past_performance": pps}, {"sol_number": p["_sol"], "title": p["title"]}, p["price_lines"], "")[0]
            elif k == "append": add(p, *v)
            elif k == "price": p["price_lines"] += v
            elif k == "replace":
                n0 = sum(v[1] in (s["body"] or "") for s in p["sections"]); assert n0, name
                for s in p["sections"]: s["body"] = (s["body"] or "").replace(v[1], v[2])
        F = run(p, req, c, pps, docs); new = [f for f in F if f["text"] not in bf[b]] if ch else F; m = [f for f in new if words.lower() in (f["text"] + " " + json.dumps(f.get("a") or {}, ensure_ascii=False)).lower()]
        if m: hit += 1; right_kind += any(f["kind"] == kind for f in m)
        else: miss.append((name, [f["text"][:110] for f in new][:3]))
        if show and m and not any(f["kind"] == kind for f in m): print("KIND", name, [f["kind"] for f in m])
    for b, sec, t in clean:
        p, req, c, pps, docs = base(b); add(p, sec, t); new = [f for f in run(p, req, c, pps, docs) if f["text"] not in bf[b] and f["kind"] != "advisory"]
        if new: extra.append((t, new[0]["kind"], new[0]["text"][:120]))
    if show:
        for n in KEY: print("BASE", n, len(bf[n])); [print("     ", x[:230]) for x in bf[n]]
        print(f"FOUND {hit} of {len(cases)} planted, right kind {right_kind}; FALSE ALARMS {len(extra)} of {len(clean)} good sentences"); [print("MISSED", m) for m in miss]; [print("FALSE", e) for e in extra]
    return hit, len(cases), len(extra), len(clean), miss, extra

if __name__ == "__main__":
    w = sys.argv[1] if len(sys.argv) > 1 else "first"; evaluate([c for c in getattr(K, w.upper()) if c[0] not in K.NOT_A_MISTAKE], {"first": K.CLEAN, "second": K.CLEAN2, "third": K.CLEAN3, "fourth": K.CLEAN4}[w])
