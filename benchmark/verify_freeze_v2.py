"""Check the improved-engine freeze. Used by the scheduled checks on Jan 8, 10 and 11 and before any evaluation.
Usage: python benchmark/verify_freeze_v2.py
Prints one status line (FROZEN-OK, NOT-FROZEN, or PROBLEM) followed by the details, and exits non-zero on PROBLEM.

FROZEN-OK means all of these hold:
- benchmark/freeze_v2/FREEZE_V2.json and engine_v2.tar.gz exist, and the tar matches the manifest's SHA-256;
- the freeze time is on or before the deadline (2027-01-11 23:59 Eastern);
- rebuilding the snapshot from the frozen commit (git show <commit>:<file>) gives byte-identical files and the same tar;
- the four original engine files, at HEAD and in the snapshot, match FREEZE.md (the original benchmark is intact);
- the commit that added the manifest is on origin/improve-v2 and descends from the frozen commit (a tag is optional)."""
import os, sys, json, hashlib, subprocess, tempfile, datetime
from zoneinfo import ZoneInfo
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
import freeze_v2 as F

def git(*a): return subprocess.run(["git", *a], capture_output=True, text=True, cwd=ROOT)

def main():
    now = datetime.datetime.now(ZoneInfo("America/New_York"))
    probs = []
    for f, v in F.ORIGINAL.items():
        if F.sha(os.path.join(ROOT, "backend", "app", f), 16) != v: probs.append(f"original engine file {f} changed at HEAD (original benchmark at risk)")
    mp = os.path.join(F.OUT, "FREEZE_V2.json"); tp = os.path.join(F.OUT, "engine_v2.tar.gz")
    if not os.path.exists(mp):
        left = F.DEADLINE - now
        status = "NOT-FROZEN" if not probs else "PROBLEM"
        print(status, f"| improved engine not frozen yet | time left before the deadline: {left}" if left.total_seconds() > 0 else f"{status} | DEADLINE PASSED without a freeze: H2 can't be an independent test")
        for p in probs: print(" -", p)
        sys.exit(1 if probs or left.total_seconds() <= 0 else 0)
    fz = json.load(open(mp))
    if F.sha(tp) != fz["snapshot"]["sha256"]: probs.append("engine_v2.tar.gz does not match the manifest")
    if datetime.datetime.fromisoformat(fz["frozen_at"]) > F.DEADLINE: probs.append("freeze recorded after the deadline")
    commit = fz["commit"]
    d = tempfile.mkdtemp()
    for rel, h in fz["snapshot"]["files"].items():
        r = subprocess.run(["git", "show", f"{commit}:{rel}"], capture_output=True, cwd=ROOT)
        if r.returncode != 0: probs.append(f"{rel} not found in commit {commit[:12]}"); continue
        os.makedirs(os.path.dirname(os.path.join(d, rel)), exist_ok=True); open(os.path.join(d, rel), "wb").write(r.stdout)
        if hashlib.sha256(r.stdout).hexdigest() != h: probs.append(f"{rel} at {commit[:12]} differs from the manifest")
    if not probs:
        rebuilt = F.build_tar(list(fz["snapshot"]["files"]), root=d)
        if hashlib.sha256(rebuilt).hexdigest() != fz["snapshot"]["sha256"]: probs.append("rebuilding the snapshot from the commit gives a different tar")
    for f, v in F.ORIGINAL.items():
        if fz["engine_files_sha16"].get(f) != v: probs.append(f"snapshot's {f} is not the original file")
    notes = []
    # The freeze is recorded by the commit that added benchmark/freeze_v2/ on the pushed improve-v2 branch. A tag is a
    # convenience: this session's git proxy refuses tag pushes, so a missing tag is noted, not a failure.
    git("fetch", "-q", "origin", "+refs/heads/improve-v2:refs/remotes/origin/improve-v2")
    added = git("log", "--format=%H %cI", "--diff-filter=A", "origin/improve-v2", "--", "benchmark/freeze_v2/FREEZE_V2.json").stdout.split()
    if not added: probs.append("the freeze commit is not on origin/improve-v2")
    else:
        notes.append(f"freeze recorded on origin/improve-v2 by commit {added[0][:12]} at {added[1]}")
        if git("merge-base", "--is-ancestor", commit, added[0]).returncode != 0: probs.append("the frozen commit is not an ancestor of the commit that recorded the freeze")
    if git("rev-list", "-n", "1", "engine-v2-freeze").returncode != 0: notes.append("no engine-v2-freeze tag (optional)")
    # Selection rules used by the holdout export run from the deployed (live) files: they must still match the snapshot.
    import inspect, importlib.util as U
    live_be = os.path.join(ROOT, "backend", "scripts", "bench_export.py")
    if fz["snapshot"]["files"].get("backend/scripts/bench_export.py") and hashlib.sha256(open(live_be, "rb").read()).hexdigest() != fz["snapshot"]["files"]["backend/scripts/bench_export.py"]:
        probs.append("live backend/scripts/bench_export.py differs from the frozen selection rules")
    def _isc(path):
        src = open(path).read(); i = src.index("def is_construction"); j = src.index("\ndef ", i + 5); return src[i:j]
    try:
        if _isc(os.path.join(ROOT, "backend", "scripts", "coverage_audit.py")) != _isc(os.path.join(d, "backend", "scripts", "coverage_audit.py")):
            probs.append("live is_construction() in coverage_audit.py differs from the frozen selection rule")
        notes.append("live selection rules (bench_export.py, is_construction) match the snapshot")
    except Exception as e: probs.append(f"could not compare selection rules: {type(e).__name__}")
    print("PROBLEM" if probs else "FROZEN-OK", f"| frozen {fz['frozen_at']} | commit {commit[:12]} | snapshot {fz['snapshot']['sha256'][:16]} | {fz['snapshot']['n_files']} files")
    for p in probs: print(" -", p)
    for n in notes: print(" note:", n)
    sys.exit(1 if probs else 0)

if __name__ == "__main__":
    main()
