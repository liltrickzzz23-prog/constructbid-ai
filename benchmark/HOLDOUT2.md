# Separate frozen evaluation for the improved recommendation engine

The original benchmark stays exactly as frozen on 2026-12-21 (FREEZE.md). Its Jan 12 holdout results are scored with
`run.py` and the frozen four files, and are stored under their own names. Nothing below changes, re-scores or
overwrites them.

## What "improved engine" means

The improved engine is the frozen engine (recommend.py, trades.py, geo.py, ingest.py, unchanged) plus two new layers:

- `backend/app/assess.py` reads the notice text after the frozen recommendation. It can only lower a
  recommendation (to weak, review or blocker), never raise one.
- `backend/app/buckets.py` decides which list each record goes in.

Each improved result keeps the frozen engine's answer (`assess.frozen_key`), so both engines are scored on the same
notices with the same judgments.

## Freeze

| | |
|---|---|
| Freeze deadline | **2027-01-11, 23:59 Eastern**, before any holdout-2 notice exists |
| What is frozen | A deterministic snapshot (`benchmark/freeze_v2/engine_v2.tar.gz`) of the whole `backend/app` package (the four original files, assess.py, buckets.py and every module the evaluation imports), the evaluation and scoring scripts, the notice-selection rules (`backend/scripts/bench_export.py`, `coverage_audit.py`, RUNBOOK.md), profiles.json, RUBRIC.md, this file and requirements.txt. The manifest (`FREEZE_V2.json`) records the time, commit, Python and package versions, and the SHA-256 of every file and of the snapshot. |
| How | `python benchmark/freeze_v2.py` on a clean checkout, then commit, tag `engine-v2-freeze` and push (RUNBOOK.md section 1). It refuses after the deadline, refuses a second freeze, refuses uncommitted snapshot files, and refuses if any original file differs from FREEZE.md. |
| Reproducible | `verify_freeze_v2.py` rebuilds the snapshot from the frozen commit and must get the identical SHA-256. |
| Enforced by | `run_v2.py` refuses to run unless the snapshot matches the manifest and the freeze is dated on or before Jan 11. It then imports the snapshot, not the live code, so later development cannot change what is evaluated. |
| Scheduled checks | Jan 8, Jan 10 and Jan 11 (midday) run `verify_freeze_v2.py`, and freeze if it hasn't happened (RUNBOOK.md section 2). The plan is to freeze well before Jan 8, so the checks are a backstop, not the mechanism. |

## Evaluation windows

| Window | Notices first posted | Original engine | Improved engine |
|---|---|---|---|
| H1 | 2026-12-22 to 2027-01-11 | Prospective: frozen Dec 21, before any H1 notice existed (`run.py`, the Jan 12 results, kept as they are) | **Contemporaneous, not independent.** The improved engine was written Dec 22 to 23 and may change until its freeze on Jan 11, while H1 notices were being posted. Development data was isolated (staging copy from Dec 21, probe count of later notices: 0), but an engine changed during the window it is scored on is not a clean prospective test. Report as supporting evidence only (`run_v2.py ... H1`, new `_v2` files). |
| H2 | 2027-01-12 to 2027-02-01 | Not needed | **Prospective.** The first genuinely untouched test of the improved engine, valid only if `freeze_v2.py` was run on or before Jan 11. |

Only H2 counts as independent evidence for the improved engine's accuracy targets.

Any fix found by looking at H1 or H2 results goes into a new version, and that version is measured on the next window
(Feb 2 to Feb 22). It is never re-scored on the window that suggested the fix.

## Safeguards against holdout contamination

1. **Development data stops before Dec 22.** All development uses the staging copy taken Dec 21. Its background
   imports are off, and `scripts/walkthrough_probe.py` checks that it holds no notice posted on or after Dec 22,
   stopping if it finds one. The unit tests use notices posted before Dec 22.
2. **No looking at holdout output.** Nobody opens notices posted Dec 22 or later, or ConstructBid's labels on them,
   for development. Production keeps importing for customers, but the development tools read only staging.
3. **Hashes are checked before scoring.** Changing any engine file after the freeze makes `run_v2.py` refuse to run.
4. **Window check.** `run_v2.py` refuses any notice posted outside the named window.
5. **Nothing is overwritten.** `run_v2.py` writes only new files and refuses existing names. The original run files,
   judgments and notices are never written by it.
6. **Blind judging.** The independent reviewer judges each notice against the profile without seeing either
   engine's label (RUBRIC.md, unchanged). Both engines are scored against the same judgments.
7. **No AI in the test.** The assessment runs with `pub=None`, so the test measures the deterministic engine, and no
   paid AI analysis is spent on it.

## What gets reported for the improved engine

These are the same measures as FREEZE.md, side by side with the original engine on H1:
- strong-fit precision (target at least 85%)
- clearly-incorrect rate (target under 5%)
- the same measures per trade, with "too few to judge" below 10 strong fits
- misses
- how many records the assessment changed, and whether each change was right by the independent judgment

No accuracy claim is made for the improved engine until these numbers exist.
