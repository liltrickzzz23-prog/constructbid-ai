"""Score the improved engine's H2 evaluation from blind judgments. See HOLDOUT2.md.
Usage: python benchmark/score_v2.py <key.json> <judgments.txt> <report.json>

Judgments file: one line per item, "p01.3 R short reason" (R relevant, U uncertain, X clearly incorrect, D duplicate).

Reported, overall and per profile:
- top-five precision: share of top-five recommendations judged R (target at least 85%). Profiles with fewer than five
  recommendations are scored on what they actually received; profiles with none are listed separately.
- clearly-incorrect rate: share of top-five recommendations judged X (target under 5%).
- uncertain and duplicate shares, so precision isn't flattered by leaving them out.
- recall, separately: relevant items found among all judged items (top five plus miss candidates) and how many of
  them were in the top five. Missed relevant items are listed by notice id.
Sample sizes are always shown. Fewer than 10 judged top-five items overall is reported as too few to judge."""
import json, sys, os, collections

def main(argv):
    if len(argv) != 4: sys.exit(__doc__)
    if os.path.exists(argv[3]): sys.exit(f"{argv[3]} exists; reports are never overwritten.")
    K = json.load(open(argv[1]))
    J = {}
    for line in open(argv[2]):
        line = line.strip()
        if not line or line.startswith("#"): continue
        ref, mark = line.split()[:2]
        J[ref] = mark.upper()[0]
    per = {}; tot = collections.Counter(); missed = []; none = []
    by_pid = collections.defaultdict(list)
    for it in K["items"]: by_pid[it["pid"]].append(it)
    for pid, its in by_pid.items():
        c = collections.Counter()
        for it in its:
            m = J.get(f"{pid}.{it['n']}")
            if m is None: c["unjudged"] += 1; continue
            if it["kind"] == "top5": c["t5"] += 1; c["t5_" + m] += 1
            if m == "R": c["relevant_all"] += 1; c["relevant_in_t5"] += it["kind"] == "top5"
            if m == "R" and it["kind"] != "top5": missed.append({"pid": pid, "id": it["id"], "engine_key": it["key_v2"]})
        if c["t5"] == 0: none.append(pid)
        per[pid] = dict(c); tot.update(c)
    def pct(a, b): return None if not b else round(100 * a / b, 1)
    rep = {"window": K["window"], "freeze_snapshot": K["freeze"],
           "top5": {"judged": tot["t5"], "precision_pct": pct(tot["t5_R"], tot["t5"]), "clearly_incorrect_pct": pct(tot["t5_X"], tot["t5"]),
                    "uncertain_pct": pct(tot["t5_U"], tot["t5"]), "duplicate_pct": pct(tot["t5_D"], tot["t5"]),
                    "verdict": "too few to judge" if tot["t5"] < 10 else ("meets targets" if tot["t5"] and tot["t5_R"] / tot["t5"] >= .85 and tot["t5_X"] / tot["t5"] < .05 else "misses targets")},
           "recall": {"relevant_found": tot["relevant_all"], "relevant_in_top5": tot["relevant_in_t5"], "recall_pct": pct(tot["relevant_in_t5"], tot["relevant_all"]),
                      "note": "Recall is over judged items only (top five plus up to 25 miss candidates per profile), not over every notice."},
           "missed_relevant": missed, "profiles_with_no_recommendations": none, "unjudged_items": tot["unjudged"], "per_profile": per}
    json.dump(rep, open(argv[3], "x"), indent=2)
    print(json.dumps({k: rep[k] for k in ("top5", "recall")}, indent=2))

if __name__ == "__main__":
    main(sys.argv)
