# D2 activation: every SAM.gov notice stored (Dec 29, 2026)

Approved by Mac on Dec 29, 2026: STORE_ALL_NOTICES=1 on the production web service, its restart and verification. Nothing else.

## Change
- Project 885a9fe4-087c-44ac-8530-57e4b5711418, environment 8c302b9f-4ef4-4f3f-9f28-2b24a086725f, service web bcd683c3-8ca5-4eda-a45b-0932ebfd1168.
- Before: STORE_ALL_NOTICES not set, 22 variables, deployment 26dbfa9a (commit 7da475e).
- After: STORE_ALL_NOTICES=1, 23 variables, deployment 5115efc8 (same commit 7da475e), live 05:55:57 UTC Dec 29.
- Rollback: remove STORE_ALL_NOTICES, or set it to 0, on that service. It redeploys the same commit. New notices outside
  customers' trades stop; those already stored stay and do no harm.

## Preflight (all nine passed)
1. Commit 7da475e, equal to main's head, so a restart could not bring in new code.
2. D1: PRUNE_INACTIVE_DAYS present (set to 180 on Dec 28 and not changed since; the connector shows names, not values). Pruned 0 in every import listed.
3. No import running; last one Dec 28 18:26:09 to 18:26:29 UTC.
4. Volume 310.5 MB of 2 GB (15%), database 72,619,711 bytes, WAL 67.1 MB, memory 131 MB of 8 GB, CPU near zero, 4 of 500 connections.
5. Measured assumptions still hold (same database size, same row count 15,942).
6. Matching reads stored notices by the company's NAICS codes in the query and again in code (sync.candidate_notices).
7. Customer email mode off. The three AI calls in production are request handlers (ask, proposal, voice); the import and scheduler make none.
8. Isolated test of the same import: 21 s, 155 MB peak, 170 MB of temporary WAL; far inside the limits.
9. Existing setting and rollback recorded above.

## After the restart
Clean start, tables verified, email mode off, no staged changes, one matching round (0 added), 0 customer emails, 0 alerts,
0 opportunities added. Configuration identical apart from the one variable.

## First full import (verified Dec 29, 18:43 UTC, read only)

| Measure | Before | After |
|---|---|---|
| Import | trade filter, 30 codes | every notice, success, 17:56:09 to 17:56:51 UTC |
| File rows / kept | 71,619 / 14,625 (Dec 28) | 72,397 / 72,397; 0 skipped, 0 parse errors |
| New / updated / unchanged / marked inactive | 5 / 0 / 14,620 / 20 (Dec 28) | 57,795 / 0 / 14,602 / 23; pruned 0 |
| Processing time inside the import | 5.3 s | 27.4 s (43 s with the download) |
| Rows in public_notices | 15,942 | 73,737 (72,396 active, 1,341 inactive) |
| Database | 72,619,711 bytes | 241,841,855 bytes |
| Notices table with indexes | 46,268,416 bytes | 215,400,448 bytes |
| WAL | 67.1 MB | 218.1 MB |
| Volume used of 2 GB | 310.5 MB (15%) | 632.3 MB (31%) |
| Web memory peak | 102 MiB at rest | 329 MiB for one minute, then 116 MiB |
| Database memory / CPU peak | 131 MB / near zero | 651 MB of 8 GB / 0.13 vCPU |

- Alerts 0, errors 0. Opportunities added 47, outside the company's trade codes 0. Emails: 3 suppressed (mode off), none sent.
- The import still runs on production's main loop (fixed on improve-v2 only), so its 27 s of work, up from about 5 s, can hold up visitors
  once a day. Nobody was on the site at that minute; the block is inferred from the code and was not observed.

### The 145
By count, never by opening a notice. Posted Dec 22 to 27: 177 stored before, 144 arrived, 321 stored now. Today's public file holds 321 for
those days, day by day the same as production. Archived for those days and not in production: 3, all already known. So 144 of 145 are recovered
and 1 is unaccounted for: it is in neither public file. Counts can't show whether it was withdrawn or replaced.

### Gaps that remain
- Every posting day from Dec 8 to 28 now matches the public file exactly, for construction and for all notices.
- 122 construction notices posted Dec 8 to 23 were archived before full collection and are not in production (including the 3 above). They are
  in SAM.gov's archive file. Loading them would be a production backfill, which is not approved.
- A notice posted and archived between two daily files can still be missed.

### Storage projection from this import
2,926 bytes a notice and about 994 notices a day (postings Dec 8 to 21 still in the file, so slightly low) is 2.9 MB a day. Without any cleanup:
about 0.9 GB at 90 days, 1.2 GB at 180 and 1.7 GB at one year; 60% in about 200 days, 75% in about 300. The 180-day text cleanup should
hold the one-year figure nearer the earlier 1.3 to 1.5 GB, which has not been tested yet. A week of real growth will firm this up.

## Holdout note
On Dec 28 the staging walk edited a test company's profile, which triggered the app's normal targeted import on staging. It
stored 343 public notices dated Dec 22 or later and matched 40 to test company D. Found on Dec 29 by counting only. The
frozen engine files have had no commits since the Dec 24 freeze and both freezes verify. The walk's printed cases were four
historical notices, and test company D's numbers covered the same 270 records before and after the edit, so none of the new
notices were in them. The rows were moved out of the app's reach at 06:36 UTC Dec 29 (INDEPENDENT_WALKTHROUGH.md).
