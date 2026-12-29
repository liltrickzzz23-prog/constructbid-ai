---
title: "Moving ConstructBid's hosting to the United States"
subtitle: "Proposal and runbook. ConstructBid AI, Development Cycle 5, December 29, 2026. NOTHING HAS BEEN MOVED OR CHANGED."
---

# Recommendation

**Move, after the freeze fix is live and before the first contractor pilot.** Move the application and its database together, to Railway's US East region in Virginia. The speed gain is large, the monthly cost change is about zero, and with roughly 18 customer accounts today the interruption is as cheap as it will ever be. Every month of new customers makes it more expensive.

This is a recommendation. It needs your separate approval and a chosen date.

# Where things are now

| Part | Region | Fact |
|---|---|---|
| Website and app (production) | Singapore, `asia-southeast1-eqsg3a`, one copy | Verified in Railway |
| Production database, Postgres 18, 2 GB volume, 632 MB used | Singapore | Verified |
| Nightly backup job, daily restore test | Singapore | Verified. Backups are encrypted and kept in a separate storage bucket |
| Staging site and its database | Singapore | Verified. Not part of this move |
| Railway's regions | California, Virginia, Amsterdam, Singapore | Railway's documentation. Virginia is `us-east4-eqdc4a` |

# What it costs in speed

Measured December 29 from your own computer on the East Coast:

| Measurement | Median |
|---|---|
| ConstructBid's lightest page (12 tries) | **258 ms** (251 to 351) |
| A server in Singapore | about 255 ms |
| A server in Northern Virginia | **about 22 ms** |
| A server on the US West Coast | about 85 ms |
| ConstructBid's own work on that request | 5 to 15 ms |

Nearly all the wait is distance. In Virginia the same request should take about **30 to 40 ms**, which is an estimate from the figures above, not a test of ConstructBid there. A screen that makes several calls in a row saves that on each one, so it adds up to a second or more on the heaviest screens. It doesn't make imports, matching or the freeze better. That's the separate fix.

# What must move together

**The app and its database, in one window.** One screen can ask the database a dozen or more questions in a row. With the app in Virginia and the database left in Singapore, each question would cross the ocean and back, about 230 ms each, so a page that takes under a second now could take several. The daily import, which saves 72,000 notices, would suffer the most. Leaving them split for more than a few minutes is the worst available state.

The backup job and restore test can move later the same day. They read across the ocean slowly but safely.

# Costs

| Item | Amount | Basis |
|---|---|---|
| Monthly hosting after the move | About the same as now: **$13 this period** ($10.81 to $13.24 in earlier months) | Railway's bill. Its price list shows no regional difference |
| Second database during the move, 7 days | **About $1 to $2** | Estimate from $10 per GB of memory a month and $0.15 per GB of storage |
| Moving the data | **Under $0.10** | About 650 MB at $0.05 per GB if it's charged at all |
| Purchases | **None** | Everything uses your existing plan |

# Two ways to do it

| | A. Change the region of both services | B. New US database, copy, then switch (recommended) |
|---|---|---|
| How | Railway moves the database's volume itself | A second Postgres is made in Virginia, the data copied and checked, then the app pointed at it |
| Site down | Unknown until it happens. Railway says a volume move causes downtime and can take a while | **10 to 20 minutes**, estimated. The copy itself should take 2 to 4 |
| Way back | Move the volume back, the same wait again | **Point the app at the old database.** It's still there, untouched |
| Can be rehearsed | Not on the real volume | **Yes**, completely, with a restored backup |

Option B's advantage is the rehearsal and the way back.

# What is protected, and how

| What | How it moves | How it's checked |
|---|---|---|
| Customer records, saved opportunities, proposals, Field Reports, team accounts, notes | All in the database, copied whole | Row count and checksum of every table on both sides, the same method the daily restore test uses |
| Uploaded documents | Stored inside the database, not on a disk | Same, plus one real document opened and compared |
| Passwords and sessions | Passwords are stored scrambled in the database. Sessions depend on a secret in the app's settings, which stays put | An existing session keeps working and an existing password signs in |
| 72,000 public notices and history | Same copy | Count compared, then the next daily import is watched |
| Benchmark data | The frozen snapshots are files in the code repository, plus staging's locked area. Neither is touched | The freeze check prints FROZEN-OK before and after |
| Scheduled jobs | Run by the app itself and by Railway's timers, both unchanged | First backup, restore test and import after the move are read, not assumed |
| Secrets | Not copied anywhere by hand. The app keeps its settings. Only the database address changes, through Railway's own reference | Nothing is printed or pasted |
| Domain and DNS | The domain is attached to the service, which doesn't change. **Railway can still hand out a new address in rare cases** | Both web addresses and their certificates are checked right after. If Railway asks for a DNS change, we stop and you decide |

# Runbook

Pick a weekday evening, after the day's import has finished and more than three hours before the nightly backup (about 3:20 AM Eastern).

**A week or so before**

1. Freeze fix released and quiet for at least three days.
2. Rehearse: make the US database, load last night's backup into it, time it, check it, and run the app against it from a private copy. Record the times. Delete the private copy.
3. You approve the date, and the notice to customers if you want one.

**Just before**

4. Check that last night's backup and this morning's restore test passed, and that the backup includes the full 72,000 notices.
5. Take one more backup by hand. Write down the running version and row counts.
6. Confirm no import or matching is running.

**The window (site down from step 7 to step 11)**

7. Stop the app so nothing can be written.
8. Copy the database to Virginia.
9. Compare every table: row counts and checksums. **Any difference: stop, restart the old app, nothing lost.**
10. Point the app at the new database and change the app's region to `us-east4-eqdc4a`.
11. Start it. Check: health page, sign-in, a saved opportunity, a document download, a proposal, both web addresses.

**After**

12. Turn the old database read-only and keep it **7 days**. Don't delete it without your approval.
13. Move the backup job and restore test, run each once, read the results.
14. Watch the next daily import and matching from start to finish.
15. Measure the speed again from your computer and compare with the table above.

# Rollback

- **Before step 11:** start the old app again. Nothing was changed.
- **After step 11, before anyone has saved anything new:** point the app back at the old database and region. Minutes.
- **After customers have saved new work in Virginia:** going back would lose it unless it's copied the other way. That needs a second, shorter stop, so from here fixing forward is usually better. Decide within the first hour.

# Risks

| Risk | Chance | What limits it |
|---|---|---|
| Data lost or changed in the copy | Low | Writes stopped, checksums on every table, old database kept, separate encrypted backups |
| Longer outage than planned | Medium | The rehearsal gives a real time. Hard stop at 45 minutes: go back |
| An import starts mid-move | Low | App stopped. If a run is cut off, the app refuses a second one for up to 30 minutes, then recovers. Known behavior |
| Domain or certificate trouble | Low | Checked at once. DNS isn't touched without you |
| New database has different settings | Low | Same Postgres version. Settings compared in the rehearsal |
| Database password is new | Certain | Railway supplies it by reference. The backup jobs are updated the same way |

# What I couldn't verify

- ConstructBid's real speed in Virginia. Nothing was deployed there.
- How long Railway's own volume move would take (option A).
- Whether every Railway region had capacity on your plan on the day. The rehearsal answers it.
