"""Build the blind judging sheet for the improved-engine evaluation (H2). See HOLDOUT2.md and RUNBOOK.md.
Usage: python benchmark/sample_v2.py <run_v2 output.json> <sheet.txt> <key.json>

For every profile the sheet holds, in shuffled order and without any ConstructBid label:
- every one of its top-five recommendations (fewer when ConstructBid recommended fewer: they are judged as received);
- every other matched notice placed in the profile's states (or anywhere, for a nationwide profile), up to 25, drawn
  with a fixed seed when there are more. These are the miss candidates used for recall.
The key (written separately, never shown to the judge) records which items were top-five recommendations."""
import json, sys, os, random

def top5(rows):
    return [r for r in rows if r["tier_v2"] == "recommended"][:5]

def main(argv):
    if len(argv) != 4: sys.exit(__doc__)
    R = json.load(open(argv[1]))
    for p in argv[2:]:
        if os.path.exists(p): sys.exit(f"{p} exists; judging files are never overwritten.")
    P = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "profiles.json")))
    rnd = random.Random(20270202); items = []; lines = []
    for pid, v in R["profiles"].items():
        rows = v["rows"]; t5 = top5(rows); ids5 = {r["id"] for r in t5}
        regions = P[pid]["regions"]; nationwide = any(x.lower() == "nationwide" for x in regions)
        others = [r for r in rows if r["id"] not in ids5 and (nationwide or (r.get("geo_state") or "") in regions)]
        if len(others) > 25: others = rnd.sample(others, 25)
        pick = [("top5", r) for r in t5] + [("other", r) for r in others]
        rnd.shuffle(pick)
        p = P[pid]
        lines.append(f"\n## {pid} {p['name']} | services {', '.join(p['services'])} | NAICS {','.join(p['naics'])} | certs {','.join(p['certifications']) or 'none'} | states {','.join(regions)} | bonding ${p['bonding_capacity']/1e6:g}M")
        for i, (kind, r) in enumerate(pick):
            items.append({"pid": pid, "n": i + 1, "id": r["id"], "kind": kind, "key_v2": r["key_v2"], "key_frozen": r["key_frozen"]})
            lines.append(f"{pid}.{i+1} | {r['title'][:110]} | {r['agency'][-34:]} | NAICS {r['naics']} PSC {r['psc']} | {(r['sa'] or '')[:22]} | {(r['type'] or '')[:20]} | place: {r['place'] or 'not given'} | posted {r['posted']} due {r['due']} | {r['desc'][:260]!r}")
    open(argv[2], "x").write("# Blind judging sheet (RUBRIC.md). Mark each line R, U, X, or D.\n" + "\n".join(lines) + "\n")
    json.dump({"window": R["window"], "freeze": R["freeze"]["snapshot"]["sha256"], "items": items}, open(argv[3], "x"), indent=0)
    print(len(items), "items for", len(R["profiles"]), "profiles")

if __name__ == "__main__":
    main(sys.argv)
