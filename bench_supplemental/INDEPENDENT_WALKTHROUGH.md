# Independent product walkthrough and staging reset (Dec 29, 2026)

## The walkthrough
- ChatGPT, authorized by Mac, reviewed private staging on Mac's behalf on Dec 29, 12:40 to 12:49 AM Eastern (05:40 to 05:49 UTC), build 94fcd00, through Mac's preview link.
- It viewed existing public opportunities, including NIH and DSCR records, in the older demo company (co-verify-a), and the fictional walkthrough company.
- Mac confirmed its two edits (demo-80a6e9ca19) were intentional and reversed. The record's status is back to "new".
- Server logs show two detail panels opened outside the walkthrough company's active list: NIH MULTIPLE-AWARD CONSTRUCTION CONTRACT (MACC),
  posted Dec 17, 2026, and Replace School Gym Roof, a fictional spreadsheet import. DSCR records appeared in lists.
- None of these is from a benchmark period. The demo company's 260 records end Dec 20; the four NIH and DSCR ones were posted Dec 4 to 17.
- One possible exception: it ran the free market checker once (05:43 UTC) while staging still held 343 notices dated Dec 22
  or later. That page can show example notices, so it may have shown some. The log doesn't record which.

## Rule for the findings
Findings from this review may guide product work: wording, layout, workflow, exports. They must not be used to change
recommend.py, trades.py, geo.py, ingest.py, matching, scoring, grouping, profiles, rubric or sampling for either frozen engine.
Any finding that rests on a specific notice posted Dec 22, 2026 or later is set aside until after the Feb 2 evaluation.
No development cycle starts until Mac sends the next assignment.

## The reset (06:36 UTC, staging only)
- Moved, not deleted: 343 public notices and 40 test-company opportunities dated Dec 22 or later, now in schema holdout_quarantine of the staging database.
- All 72,607 other rows in 39 tables fingerprinted before and after: unchanged, including the walkthrough company and its 20 recent fictional records.
- 86 event rows and 40 watch rows belonging to test company D's moved opportunities were left; they are only reachable by that test company.
- A barrier in the staging database drops new benchmark-period notices, so "Check SAM.gov" or a new sign-up can't bring them back. Benchmark exports read production and are not affected.
- The full reset (RESET_PREVIEW_DB) now refuses to run until after the Feb 2 evaluation: it copies production, which holds benchmark-period notices.
- Effect on staging: its newest real notices are from Dec 21, so the number still open will shrink.
- Correction to D2_ACTIVATION.md: the Dec 28 targeted import had finished about when test company D's second reading was taken, not after it.
  The reading still excluded it: 270 records before and after.
