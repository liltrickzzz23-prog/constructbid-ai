---
title: "Production hotfix: the site freezes during imports and sign-ups"
subtitle: "Release package for your decision. ConstructBid AI, Development Cycle 5, December 29, 2026. NOT DEPLOYED."
---

# Recommendation

**Safe to release, in my judgment, and worth doing.** It's small, needs no settings or database change, changes no data, and can be undone in about two minutes. **I haven't deployed it and won't until you approve this exact version.**

Nobody else has reviewed the code. If you want a second look first, the exact changes are in **05_Hotfix_Exact_Changes.diff**, 44 changed lines plus tests.

**How urgent is it?** Real, not an emergency. Production answered 372 successful requests in the last seven days, so few people have been there to hit it. It matters before a pilot or any marketing.

# The problem

Once a day the app reads about 72,000 notices. That work runs in the same place that answers visitors, so while it runs **every page waits**. The same happens, for a shorter time, when a new customer signs up. Since full collection was switched on, the daily pause went from about 5 seconds to about 27.

The fix moves the heavy work to side threads. The site keeps answering while it happens.

# 1. Changed files

| File | Lines | What changed |
|---|---|---|
| `backend/app/sync.py` | about 38 | Reading, saving and cleaning up notices, and matching companies, now run in side threads |
| `backend/app/main.py` | 2 added, 1 removed | Matching calls the side thread, and frees its database connection first |
| `backend/tests/test_sync_freeze.py` | 77, new | Five tests. Three of them fail on today's production code, which is how we know they test the right thing |

Nothing else. None of the improvement branch is in it.

# 2. Exact commit

`c2bd61874a29d9386dc36a8eaaacfff0be116d1f` on branch `hotfix-import-freeze`. It's one commit on top of production's current version, `7da475e`.

# 3. How each change stays safe

| Concern you raised | What the change does |
|---|---|
| Two threads sharing a database session | Never. Each job opens and closes its own |
| Race conditions, duplicate matching | One import at a time, as before. One match at a time per company |
| Transaction conflicts | The import is still all or nothing. If it fails, yesterday's data stays |
| Running out of connections | At most 1 import and 3 matching threads. The most seen at once was 16, the same as today's code. The limit is 500 |
| Different results | Same functions, called from a different place |

# 4 and 5. Settings and database

**None and none.** No new setting is needed. The number of matching threads can be changed with `MATCH_THREADS`, but the default of 3 is right. No table or column changes.

# 6. Deployment

1. You approve this version in writing.
2. I check that the last backup and restore test passed, and write down the running version and row counts.
3. I pick a time away from the import (about 12:30 to 2:30 PM Eastern) and the backup (about 3:20 AM).
4. The one commit goes to the production branch. Railway builds it, starts it, checks it, then switches over.
5. I run the checks in section 10.

# 7. Backup

| | |
|---|---|
| Last nightly backup | December 29, 3:19 AM Eastern, 17 MB, encrypted, 19 tables, 25,748 rows |
| Restored and checked | December 29, 4:51 AM. Every table's row count and checksum matched |
| **Gap** | Both ran **before** the first full import. The first backup with all 72,000 notices will be tomorrow morning's |

**Condition:** deploy after tomorrow's 4:51 AM restore test passes. This fix doesn't rewrite data, so the backup is a precaution. It's still worth waiting a day for.

# 8. Rollback

Redeploy `7da475e` in Railway. About two minutes, no data step. The old code reads everything the new code writes, because nothing about the data changes. An import that's cut off by a restart saves nothing, and yesterday's notices stay. **As today, the app won't start another import for up to 30 minutes after one is cut off.**

# 9. Expected downtime

**None to a few seconds.** Railway starts the new version before stopping the old one. A request in progress at that moment may need a retry.

# 10. After deployment

| When | Check | Good |
|---|---|---|
| First 5 minutes | Home page, sign-in, opportunity list, admin health | All answer, no errors in the logs |
| Same day | Create nothing, change nothing. Compare row counts | Same as before |
| **Next daily import** | Ask the site for a page every 2 seconds while it runs | **Slowest answer under 2 seconds.** Today it would be about 27 |
| After that import | Rows read, new, updated, inactive, cleaned up | About 72,000 rows, 0 errors, 0 cleaned up, collection and 180-day retention unchanged |
| 24 and 72 hours | Memory, connections, errors | Memory under 500 MB, connections under 20, no alerts |

