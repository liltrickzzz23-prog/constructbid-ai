---
title: "Benchmark and data integrity"
subtitle: "ConstructBid AI, checked December 30, 2026, 12:00 to 12:30 AM Eastern"
---

**Everything is protected and on schedule. There is no accuracy number yet, and none should be quoted.**

| # | Check | Result |
|---|---|---|
| 1 | Original engine, frozen December 21 | Files unchanged since |
| 2 | Improved engine, frozen December 24 | `FROZEN-OK`, commit 63350a65bc3b, snapshot 3aedc559272c0060, 43 files. Run before each change was pushed tonight |
| 3 | Daily SAM.gov collection | Last import December 29, 12:56 PM: success, 72,397 notices, 57,795 of them new, 0 errors, 42 seconds |
| 4 | Every notice kept | On. No trade filter was used in that import |
| 5 | 180-day retention | Working so far. 0 removed. The oldest inactive notice, from December 15, is still there |
| 6 | Backup and restore | December 29 passed. **December 30 runs at 3:19 and 4:51 AM** and is the first with all 72,000 notices. Pending as I write this |
| 7 | Disk | 632 MB of 2 GB, 31% |
| 8 | Staging's locked area | Untouched. No benchmark-period notice was read. The supply study drops anything dated December 22 or later before reading its text |
| 9 | January 1 retention check | Scheduled, 10:07 AM |
| 10 | January 8, 10 and 11 freeze checks | Scheduled |
| 11 | January 12 original benchmark | Scheduled, 2:23 PM |
| 12 | February 2 improved benchmark | Scheduled, 2:23 PM |
| | Daily storage and import check | Ran December 29, 2:44 PM, succeeded. Next today, 2:43 PM |

I made no duplicates. One new scheduled check was added: the freeze-fix release at 5:08 AM.

# Known limits, to be repeated with any result

- **December 22 to January 11 can't prove the improved engine.** It was finished after that window opened. Only January 12 to February 1 can.
- **Three notices are missing from the first window.** They were posted and archived before full collection began. That's under 1% of the roughly 324 known when I counted. **They won't be added back**, and the result must say so. None are missing from the second window.
- The other 119 archived notices fall before both windows. They don't matter here.
- The same system that built the engine arranges the judging. A separate judge that sees no labels, and a second judge, limit that. They don't remove it.

# After the freeze fix goes live

The daily import may move by up to six hours that day. **At least one import a day is what the benchmark needs**, and I'll confirm it.
