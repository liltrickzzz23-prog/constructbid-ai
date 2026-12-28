"""D4: independent blind second judgment of a fixed 20% subset. Procedure fixed on Dec 28, 2026, before any holdout
result exists (committed to git; the commit date is the proof).

Selection (uses only item references and the item kind, never a judgment, label, rank or score):
  - Strata: top-five recommendations ("top5") and miss candidates ("other"), from the sample key.
  - In each stratum, items are ordered by SHA-256 of "ConstructBid-D4-v1|<window>|<pid>.<n>" and the first
    ceil(20% of the stratum) are taken. Same key file in, same subset out, every time.
Blinding: the second judge receives ONLY d4_sheet_<window>.txt (the subset's lines, copied verbatim from the primary
blind judging sheet, with their profile headers) and benchmark/RUBRIC.md. Never the key, run files, engine labels,
the primary judgments, expected results or development notes. Same evidence and rubric as the primary judge.

Usage:
  python bench_supplemental/d4.py select <sample key.json> <primary judging sheet.txt> <out dir> <window label>
  python bench_supplemental/d4.py agree  <out dir> <window label> <primary judgments.txt> <second judgments.txt>
Both commands write new files only and refuse to overwrite. Primary results are never changed: disagreements are
reported side by side (see DISAGREEMENTS in README.md)."""
import sys, os, json, math, hashlib, collections

SALT = "ConstructBid-D4-v1"
MARKS = "RUXD"


def _x(path, text):
    if os.path.exists(path): sys.exit(f"{path} exists; D4 files are never overwritten.")
    open(path, "x").write(text)


def select(key, sheet, out, win):
    K = json.load(open(key)); items = K["items"]
    strata = collections.defaultdict(list)
    for it in items: strata["top5" if it["kind"] == "top5" else "other"].append(f"{it['pid']}.{it['n']}")
    pick = []
    for s, refs in sorted(strata.items()):
        refs.sort(key=lambda r: hashlib.sha256(f"{SALT}|{win}|{r}".encode()).hexdigest())
        pick += refs[:math.ceil(0.2 * len(refs))]
    chosen = set(pick)
    lines, header = [], None
    for line in open(sheet):
        if line.startswith("## "): header = line.rstrip("\n"); continue
        ref = line.split(" | ", 1)[0].strip()
        if ref in chosen:
            if header: lines.append("\n" + header); header = None
            lines.append(line.rstrip("\n"))
    os.makedirs(out, exist_ok=True)
    _x(os.path.join(out, f"d4_sheet_{win}.txt"), "# Second blind judging sheet (RUBRIC.md). Mark each line R, U, X, or D, with a short reason.\n"
       "# Format of your answer file: one line per item, '<ref> <mark> <reason>'.\n" + "\n".join(lines) + "\n")
    _x(os.path.join(out, f"d4_subset_{win}.json"), json.dumps({"procedure": "see d4.py docstring", "salt": SALT, "window": win,
       "strata": {s: len(v) for s, v in strata.items()}, "selected": sorted(chosen)}, indent=1))
    print(f"{len(chosen)} of {len(items)} items selected", {s: math.ceil(0.2 * len(v)) for s, v in strata.items()})


def read_j(p):
    J = {}
    for line in open(p):
        line = line.strip()
        if not line or line.startswith("#"): continue
        parts = line.split(maxsplit=2); J[parts[0]] = (parts[1].upper()[0], parts[2] if len(parts) > 2 else "")
    return J


def kappa(pairs):
    n = len(pairs)
    if not n: return None
    po = sum(a == b for a, b in pairs) / n
    ca, cb = collections.Counter(a for a, _ in pairs), collections.Counter(b for _, b in pairs)
    pe = sum(ca[m] * cb[m] for m in MARKS) / (n * n)
    return None if pe == 1 else round((po - pe) / (1 - pe), 3)


def agree(out, win, prim, sec):
    sub = json.load(open(os.path.join(out, f"d4_subset_{win}.json")))["selected"]
    P, S = read_j(prim), read_j(sec)
    pairs, dis, missing = [], [], []
    for ref in sub:
        if ref not in P or ref not in S: missing.append(ref); continue
        a, b = P[ref][0], S[ref][0]; pairs.append((a, b))
        if a != b: dis.append({"ref": ref, "primary": a, "primary_reason": P[ref][1], "second": b, "second_reason": S[ref][1]})
    conf = collections.Counter(f"{a}->{b}" for a, b in pairs)
    per = {m: {"primary": sum(a == m for a, _ in pairs), "second": sum(b == m for _, b in pairs), "both": sum(a == b == m for a, b in pairs)} for m in MARKS}
    rb = [(("R" if a == "R" else "not R"), ("R" if b == "R" else "not R")) for a, b in pairs]
    rep = {"window": win, "selected": len(sub), "judged_by_both": len(pairs), "missing": missing,
           "raw_agreement_pct": round(100 * sum(a == b for a, b in pairs) / len(pairs), 1) if pairs else None,
           "cohen_kappa_4class": kappa(pairs),
           "relevant_vs_not_agreement_pct": round(100 * sum(a == b for a, b in rb) / len(rb), 1) if rb else None,
           "cohen_kappa_relevant_vs_not": kappa([(a[0], b[0]) for a, b in rb]) if rb else None,
           "by_class": per, "confusion_primary_to_second": dict(conf),
           "uncertain_cases": [r for r in sub if (P.get(r, ("",))[0] == "U" or S.get(r, ("",))[0] == "U")],
           "disagreements": dis,
           "limitations": ["Small sample: kappa on fewer than about 50 items has a wide margin of error.",
                           "Both judges are AI models, likely of the same family, so they can share blind spots; agreement overstates reliability.",
                           "The primary judgments and primary scores are unchanged by this comparison."]}
    _x(os.path.join(out, f"d4_agreement_{win}.json"), json.dumps(rep, indent=1))
    print(json.dumps({k: rep[k] for k in ("judged_by_both", "raw_agreement_pct", "cohen_kappa_4class", "relevant_vs_not_agreement_pct")}))


if __name__ == "__main__":
    a = sys.argv
    if len(a) == 6 and a[1] == "select": select(a[2], a[3], a[4], a[5])
    elif len(a) == 6 and a[1] == "agree": agree(a[2], a[3], a[4], a[5])
    else: sys.exit(__doc__)
