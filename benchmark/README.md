# Recommendation benchmark (Dec 21, 2026)

Reproducible accuracy test. Nothing here runs in production.

- `profiles.json`: 22 contractor profiles (trades, regions, certifications, bonding).
- `notices_90d.json`: 2,235 SAM.gov construction notices posted Sep 22 to Dec 21, 2026 that were never in any
  earlier test or tuning set (they were no longer open on Dec 16 or Dec 21, so the earlier tests never saw them).
  `notices_slice2.json`: 438 more, posted Aug 23 to Sep 21. Both come from the SAM.gov daily file of Dec 21, which
  lists only notices not yet archived, so older weeks are under-represented.
- `run.py` (from the repository root: `python benchmark/run.py <notices> <out>`) evaluates every profile against a notice file, grouping notices into procurements as production does and
  judging each as of the day it was posted. `sample.py` draws the blind sample.
- `RUBRIC.md`, `judging_sheet*.txt`, `judgments*.txt`, `sample*_key.json`: the blind judgments. The judge saw only
  the sheet (profile and notice), never ConstructBid's label. The key maps each judged item back to its notice and
  to what ConstructBid showed.
- `run_*.json`: ConstructBid's output for each run (descriptions removed). `supply_90d.json`: opportunity volume.

Order of events, so the numbers can be read honestly:
1. Code frozen at commit 7cdf569; `run_independent.json` on the 90-day set; 219 items judged (`judgments.txt`).
2. Root causes fixed after seeing those results; then the untouched Aug 23 to Sep 21 slice was run and judged
   (`judgments2.txt`, `run_slice2_before_last_fix.json`).
3. Two more fixes (trade from NAICS only no longer makes a strong fit; fire alarm work is its own trade) were made
   after seeing that slice. `run_*_final.json` re-scores both sets with the final code using the same judgments.
   Those final numbers are optimistic: both sets had been seen.

To re-test later on new notices: export a new notice file, run `run.py` (from the repository root: `python benchmark/run.py <notices> <out>`), `sample.py`, judge the sheet blind, and
compare with these files.
