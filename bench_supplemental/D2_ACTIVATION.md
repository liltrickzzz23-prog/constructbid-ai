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

## First full import
Not yet run when this was written. The restart moved the six-hour loop, so it is expected about 17:56 UTC Dec 29 (it was
about 15:44 before the restart). Verification is scheduled for 18:41 UTC. Baseline: 177 of 322 window construction notices
stored, 145 missing (posted Dec 22 to 27). Small gap until then: a customer who adds a new trade before the first full import
waits for that import instead of getting a targeted one.

## Holdout note
On Dec 28 the staging walk edited a test company's profile, which triggered the app's normal targeted import on staging. It
stored 343 public notices dated Dec 22 or later and matched 40 to test company D. Found on Dec 29 by counting only. The
frozen engine files have had no commits since the Dec 24 freeze and both freezes verify. The walk's printed cases were four
historical notices, and test company D's numbers were read two seconds after the edit, before the import finished. The rows
were left in place: the walk script refuses to run while they exist, and staging needs a reset before development resumes.
