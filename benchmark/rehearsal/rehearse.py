"""Full dry run of both benchmark pipelines on SYNTHETIC data. Never reads holdout notices.

Usage: python benchmark/rehearsal/rehearse.py <empty work dir>

Synthetic data = the 438 development notices in benchmark/notices_slice2.json (posted Aug to Sep 2026, already used
during development, so nothing new is learned from them), with ids prefixed "SYN-" and posted and due dates shifted
into the window being rehearsed, keeping each notice's weekday and its posted-to-due gap. Shifted notices are not real
holdout notices and their results mean nothing about accuracy: the run only proves the steps work end to end.

Steps rehearsed, each in the work dir, never in benchmark/ itself:
 1. bench_export.select() on synthetic rows, including edge cases (amended later, award, duplicate id, missing
    description, outside the window), to show what the frozen selection rule keeps.
 2. Original engine: run.py -> sample.py (in a temporary copy, as RUNBOOK 3.3 says) -> judging sheet and key.
 3. Improved engine: run_v2.py (frozen snapshot) -> sample_v2.py -> score_v2.py.
 4. A mechanical stand-in judge that reads ONLY the judging sheet (never the key or run files) and applies a crude
    version of RUBRIC.md, to test the scoring arithmetic. The real judge is a separate blind agent (see JUDGING.md).
 5. Checks that no file under benchmark/ changed (SHA-256 of every file before and after)."""
import os, sys, json, shutil, subprocess, hashlib, datetime, re, collections, glob

HERE = os.path.dirname(os.path.abspath(__file__)); BENCH = os.path.dirname(HERE); ROOT = os.path.dirname(BENCH)
PY = sys.executable


def tree_hash(d):
    out = {}
    for p in sorted(glob.glob(os.path.join(d, "**", "*"), recursive=True)):
        if os.path.isfile(p) and "__pycache__" not in p and "/rehearsal/" not in p:
            out[os.path.relpath(p, d)] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    return out


def shift(notices, lo, days=21):
    """Move posted and due dates into [lo, lo+days-1], same weekday pattern and gap."""
    base = min(datetime.date.fromisoformat(n["sam_posted_date"][:10]) for n in notices)
    lo = datetime.date.fromisoformat(lo)
    align = (base.weekday() - lo.weekday()) % 7          # days is a multiple of 7, so weekdays are kept
    out = []
    for n in notices:
        p = datetime.date.fromisoformat(n["sam_posted_date"][:10])
        new_p = lo + datetime.timedelta(((p - base).days + align) % days)
        delta = new_p - p
        m = dict(n); m["sam_notice_id"] = "SYN-" + n["sam_notice_id"]
        m["sam_posted_date"] = new_p.isoformat() + n["sam_posted_date"][10:]
        if n.get("due_date"):
            try: m["due_date"] = (datetime.date.fromisoformat(n["due_date"][:10]) + delta).isoformat() + n["due_date"][10:]
            except ValueError: pass
        out.append(m)
    return out


def stand_in_judge(sheet, out):
    """Crude RUBRIC stand-in from the sheet text only: X when the place is a state outside the profile's states,
    R when the place is in its states and the NAICS is one it lists, otherwise U."""
    prof = None; lines = ["# MECHANICAL STAND-IN JUDGE (rehearsal only, not a real judgment)"]
    for line in open(sheet):
        if line.startswith("## "):
            m = re.search(r"NAICS ([\d,]+).*states ([A-Za-z,]+)", line)
            prof = (set(m.group(1).split(",")), set(m.group(2).split(","))) if m else (set(), set())
            continue
        m = re.match(r"(p\d+\.\d+) \|", line)
        if not m or prof is None: continue
        place = re.search(r"place: ([^|]*)\|", line); place = (place.group(1).strip() if place else "")
        st = place.split()[-1] if place and place != "not given" else ""
        naics = re.search(r"NAICS (\d+)", line); naics = naics.group(1) if naics else ""
        nationwide = any(s.lower() == "nationwide" for s in prof[1])
        if st and len(st) == 2 and not nationwide and st not in prof[1]: j = "X outside the states"
        elif (st in prof[1] or nationwide) and naics in prof[0]: j = "R in area, listed NAICS"
        else: j = "U needs a check"
        lines.append(f"{m.group(1)} {j}")
    open(out, "w").write("\n".join(lines) + "\n")


def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode: raise SystemExit(f"FAILED: {' '.join(cmd)}\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}")
    return r.stdout


