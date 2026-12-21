# Recommendation logic freeze and the next independent test

Frozen on 2026-12-21 (branch redesign-phase1, this file's commit). Logic last changed in commit 8ef5db6.

| File | SHA-256 (first 16) |
|---|---|
| backend/app/recommend.py | c1c14f5662f37174 |
| backend/app/trades.py | 356cc69d651a7a15 |
| backend/app/geo.py | eb2dc44b5fb671f8 |
| backend/app/ingest.py | 4789373c9fddd742 |

These four files decide every strong fit. Any change to them before the test is scored invalidates the test; the
run script checks the hashes and refuses to score if they differ.

## Holdout (untouched)

- Notices first posted **2026-12-22 through 2027-01-11** (three weeks), construction scope, from the stored SAM.gov
  copy plus SAM.gov's weekly archived-opportunities file (so notices archived within the window are included).
- Nobody looks at these notices, or ConstructBid's output on them, before the logic is frozen (it is now) and the
  window closes. No tuning against them afterwards: fixes found by this test are measured on the *next* window.
- The earlier benchmark (notices_90d.json, notices_slice2.json, judgments*.txt, run_*.json) is preserved unchanged.

## Method

1. Same 22 profiles (profiles.json), same tiers and grouping as run.py, evaluated as of each notice's posting day.
2. Judging is independent of the scoring system: a separate reviewer sees each notice's public text and the profile,
   never ConstructBid's label, and marks relevant / not relevant / unclear with a one-line reason (RUBRIC.md).
3. The reviewer also scans every construction notice in each profile's states (not only the ones ConstructBid
   surfaced) to count misses.
4. Every judgment is saved (judgments3.txt) with the notice id.

## What gets reported

- Strong-fit precision (target: at least 85% genuinely relevant) and clearly-incorrect rate (target: under 5%),
  with sample sizes, overall and **for each trade separately**. A trade with fewer than 10 strong fits is reported
  as "too few to judge", not as a percentage.
- Misses, duplicate rate, unique actionable per profile per month, share of profiles with no useful matches.
- **Supply vs matching**, for every profile with few strong fits:
  - *No supply*: the reviewer found no relevant notices in the area either (ConstructBid can't fix this; more
    sources can).
  - *Matching failure*: the reviewer found relevant notices that ConstructBid hid or ranked low (misses), or
    ConstructBid's strong fits were wrong.
