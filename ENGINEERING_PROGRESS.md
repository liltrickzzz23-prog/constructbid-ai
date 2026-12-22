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

## Dec 22, Phase 1 milestone: assessment layer, one count definition, scroll fix

Frozen engine untouched (hashes recommend c1c14f56, trades 356cc69d, geo eb2dc44b, ingest 4789373c). All new logic sits after it:

- `app/assess.py` reads the notice text after the frozen recommendation. It checks work type (rental, supply, design and services are separated from construction), bonding minimums, distance limits, site visits, question deadlines, NAICS mismatches in the text, sole source and holders-only wording, and whether each AI note's quote actually appears in the notice. It can only lower a recommendation, never raise one. `rec.assess.frozen_key` keeps what the frozen engine said, so before and after can always be compared.
- `rec_for()` in main.py is the single call used by the list, the detail panel, alerts and AI pre-selection.
- `app/buckets.py` is the single list definition, with deadlines compared in Eastern time; `/api/summary` serves it, and the browser reads `base_bucket` from the server.
- Insights counts only relevant open leads and groups them by state.
- Trial days are rounded up and shown with the end date.
- The panel and page keep their scroll position and open sections on re-render; `tests/test_zz_browser_scroll.py` runs headless Chrome and fails on the old code.

Atlantic Mechanical & Construction (staging, Dec 21 data), before → after:
- To review 36 → 35, Not a fit 332 → 333; everything else unchanged. Exactly two records changed, both checked by hand.
- Server and browser lists agree on all 487 records.
- Insights open count 382 → 49.
- Rental of 70 Ton AC Unit: Strong → Not a fit (equipment rental, NAICS 532490).
- NIH MACC: Strong → Blocker (bonding minimum $3M single on the small business reserve vs $2M profile; $100M full and open).
- DSCR Building 70 Roof: stays Strong, with the 120-mile place of business requirement as the first thing to confirm, the passed site visit and questions dates, and the likely 238150/238160 typo.
- Trial: 13 → 14 days (ends Jan 5).

False alarms caught by the probe and fixed with tests: FAR clause text read as sole source; task order wording read as holders-only; a competitive single award ("award to one responsive, responsible offeror") read as sole source; sources-sought wording ("not a request for proposals") read as sole source.

None of this is an accuracy claim. These are rule fixes on development data; the ≥85% / <5% targets will only be measured on the second holdout (notices posted Jan 12 to Feb 1).
