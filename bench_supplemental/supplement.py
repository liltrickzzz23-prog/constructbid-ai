"""D3 supplemental benchmark report. Runs AFTER the frozen pipeline, reads its outputs, writes new files only.
It never changes a frozen script, rule, profile, threshold, judgment or primary result, and its numbers are labeled
"supplemental"; the primary result is whatever the frozen pipeline produced.

Usage:
  python bench_supplemental/supplement.py --window H2 --engine v2 \
      --run run_h2_v2.json --key sample_h2_key.json --judgments judgments_h2.txt \
      [--primary results_h2.json] [--export notices_h2.json] [--origin origin_h2.json] [--gaps collection_gaps.json] \
      --out supplemental_h2      (writes supplemental_h2.json and supplemental_h2.md; refuses to overwrite)
  --engine original reads run.py/sample.py formats (tier "recommended"); v2 reads run_v2/sample_v2 (kind "top5").

Sections (D3): exact frozen-rule results (as produced, plus the same arithmetic recomputed for cross-check);
results by procurement origin (in_window, pre_window amendments, development-encountered, undetermined);
coverage gaps by trade; missing and pruned records; all 22 profiles with zero and fewer-than-five flags;
sample sizes and uncertain judgments; limitations."""
import os, sys, json, argparse, collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEV_FILES = ["benchmark/notices_90d.json", "benchmark/notices_slice2.json"]


def judgments(p):
    J = {}
    for line in open(p):
        line = line.strip()
        if line and not line.startswith("#"):
            a = line.split(maxsplit=2); J[a[0]] = a[1].upper()[0]
    return J


def items_of(key, engine):
    K = json.load(open(key))
    its = K["items"] if isinstance(K, dict) else K
    out = []
    for it in its:
        rec = it.get("kind") == "top5" if engine == "v2" else it.get("tier") == "recommended"
        out.append({"ref": f"{it['pid']}.{it['n']}", "pid": it["pid"], "id": it["id"], "rec": rec, "label": it.get("key_v2") or it.get("key")})
    return out


def stats(rows, J):
    c = collections.Counter()
    for r in rows:
        m = J.get(r["ref"])
        if m is None: c["unjudged"] += 1; continue
        if r["rec"]: c["rec"] += 1; c["rec_" + m] += 1
        else: c["other"] += 1; c["other_" + m] += 1
    pct = lambda a, b: None if not b else round(100 * a / b, 1)
    return {"recommended_judged": c["rec"], "precision_pct": pct(c["rec_R"], c["rec"]), "clearly_incorrect_pct": pct(c["rec_X"], c["rec"]),
            "uncertain_pct": pct(c["rec_U"], c["rec"]), "duplicate_pct": pct(c["rec_D"], c["rec"]),
            "relevant_among_other_items": c["other_R"], "other_judged": c["other"], "unjudged": c["unjudged"],
            "sample_note": "too few to judge (under 10)" if c["rec"] < 10 else ("small sample (under 30)" if c["rec"] < 30 else "")}


def dev_ids_and_sols():
    ids, sols = set(), set()
    sys.path.insert(0, os.path.join(ROOT, "backend"))
    from app import ingest as ING
    for f in DEV_FILES:
        p = os.path.join(ROOT, f)
        if not os.path.exists(p): continue
        for n in json.load(open(p)):
            ids.add(n.get("sam_notice_id")); s = ING.sol_base(n.get("sam_sol_number"))
            if s: sols.add(s)
    return ids, sols