**Roll back if** sign-in fails, the import fails twice, memory passes 700 MB, or pages are slower than before.

# 11. Before and after

Both versions ran the same script with made-up notices and eight pretend visitors who never stop clicking. That's far more than production's real traffic. I ran it twice: on a test machine, and on Railway itself with a throwaway database on the staging server.

**What a visitor waits, slowest 5% of page loads**

| While this happens | Test machine: now | Test machine: fixed | Railway: now | Railway: fixed |
|---|---|---|---|---|
| Nothing special | 0.6 s | 0.6 s | 5.0 s | 2.6 s |
| **First import of 75,000** | **19.1 s** | **0.2 s** | **32.4 s** | **0.2 s** |
| **Daily import of 76,000** | **12.9 s** | **1.0 s** | **26.9 s** | **3.9 s** |
| **Import of 150,000** | **38.9 s** | **1.4 s** | not run | not run |
| 20 sign-ups at once | 5.4 s | 4.8 s | 17.9 s | 5.6 s |
| 12 refreshes and 3 profile changes | 1.6 s | 2.7 s | 10.0 s | 6.4 s |
| Two imports asked for together | 10.2 s | 1.4 s | not run | not run |
| SAM.gov is down | 1.0 s | 1.2 s | not run | not run |
| SAM.gov sends a wrong file | 4.3 s | 1.3 s | not run | not run |

**The other measurements** (test machine unless marked)

| | Now | Fixed |
|---|---|---|
| Typical (median) wait, daily import | 190 ms, but only 84 pages served | 187 ms, 1,370 pages served |
| Longest single wait, daily import | 13.5 s. Railway: 31.3 s | 2.9 s. Railway: 8.6 s |
| Longest single wait, 150,000 | 39.5 s | 6.3 s |
| **Failed requests** | 0 | **0** |
| Most memory | 244 MB | 297 MB. Railway: 292 MB |
| Database locks waiting | 0. Railway: 1 at most | 0 |
| Most database connections | 16 | 16 |
| Time to import with nobody on the site | 19.1 s first, 10.7 s daily | 19.7 s first, 10.0 s daily |
| **Time to import with 8 people clicking nonstop** | **14.7 s. Railway: 34 s** | **94.8 s. Railway: 9 minutes** |
| Time for 20 new sign-ups to get matches | 2.6 s. Railway: 6.5 s | 4.6 s. Railway: 56 s |
| Processor time for the daily import on Railway | 31 s | 555 s, nearly all of it serving 3,431 pages instead of 71 |

**Results compared:** the stored notices are identical, checksum for checksum. No duplicates and nothing missing. Matches are identical for every company except one test company whose profile was changed three times in the same instant. The last change to arrive won, and it was a different one in each run.

**Killed in the middle of an import:** stored data unchanged in both versions. The next import works after the 30-minute guard.

# What this doesn't fix

1. **Imports take longer when the site is very busy.** Visitors now come first and the import shares what's left. Under nonstop clicking by eight people it took nine minutes on Railway. At today's traffic it should take the usual 30 to 45 seconds. When you have dozens of people online at once, the import should move to its own small service. That's a later job.
2. **Twenty sign-ups in the same second are still slow**, about 5 seconds for the unlucky ones. Each one needs real work.
3. **Loading a long opportunity list takes real processor time** on its own. That's the "nothing special" row.
4. **Distance.** Every click still travels to Singapore, about a quarter of a second. See the hosting proposal.

# 12. Decision

> **Approve hotfix `c2bd618` for production, to be deployed after the December 30 restore test passes: yes or no?**

# How it was tested

94 automated tests pass on the hotfix version. The load script used production's exact code and the exact hotfix code, PostgreSQL 16 on the test machine and PostgreSQL 18 on Railway, and the same fictional companies. The Railway run of the old code and the final run of the new code were 15 minutes apart on shared hardware, so read those columns as "much better", not as exact ratios. The Railway test database was dropped afterward. No customer data was used.
