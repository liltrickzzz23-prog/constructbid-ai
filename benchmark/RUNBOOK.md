# Benchmark runbook (freeze, checks, Jan 12 original run, Feb 2 improved run)

Written Dec 24, 2026. Follow it exactly; it is part of the frozen selection rules. Nothing here touches production
data, customer accounts, email or billing. Production is only read (notice copy), through a read-only connection.

## 0. Ground rules

- The original benchmark (FREEZE.md, run.py, profiles.json, RUBRIC.md, notices_*.json, judgments*.txt, sample*_key.json,
  judging_sheet*.txt, run_*.json) is never edited or overwritten. `sample.py` writes fixed file names, so it is only
  ever run in a temporary copy of this folder (section 3).
- Nobody opens holdout notices (posted Dec 22 or later) or ConstructBid's output on them for development.
- No AI analysis is spent: both engines run with `pub=None`. Judging is done by an independent reviewer (a separate
  agent that sees only the judging sheet and RUBRIC.md, never ConstructBid's labels).
- Every result is written to new files. Gaps (missing import days, failed runs, unjudged items) are reported, not hidden.

## 1. Freeze the improved engine (before 2027-01-11 23:59 Eastern)

From a clean checkout of branch `improve-v2` at the commit to freeze:

```
python benchmark/verify_freeze_v2.py         # must print NOT-FROZEN (or FROZEN-OK if already done: stop here)
cd backend && python -m pytest -q && cd ..   # tests must pass; if they don't, freeze the last commit where they did
python benchmark/freeze_v2.py                # writes benchmark/freeze_v2/FREEZE_V2.json and engine_v2.tar.gz
git add benchmark/freeze_v2 && git commit -m "Freeze improved engine for H2 (Jan 12 to Feb 1)"
git push origin improve-v2
git tag -a engine-v2-freeze -m "Improved engine frozen for H2" && git push origin engine-v2-freeze   # optional: some sessions refuse tag pushes
python benchmark/verify_freeze_v2.py         # must print FROZEN-OK
```

Then record the manifest's snapshot SHA-256 and commit in the review document, which gives an independent dated
record of when the freeze existed. After the freeze, development may continue: `run_v2.py` evaluates the frozen
snapshot, not the live code. Results then describe the frozen version, and the progress file says so.

## 2. Scheduled checks (Jan 8, Jan 10, Jan 11 midday)

Run `python benchmark/verify_freeze_v2.py` on a fresh clone of `improve-v2` (fetch tags).
- FROZEN-OK: report it, nothing else to do.
- NOT-FROZEN (deadline not passed): do section 1 now with the current `improve-v2` head, then report.
- PROBLEM: do not "fix" by re-freezing. Report exactly what failed. A failed check on the original files means the
  original benchmark is at risk: say so plainly.

## 3. Jan 12: original benchmark (window H1, Dec 22 to Jan 11)

1. Export the window, read-only, on staging (the deployed image contains only `backend/`):
   set staging variables `BENCH_EXPORT=1`, `BENCH_FROM=2026-12-22`, `BENCH_TO=2027-01-11`, redeploy staging, and
   collect the `[BENCHFIX i/n]` log lines and `[BENCHFIX-SHA]`. Reassemble (join chunks, base64-decode, gunzip) and
   check the SHA. The payload is `{"coverage":..., "notices":[...]}`. Save `notices` as
   `benchmark/notices_h1.json` and `coverage` as `benchmark/coverage_h1.json`. Then set `BENCH_EXPORT=0`.
   The source is production's central notice copy (daily extract plus weekly archived files). Archived files are
   weekly, so the export can be re-run a week later to fill notices archived late in the window. Use the later file
   if it is a superset and say so.
2. Original engine: `python benchmark/run.py benchmark/notices_h1.json benchmark/run_h1_original.json`
   (it refuses if any frozen file changed).
3. Blind sample in a temporary copy: `cp -r benchmark /tmp/b && python /tmp/b/sample.py benchmark/run_h1_original.json`,
   then copy `/tmp/b/judging_sheet.txt` to `benchmark/judging_sheet3.txt` and `/tmp/b/sample_key.json` to
   `benchmark/sample3_key.json`. Never let it write into `benchmark/` directly.
4. Independent judging: a separate agent gets only `judging_sheet3.txt` and `RUBRIC.md` and writes
   `benchmark/judgments3.txt` (one line per item: `p01.3 R reason`). It also scans every construction notice in each
   profile's states in `notices_h1.json` for misses (FREEZE.md, Method 3).
5. Score as FREEZE.md describes (precision, clearly-incorrect rate, per trade with "too few to judge" below 10, misses,
   supply vs matching). Write `benchmark/results_h1_original.md`.
6. Improved engine on H1, supporting evidence only: if frozen, `python benchmark/run_v2.py benchmark/notices_h1.json
   benchmark/run_h1_v2.json H1`. Label every H1 improved-engine number "contemporaneous, not independent".

## 4. Feb 2: improved engine (window H2, Jan 12 to Feb 1)

1. `python benchmark/verify_freeze_v2.py` must print FROZEN-OK. If not, H2 cannot be reported as an independent
   test. Report that and stop.
2. Export H2 exactly as in 3.1 with `BENCH_FROM=2027-01-12`, `BENCH_TO=2027-02-01`. Save `benchmark/notices_h2.json`
   and `benchmark/coverage_h2.json`.
3. Completeness: if any weekday in the window has no notices, or the coverage shows failed extract runs, or the last
   archive import is older than Feb 1, re-export a week later (schedule it) before scoring. Report the gaps either way.
4. `python benchmark/run_v2.py benchmark/notices_h2.json benchmark/run_h2_v2.json H2`
5. `python benchmark/sample_v2.py benchmark/run_h2_v2.json benchmark/judging_sheet_h2.txt benchmark/key_h2.json`
6. Independent judging of `judging_sheet_h2.txt` with RUBRIC.md only, into `benchmark/judgments_h2.txt`.
7. `python benchmark/score_v2.py benchmark/key_h2.json benchmark/judgments_h2.txt benchmark/results_h2_v2.json`
8. Report: top-five precision (target at least 85%) and clearly-incorrect rate (target under 5%) on the
   recommendations actually received, including profiles with fewer than five; recall and missed relevant notices
   separately; sample sizes; coverage gaps; any leakage. No tuning against H2. Fixes go to the next window.
