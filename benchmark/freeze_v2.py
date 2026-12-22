"""Freeze the improved recommendation engine once, before holdout notices can be seen. See HOLDOUT2.md.
Usage: python benchmark/freeze_v2.py   (writes FREEZE_V2.json; refuses after Jan 11, 2027 Eastern, or if already frozen)."""
import json, os, sys, hashlib, subprocess, datetime
from zoneinfo import ZoneInfo
HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(HERE, "..", "backend", "app")
FILES = ["recommend.py", "trades.py", "geo.py", "ingest.py", "assess.py", "buckets.py"]
ORIGINAL = {"recommend.py": "c1c14f5662f37174", "trades.py": "356cc69d651a7a15", "geo.py": "eb2dc44b5fb671f8", "ingest.py": "4789373c9fddd742"}

def main():
    p = os.path.join(HERE, "FREEZE_V2.json")
    if os.path.exists(p): sys.exit("Already frozen. A new freeze needs a new window (see HOLDOUT2.md).")
    now = datetime.datetime.now(ZoneInfo("America/New_York"))
    if now.date().isoformat() > "2027-01-11": sys.exit("Too late: holdout notices may already be visible. Freeze for the next window instead.")
    h = {f: hashlib.sha256(open(os.path.join(APP, f), "rb").read()).hexdigest()[:16] for f in FILES}
    for f, v in ORIGINAL.items():
        if h[f] != v: sys.exit(f"{f} differs from the original Dec 21 freeze; the original benchmark would be invalid. Stop.")
    commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=HERE).stdout.strip()
    json.dump({"frozen_at": now.isoformat(timespec="seconds"), "commit": commit, "files": h}, open(p, "x"), indent=2)
    print("frozen", h)

if __name__ == "__main__":
    main()