def main(work):
    os.makedirs(work, exist_ok=False)
    before = tree_hash(BENCH); rep = {"started": datetime.datetime.now().isoformat(timespec="seconds")}
    dev = json.load(open(os.path.join(BENCH, "notices_slice2.json")))
    # 1. selection rule on synthetic rows
    sys.path.insert(0, os.path.join(ROOT, "backend")); sys.path.insert(0, os.path.join(ROOT, "backend", "scripts"))
    import bench_export as BE
    h2 = shift(dev, "2027-01-12")
    rows = [(n["sam_notice_id"], n["sam_posted_date"], "extract", {k: v for k, v in n.items() if k != "desc"}, n.get("desc")) for n in h2]
    def edge(i, nid, **chg):
        d = dict(rows[i][3]); d.update(chg); d["sam_notice_id"] = nid; return d
    # first stored Jan 20 (column), then amended Feb 5: the stored data now carries the amendment's posted date
    rows.append(("SYN-amended-later", "2027-01-20", "extract", edge(0, "SYN-amended-later", sam_posted_date="2027-02-05"), "text"))
    # first posted Dec 30 (before the window), amended Jan 15 inside it
    rows.append(("SYN-amended-into", "2026-12-30", "extract", edge(5, "SYN-amended-into", sam_posted_date="2027-01-15"), "text"))
    rows.append(("SYN-award", "2027-01-20", "extract", edge(1, "SYN-award", sam_type="Award Notice"), "text"))
    rows.append((rows[2][0], rows[2][1], "archive", rows[2][3], rows[2][4]))       # same id again from the archive file
    rows.append(("SYN-no-desc", "2027-01-21", "extract", edge(3, "SYN-no-desc", sam_posted_date="2027-01-21"), None))
    rows.append(("SYN-outside", "2027-02-10", "extract", edge(4, "SYN-outside", sam_posted_date="2027-02-10"), "text"))
    kept, cov = BE.select(rows, "2027-01-12", "2027-02-01")
    ids = {n["sam_notice_id"] for n in kept}
    rep["selection"] = {"input_rows": len(rows), "kept": len(kept), "per_source": cov["per_source"],
                        "amended_later_kept": "SYN-amended-later" in ids, "amended_into_window_kept": "SYN-amended-into" in ids, "award_kept": "SYN-award" in ids,
                        "duplicate_id_kept_once": sum(1 for n in kept if n["sam_notice_id"] == rows[2][0]) == 1,
                        "no_description_kept": "SYN-no-desc" in ids, "no_description_desc": next((n["desc"] for n in kept if n["sam_notice_id"] == "SYN-no-desc"), None),
                        "outside_kept": "SYN-outside" in ids}
    syn_h2 = os.path.join(work, "notices_syn_h2.json"); json.dump(kept, open(syn_h2, "w"))
    # 2. original engine on synthetic H1-shaped data, sample.py in a temp copy
    h1 = shift(dev, "2026-12-22"); syn_h1 = os.path.join(work, "notices_syn_h1.json"); json.dump(h1, open(syn_h1, "w"))
    run([PY, os.path.join(BENCH, "run.py"), syn_h1, os.path.join(work, "run_syn_h1_original.json")])
    tmpb = os.path.join(work, "bench_copy"); shutil.copytree(BENCH, tmpb, ignore=shutil.ignore_patterns("rehearsal", "__pycache__"))
    run([PY, os.path.join(tmpb, "sample.py"), os.path.join(work, "run_syn_h1_original.json")])
    shutil.copy(os.path.join(tmpb, "judging_sheet.txt"), os.path.join(work, "judging_sheet_syn_h1.txt"))
    shutil.copy(os.path.join(tmpb, "sample_key.json"), os.path.join(work, "sample_key_syn_h1.json"))
    key1 = json.load(open(os.path.join(work, "sample_key_syn_h1.json")))
    rep["original"] = {"notices": len(h1), "sheet_items": len(key1), "tiers_in_sample": dict(collections.Counter(k["tier"] for k in key1)),
                       "sheet_mentions_labels": any(w in open(os.path.join(work, "judging_sheet_syn_h1.txt")).read() for w in ("strong_fit", "recommended", "speculative", "not_shown"))}
    # 3. improved engine on synthetic H2
    out = run([PY, os.path.join(BENCH, "run_v2.py"), syn_h2, os.path.join(work, "run_syn_h2_v2.json"), "H2"])
    R = json.load(open(os.path.join(work, "run_syn_h2_v2.json")))
    run([PY, os.path.join(BENCH, "sample_v2.py"), os.path.join(work, "run_syn_h2_v2.json"), os.path.join(work, "judging_sheet_syn_h2.txt"), os.path.join(work, "key_syn_h2.json")])
    sheet = open(os.path.join(work, "judging_sheet_syn_h2.txt")).read()
    stand_in_judge(os.path.join(work, "judging_sheet_syn_h2.txt"), os.path.join(work, "judgments_syn_h2.txt"))
    run([PY, os.path.join(BENCH, "score_v2.py"), os.path.join(work, "key_syn_h2.json"), os.path.join(work, "judgments_syn_h2.txt"), os.path.join(work, "results_syn_h2.json")])
    S = json.load(open(os.path.join(work, "results_syn_h2.json")))
    rep["improved"] = {"notices": R["n_notices"], "procurements": R["n_procurements"], "freeze_snapshot": R["imported_from"],
                       "days_with_no_notices": R["coverage"]["days_with_no_notices"],
                       "sheet_mentions_labels": any(w in sheet for w in ("tier_v2", "key_v2", "recommended", "strong_fit")),
                       "score_keys": sorted(S.keys()) if isinstance(S, dict) else str(type(S))}
    rep["improved"]["top5"] = S.get("top5"); rep["improved"]["recall"] = S.get("recall")
    rep["improved"]["profiles_with_no_recommendations"] = S.get("profiles_with_no_recommendations")
    # 3b. refusals the protocol relies on
    r = subprocess.run([PY, os.path.join(BENCH, "run_v2.py"), syn_h1, os.path.join(work, "x.json"), "H2"], capture_output=True, text=True)
    rep["refuses_wrong_window"] = r.returncode != 0 and "outside" in (r.stdout + r.stderr)
    r = subprocess.run([PY, os.path.join(BENCH, "score_v2.py"), os.path.join(work, "key_syn_h2.json"), os.path.join(work, "judgments_syn_h2.txt"), os.path.join(work, "results_syn_h2.json")], capture_output=True, text=True)
    rep["refuses_overwrite"] = r.returncode != 0
    # 5. nothing in benchmark/ changed
    after = tree_hash(BENCH)
    rep["benchmark_folder_unchanged"] = before == after
    rep["changed_files"] = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
    json.dump(rep, open(os.path.join(work, "rehearsal_report.json"), "w"), indent=1, default=str)
    print(json.dumps(rep, indent=1, default=str))


if __name__ == "__main__":
    if len(sys.argv) != 2: sys.exit(__doc__)
    main(sys.argv[1])
