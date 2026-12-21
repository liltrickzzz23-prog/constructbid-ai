"""Draw the blind judging sample from a run (fixed seed) and write the judging sheet without any ConstructBid output."""
import json, sys, random, os
R = json.load(open(sys.argv[1])); P = json.load(open(os.path.join(os.path.dirname(__file__), "profiles.json")))
rnd = random.Random(20261221); items = []
for pid, v in R["profiles"].items():
    rows = v["rows"]
    rec = [r for r in rows if r["tier"] == "recommended"]
    spec = [r for r in rows if r["tier"] == "speculative"]
    hid = [r for r in rows if r["tier"] == "not_shown" and r["key"] in ("outside", "weak", "ineligible", "sub") and r["trade"] >= 45]
    pick = [("recommended", r) for r in rec[:6]] + [("speculative", r) for r in rnd.sample(spec, min(4, len(spec)))] + [("not_shown", r) for r in rnd.sample(hid, min(5, len(hid)))]
    rnd.shuffle(pick)
    for i, (t, r) in enumerate(pick): items.append({"pid": pid, "n": i + 1, "id": r["id"], "tier": t, "key": r["key"]})
json.dump(items, open(os.path.join(os.path.dirname(__file__), "sample_key.json"), "w"), indent=0)
byid = {(pid, r["id"]): r for pid, v in R["profiles"].items() for r in v["rows"]}
with open(os.path.join(os.path.dirname(__file__), "judging_sheet.txt"), "w") as f:
    cur = None
    for it in items:
        if it["pid"] != cur:
            cur = it["pid"]; p = P[cur]
            f.write(f"\n## {cur} {p['name']} | services {', '.join(p['services'])} | NAICS {','.join(p['naics'])} | certs {','.join(p['certifications']) or 'none'} | states {','.join(p['regions'])} | bonding ${p['bonding_capacity']/1e6:g}M\n")
        r = byid[(it["pid"], it["id"])]
        f.write(f"{it['pid']}.{it['n']} | {r['title'][:110]} | {r['agency'][-34:]} | NAICS {r['naics']} PSC {r['psc']} | {r['sa'][:22]} | {r['type'][:20]} | place: {r['place'] or 'not given'} | posted {r['posted']} due {r['due']} | {r['desc'][:260]!r}\n")
print(len(items))
