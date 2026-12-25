"""Freeze the improved recommendation engine once, before any holdout-2 notice can be seen. See HOLDOUT2.md and RUNBOOK.md.

Usage (from the repository root, on a clean checkout of the commit being frozen):
    python benchmark/freeze_v2.py            # writes benchmark/freeze_v2/ (manifest + snapshot); refuses if already frozen
    python benchmark/freeze_v2.py --dry-run  # builds the snapshot in a temp folder and prints what would be frozen

What is frozen (everything that can change a result):
- the whole backend/app package and its data files (place and ZIP reference tables): the four original engine files, assess.py, buckets.py, and every module the
  evaluation imports (sync.py's notice filters, main.py's stage rules, ingest.py's grouping and deduplication, ...);
- the evaluation scripts (run.py helpers, run_v2.py, sample.py) and the notice-selection rules (RUNBOOK.md,
  backend/scripts/coverage_audit.py, which builds the holdout file from SAM.gov's public extract);
- the contractor profiles (profiles.json), the judging rubric (RUBRIC.md) and the window definitions (HOLDOUT2.md);
- the dependency list (backend/requirements.txt) and the Python version and installed package versions at freeze time.

The snapshot is a deterministic tar (sorted names, fixed times and owners), so anyone can rebuild it from the frozen
commit and get the same SHA-256 (verify_freeze_v2.py does this). run_v2.py evaluates the snapshot, not the live code,
so later development cannot change what is evaluated.

Refuses: after 2027-01-11 23:59 Eastern; a second freeze; any original engine file differing from FREEZE.md; snapshot
files with uncommitted changes; a checkout that isn't a git repository."""
import io, os, sys, json, gzip, tarfile, hashlib, datetime, platform, subprocess, tempfile
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
OUT = os.path.join(HERE, "freeze_v2")
DEADLINE = datetime.datetime(2027, 1, 11, 23, 59, 59, tzinfo=ZoneInfo("America/New_York"))
ORIGINAL = {"recommend.py": "c1c14f5662f37174", "trades.py": "356cc69d651a7a15", "geo.py": "eb2dc44b5fb671f8", "ingest.py": "4789373c9fddd742"}
ENGINE = ["recommend.py", "trades.py", "geo.py", "ingest.py", "assess.py", "buckets.py"]
EXTRA = ["benchmark/run.py", "benchmark/run_v2.py", "benchmark/sample.py", "benchmark/sample_v2.py", "benchmark/score_v2.py", "benchmark/verify_freeze_v2.py", "benchmark/profiles.json", "benchmark/RUBRIC.md",
         "benchmark/HOLDOUT2.md", "benchmark/FREEZE.md", "benchmark/RUNBOOK.md", "backend/scripts/coverage_audit.py", "backend/scripts/bench_export.py",
         "backend/requirements.txt"]
DEPS = ["fastapi", "pydantic", "sqlalchemy", "httpx", "starlette"]


def snapshot_files(root=ROOT):
    app = os.path.join(root, "backend", "app")
    files = sorted("backend/app/" + f for f in os.listdir(app) if f.endswith(".py"))
    data = os.path.join(app, "data")
    if os.path.isdir(data): files += sorted("backend/app/data/" + f for f in os.listdir(data) if os.path.isfile(os.path.join(data, f)))
    return files + [f for f in EXTRA if os.path.exists(os.path.join(root, f))]


def sha(path, n=None):
    h = hashlib.sha256(open(path, "rb").read()).hexdigest()
    return h[:n] if n else h


def build_tar(files, root=ROOT):
    """Deterministic gzip tar: same input bytes give the same output bytes on any machine."""
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.USTAR_FORMAT) as tf:
        for rel in sorted(files):
            data = open(os.path.join(root, rel), "rb").read()
            ti = tarfile.TarInfo(rel); ti.size = len(data); ti.mtime = 0; ti.mode = 0o644
            ti.uid = ti.gid = 0; ti.uname = ti.gname = ""
            tf.addfile(ti, io.BytesIO(data))
    out = io.BytesIO()
    with gzip.GzipFile(fileobj=out, mode="wb", mtime=0, compresslevel=9, filename="") as gz:
        gz.write(raw.getvalue())
    return out.getvalue()


