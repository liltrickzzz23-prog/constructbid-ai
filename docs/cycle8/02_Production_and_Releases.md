---
title: "Production, releases and scheduled tasks"
subtitle: "ConstructBid AI, January 1, 2027. All times Eastern."
---

# Update, January 2: package A is live

**Released January 2 at 12:39 PM,** after the 72-hour check passed. Production now runs `17067fb`.

| Check, made January 2 between 12:30 and 12:43 PM | Result |
|---|---|
| Freeze fix, 72 hours | Passed. Four daily imports, no server errors, no restarts |
| January 2 import | Finished 11:03 AM in 27 seconds. 66,781 notices, 2.5% fewer than the day before. Nothing deleted |
| Saved work since before the freeze fix | 9,438 opportunities before, 9,501 now. None lost, changed or duplicated |
| Backup | Made 3:21 AM, restored 4:47 AM. All 19 tables matched |
| Paid AI, customer email | No AI key in the service. Email off. All 67 logged emails were held back |
| Package A's tests | 96 passed, 1 skipped, on the exact library versions a fresh build used that day |
| After release | 22 of 22 checks passed: sign-in, accounts, opportunities, saved numbers, matching, separation between companies, speed, email off |
| Backup service after release | Restore test run again. Passed |

**Found on the way:** five libraries had newer versions than the ones tested before, including the sign-in library. Package A doesn't pin versions, so I retested on the new ones before releasing. The combined fix has the same gap and needs the same retest. Hardening fixes it by pinning them.

**Also seen:** automated scanners probed the site, most recently January 2 at 12:26 PM. Every private address refused them. They could read the public list of addresses, which hardening turns off.

**The schedule moved** because the service restarted. Jobs now run at 12:39 and 6:39, morning and evening. The daily import is at about 12:39 PM.

# Where production stood on January 1

| | |
|---|---|
| Live version | `c2bd618`, the freeze fix, since December 30 at 5:00 AM |
| Health | Up the whole time. No server errors, no restarts since release |
| Daily imports | December 30, 31 and January 1 all finished. Nothing deleted |
| Accounts and saved work | Nothing lost or changed. 9,501 opportunities, 63 more than before |
| Backups | Made and restored into a scratch database on December 31 and January 1. All 19 tables matched |
| Paid AI | Off |
| Customer email | Off. None has been sent since the log began on December 16 |
| Database | 259 MB |

Nothing new had been released by January 1.

# The checks that were missed

The 24-hour check of the freeze fix was due December 31 and wasn't done then. **I did it on January 1, between 10:40 and 11:15 AM. It is a late check, not an on-time one.**

**What happened.** Two separate things:

1. The 24-hour check and the January 1 retention check were reminders tied to this chat. They fired, and nobody acted on them until you wrote.
2. On December 31, every scheduled task on your account that opens a new session failed to start with "access denied". That includes the daily storage check, the lead agent and the inbox task. It points to an account-level access problem that day, such as a usage or plan limit. I can't see which.

**What I did.** A one-time test task ran and succeeded January 1 at 11:27 AM, so new sessions start again. Each release step now has its own reminder, and each one says to start the clock later if it's woken late.

**What's still weak.** The release steps depend on this chat waking up. If a day passes with no message from me after a planned step, send me any message and I'll pick it up.

# The late check, in numbers

| Check | Result |
|---|---|
| Opportunities lost, changed or duplicated | 0, 0, 0 |
| Accounts, companies, documents | Unchanged |
| Matching after each import | Worked. 16 opportunities added January 1 |
| Opportunity list | 0.64 seconds, 0.94 before the fix |
| Memory during an import | 215 MB at the peak, back to 141 MB |
| Waiting database locks | 0 |

The automated report says 17 of 18 passed. The one "fail" was a false alarm in my script: it counted emails that were written but held back. All 66 were held back. I fixed the count.

**January 1 retention check: passed.** No notice has been deleted since December 29. The 217 inactive notices from December 16 are still there. The first cleanup under the 180-day rule is June 23, 2027.

**One thing to know:** January 1's government file had 68,508 notices, 4.6% fewer than the day before. It's a year-end drop in active notices, and nothing was lost on our side.

# What's next

| Step | Earliest | What has to be true |
|---|---|---|
| Package A, `17067fb` | **Done, January 2, 12:39 PM** | Passed |
| Combined fix, `ee6b185` | January 3, 2:15 PM | 24 stable hours after A, and one daily import |
| Hardening, `d21a240`, with the new sign-in secret | January 4, 3:10 PM | 24 stable hours after the combined fix, one daily import, and your answer below |

**If a step slips, the later ones move with it.** The full steps and the way back are in `RELEASE_RUNBOOK.md`.

**Rehearsal.** I ran all three releases, the new secret and a rollback on real servers with a copy of the database structure and every protection on. 139 checks, 139 passed. Each commit's own tests pass too: 97, 112 and 129.

# Before the sign-in secret changes

**What it's used for:** signed-in sessions, the "remember this browser" cookie, and links inside emails. Nothing is encrypted with it, and no customer email ever went out, so nothing is lost for good. Everyone has to sign in again once.

**The gap:** production has no "forgot password". If you don't know your production password, the change locks you out until I reset it by hand, which needs your approval.

**Protections that come on:** limits on sign-ups and uploads, sessions that end when a person is removed or changes a password, ten-character minimum for new passwords, no embedding in other sites, no public list of addresses. None is left off.

# Scheduled tasks

"Last success" means I saw it run, not that it's switched on.

| Task | Why | Last success | Next | Status | Missed | Recovery |
|---|---|---|---|---|---|---|
| Daily SAM.gov import | New notices | Jan 1, 11:02 AM | Jan 2, about 11:02 AM | Working | None | It retries by itself |
| Full notice collection | Keeps the record complete | Jan 1, nothing deleted | With each import | Working | None | None needed |
| Nightly encrypted backup | Recovery | Jan 1, 3:18 AM | Jan 2, about 3:18 AM | Working | None | None needed |
| Nightly restore test | Proves the backup works | Jan 1, 4:51 AM | Jan 2, about 4:51 AM | Working | None | None needed |
| Daily storage and import check | Early warning | Jan 1, 2:44 PM | Jan 2, 2:43 PM | Working again | December 31, access denied | I did that day's checks by hand |
| Freeze fix, 24-hour check | Safety of the release | Done late, Jan 1 | Done | Passed | December 31 | Done in full, labeled late |
| Retention check | Nothing deleted early | Jan 1 | June 2027 | Passed | None | None needed |
| Freeze fix, 72-hour check and package A | Release | Jan 2, 12:39 PM | Done | Passed and released | None | None needed |
| Combined fix | Release | Not yet | Jan 3, 2:15 PM | Waiting | None | Reminder in this chat |
| Hardening and secret | Release | Not yet | Jan 4, 3:10 PM | Waiting | None | Reminder in this chat |
| Benchmark freeze checks | Protects the test | Checked by hand Jan 1: frozen and intact | Jan 8, 10 and 11 | Waiting | None | Three separate tries |
| Original benchmark run | First independent score | Not yet | Jan 12, 2:23 PM | Waiting | None | The task says to report gaps, not guess |
| Improved benchmark run | Score of the new engine | Not yet | Feb 2, 2:23 PM | Waiting | None | Same |

**A risk you should know:** if the December 31 access problem comes back on January 12 or February 2, those runs fail too. They can be run late without spoiling the test, because the notices are kept.
