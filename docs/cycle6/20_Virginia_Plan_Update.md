---
title: "Moving to Virginia: what's new since the last plan"
subtitle: "ConstructBid AI, December 30, 2026. PLANNING ONLY. Nothing was moved."
---

The full runbook is Cycle 5's document 18, and it still stands. This page adds what you asked for and what I learned.

# Order

1. Freeze fix live and **quiet for 72 hours**. The earliest that can be is Saturday, January 2.
2. The benchmark windows end. **January 11** is the last day of the first one. Moving during it risks a missed daily import, so **I'd move after January 12**, not before.
3. Rehearse with a restored backup. It needs the same approval as document 19.
4. You choose the evening.

**That's my one change of advice:** the old plan said "before the first pilot". If the pilot runs on its own site in Virginia, production's move is no longer urgent.

# Before the move, all of these must be true

- Freeze fix quiet for 72 hours, and the last three daily imports finished.
- That night's backup restored and checked, with all 72,000 notices.
- The rehearsal copied everything with matching checksums, and its time is written down.
- Nobody is mid-import, and no benchmark export is due within 24 hours.
- You've approved the date, and a notice to account holders if you want one.

# What tonight's checks add

| Fact | Why it matters |
|---|---|
| Production's database holds **242 MB of data**. The rest of the 632 MB is Postgres's own log | The copy should take a few minutes |
| The first full import took **42 seconds** in total | Even a repeated import is quick |
| One app copy, one worker, 4 database connections | Nothing else holds the database open |
| Railway has **no automatic disk snapshot** for this database. The nightly encrypted backup is the only one | Take one by hand just before |

# Expected result

About 260 ms saved on every click for an East Coast visitor, down to roughly 30 to 40 ms. That's an estimate until the pilot site, or the rehearsal, measures it.

# Cost and way back

$1 to $2 for a second database for a week. **Point the app back at Singapore** within the first hour if anything is wrong. After customers save new work in Virginia, fix forward instead.