def main(a):
    for ext in (".json", ".md"):
        if os.path.exists(a.out + ext): sys.exit(f"{a.out + ext} exists; supplemental reports are never overwritten.")
    os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/bench_supp.db")
    R = json.load(open(a.run)); J = judgments(a.judgments); its = items_of(a.key, a.engine)
    profiles = json.load(open(os.path.join(ROOT, "benchmark", "profiles.json")))
    rep = {"window": a.window, "engine": a.engine, "label": "SUPPLEMENTAL (D3). The primary result is the frozen pipeline's own output."}
    # 1. exact frozen rules
    rep["frozen_rules"] = {"primary_report": json.load(open(a.primary)) if a.primary else "not supplied: see the frozen pipeline's own report",
                           "recomputed_same_arithmetic_for_cross_check": stats(its, J)}
    # 2. by origin
    origin = json.load(open(a.origin))["notices"] if a.origin else {}
    src = json.load(open(a.origin))["sources_checked"] if a.origin else []
    full_sources = {"active_extract", "FY2027_archive"} <= set(src)
    dev_ids, dev_sols = dev_ids_and_sols()
    sys.path.insert(0, os.path.join(ROOT, "backend")); from app import ingest as ING
    notice = {}
    if a.export:
        for n in json.load(open(a.export)): notice[n["sam_notice_id"]] = n
    def seg(nid):
        n = notice.get(nid, {})
        if nid in dev_ids or (ING.sol_base(n.get("sam_sol_number")) and ING.sol_base(n.get("sam_sol_number")) in dev_sols): return "development_encountered"
        o = origin.get(nid)
        if not o: return "undetermined"
        if o["origin"] == "in_window" and not full_sources: return "undetermined"
        return o["origin"]
    groups = collections.defaultdict(list)
    for it in its: groups[seg(it["id"])].append(it)
    rep["by_origin"] = {k: stats(v, J) | {"items": len(v)} for k, v in sorted(groups.items())}
    rep["origin_sources_checked"] = src or "none (no origin file): every item is 'undetermined' unless it is development-encountered"
    rep["origin_definitions"] = {
        "in_window": "no earlier notice of the same procurement in production's copy, the active file, or the FY2026/FY2027 archived files; no amendment marker; has a solicitation number. Earliest KNOWN, not proven.",
        "pre_window": "an earlier notice of the same procurement exists (an amendment or later notice of an older procurement)",
        "development_encountered": "the notice id or its solicitation number appears in a development-era file (leakage risk)",
        "undetermined": "origin can't be established reliably (no solicitation number, amendment marker without an earlier notice, or sources missing)"}
    # 3. coverage gaps by trade and missing or pruned records (from the collection audit summary, if supplied)
    rep["coverage_gaps"] = json.load(open(a.gaps)) if a.gaps else "not supplied: attach the latest [COLLECT] summary (by NAICS and pruned counts)"
    # 4. all 22 profiles
    rows_by = {pid: v.get("rows", []) for pid, v in R["profiles"].items()}
    per = {}
    for pid, p in profiles.items():
        rows = rows_by.get(pid, [])
        if a.engine == "v2": recs = [r for r in rows if r.get("tier_v2") == "recommended"]
        else: recs = [r for r in rows if r.get("tier") == "recommended"]
        mine = [i for i in its if i["pid"] == pid]
        per[pid] = {"name": p["name"], "matched_notices": len(rows), "recommended": len(recs),
                    "status": "no matched notices" if not rows else ("zero recommendations" if not recs else ("fewer than five" if len(recs) < 5 else "five or more")),
                    "judged_items": sum(1 for i in mine if i["ref"] in J)} | stats(mine, J)
    rep["profiles"] = per
    rep["profiles_zero_recommendations"] = [k for k, v in per.items() if v["recommended"] == 0]
    rep["profiles_fewer_than_five"] = [k for k, v in per.items() if 0 < v["recommended"] < 5]
    rep["uncertain_judgments"] = sorted(r for r, m in J.items() if m == "U")
    rep["limitations"] = [
        "Origin uses the earliest notice found in the sources checked; SAM.gov files and production's copy are incomplete, so 'in_window' is the earliest known, not proof.",
        "Production stored only customer NAICS codes before the D2 decision; misses and supply for unstored trades are understated.",
        "One AI judge (plus the D4 subset); judgments of 'U' are shown, never dropped.",
        "Segments with fewer than 10 recommended items are too small to read."]
    json.dump(rep, open(a.out + ".json", "x"), indent=1, default=str)
    L = [f"# Supplemental benchmark report, window {a.window} ({a.engine} engine)", "", rep["label"], "",
         "| Segment | Items | Recommended judged | Precision | Clearly incorrect | Uncertain | Note |", "|---|---|---|---|---|---|---|"]
    allx = rep["frozen_rules"]["recomputed_same_arithmetic_for_cross_check"]
    L.append(f"| Frozen rules (cross-check) | {len(its)} | {allx['recommended_judged']} | {allx['precision_pct']} | {allx['clearly_incorrect_pct']} | {allx['uncertain_pct']} | {allx['sample_note']} |")
    for k, v in rep["by_origin"].items():
        L.append(f"| {k} | {v['items']} | {v['recommended_judged']} | {v['precision_pct']} | {v['clearly_incorrect_pct']} | {v['uncertain_pct']} | {v['sample_note']} |")
    L += ["", "## All 22 profiles", "", "| Profile | Matched | Recommended | Status | Precision (n) |", "|---|---|---|---|---|"]
    for pid, v in per.items(): L.append(f"| {pid} {v['name'][:40]} | {v['matched_notices']} | {v['recommended']} | {v['status']} | {v['precision_pct']} ({v['recommended_judged']}) |")
    L += ["", "## Limitations", ""] + [f"- {x}" for x in rep["limitations"]]
    open(a.out + ".md", "x").write("\n".join(L) + "\n")
    print(a.out + ".json", a.out + ".md")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    for k in ("window", "engine", "run", "key", "judgments", "out"): ap.add_argument("--" + k, required=True)
    for k in ("primary", "export", "origin", "gaps"): ap.add_argument("--" + k)
    main(ap.parse_args())