def git(*a):
    return subprocess.run(["git", *a], capture_output=True, text=True, cwd=ROOT)


def versions():
    out = {}
    for d in DEPS:
        try:
            from importlib.metadata import version
            out[d] = version(d)
        except Exception:
            out[d] = "not installed"
    return out


def main(argv):
    dry = "--dry-run" in argv
    now = datetime.datetime.now(ZoneInfo("America/New_York"))
    if not dry and now > DEADLINE:
        sys.exit("Too late: holdout-2 notices may already be visible. Freeze for the next window instead (HOLDOUT2.md).")
    if not dry and os.path.exists(os.path.join(OUT, "FREEZE_V2.json")):
        sys.exit("Already frozen. A new freeze needs a new window (HOLDOUT2.md).")
    for f, v in ORIGINAL.items():
        if sha(os.path.join(ROOT, "backend", "app", f), 16) != v:
            sys.exit(f"{f} differs from the original Dec 21 freeze; the original benchmark would be invalid. Stop.")
    if git("rev-parse", "HEAD").returncode != 0:
        sys.exit("Not a git checkout: the frozen commit can't be recorded.")
    files = snapshot_files()
    dirty = git("status", "--porcelain", "--", *files).stdout.strip()
    if dirty and not dry:
        sys.exit("These snapshot files have uncommitted changes; commit first so the snapshot equals the commit:\n" + dirty)
    blob = build_tar(files)
    manifest = {
        "frozen_at": now.isoformat(timespec="seconds"),
        "deadline": DEADLINE.isoformat(),
        "commit": git("rev-parse", "HEAD").stdout.strip(),
        "branch": git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip(),
        "python": platform.python_version(),
        "packages": versions(),
        "engine_files_sha16": {f: sha(os.path.join(ROOT, "backend", "app", f), 16) for f in ENGINE},
        "original_files_match_FREEZE_md": True,
        "snapshot": {"file": "engine_v2.tar.gz", "sha256": hashlib.sha256(blob).hexdigest(), "n_files": len(files),
                     "files": {f: sha(os.path.join(ROOT, f)) for f in files}},
        "windows": {"H1_contemporaneous": ["2026-12-22", "2027-01-11"], "H2_prospective": ["2027-01-12", "2027-02-01"]},
        "settings": {"ai": "off (pub=None)", "evaluated_as_of": "each notice's posting day", "tiers": "run.py tier()",
                     "dedupe": "run.py group(): ingest.group_key + ingest.same_procurement, latest notice stands for the group"},
    }
    if dry:
        d = tempfile.mkdtemp()
        open(os.path.join(d, "engine_v2.tar.gz"), "wb").write(blob)
        json.dump(manifest, open(os.path.join(d, "FREEZE_V2.json"), "w"), indent=2)
        print("DRY RUN, nothing frozen. Would freeze", len(files), "files; snapshot sha256", manifest["snapshot"]["sha256"][:16], "->", d)
        if dirty: print("Note: uncommitted changes present; a real freeze would refuse.")
        return
    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "engine_v2.tar.gz"), "xb").write(blob)
    json.dump(manifest, open(os.path.join(OUT, "FREEZE_V2.json"), "x"), indent=2)
    print("FROZEN", manifest["commit"][:12], "snapshot", manifest["snapshot"]["sha256"][:16], len(files), "files")
    print("Next: git add benchmark/freeze_v2 && git commit && git tag -a engine-v2-freeze && git push --follow-tags (RUNBOOK.md).")


if __name__ == "__main__":
    main(sys.argv[1:])
