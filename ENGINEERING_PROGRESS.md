# ConstructBid AI: engineering progress

Persistent log for the Dec 22 improvement assignment (Mac's walkthrough). Update at each milestone so work can resume
without repeating investigations.

## Baselines (do not change)
- Production: `main` at 7da475e (checkout fix on top of 9faaae5).
- Release candidate 1: branch `release-candidate-1` at be12212 (frozen, recoverable).
- Staging deploys branch `redesign-phase1`. Improvement work happens on `improve-v2` and is pushed to `redesign-phase1`
  to deploy staging. RC1 stays untouched.
- Staging database reset is OFF (`RESET_PREVIEW_DB=0`) so Mac's preview account survives deploys. Staging data is the
  production copy of Dec 21 19:52 UTC; background jobs are disabled there, so no Dec 22+ notices enter staging.

## Frozen accuracy benchmark (holdout Dec 22 to Jan 11, results Jan 12)
- Frozen logic commit: 8ef5db6 (see `benchmark/FREEZE.md`).
- File hashes checked by `benchmark/run.py` (refuses to score if changed):
  recommend.py c1c14f5662f37174, trades.py 356cc69d651a7a15, geo.py eb2dc44b5fb671f8, ingest.py 4789373c9fddd742.
- Rule for this work: those four files are not edited. Matching improvements live in a separate layer
  (`app/assess.py`) applied after the frozen recommendation, so the benchmark keeps scoring the frozen engine.
- Development data: only notices first posted before Dec 22 (staging copy, fixtures, earlier judged samples).
  Nothing from the holdout window is looked at while developing.
- Improved engine evaluation: a second untouched holdout (notices first posted Jan 12 to Feb 1, 2027), same rubric
  and blind judging, with the improved layer's code hash recorded before Jan 12. See `benchmark/HOLDOUT2.md`.

## Status
See sections below; newest first.
