# What is live, and what isn't

*Times are Eastern. December 30, 2026.*

| Item | State |
|---|---|
| Paid AI | **Off** since 2:33 AM |
| Freeze fix | **Live** since 5:00 AM. Passed its first real import at 11:01 AM. 24-hour and 72-hour checks still to come |
| Second hotfix | Not deployed. Waiting on conditions, and on your approval of the combined commit |
| Hardening release | Not deployed. Needs your approval |
| Customer email | Off |
| Billing, Stripe, DNS, hosting | Not touched |

# 1. Paid AI is off: written confirmation

- I removed one production setting, `ANTHROPIC_API_KEY`, and changed nothing else. Production went from 23 settings to 22.
- The new copy was live at 2:34 AM on the same code as before. The key's value was not shown, copied or saved.
- **Test:** the live AI question feature now answers "AI not configured". The built-in proposal text, which uses no AI, still works.
- **Nothing else moved:** 9,438 saved opportunities and 73,737 notices unchanged, no duplicates, email still off. 25 checks passed. One was explained: a routine weekly summary was logged as "suppressed" before the change; nothing was sent.
- **Rollback rule:** the older production copy still has AI switched on. I won't roll back to it. Any rollback uses the copy from 2:34 AM or later.
- The key still exists in your Anthropic account. **Delete it there if you want certainty that nothing can use it.**

# 2. Freeze fix, commit c2bd618

**94 against 93 + 1 skipped.** Same 94 tests both times. One, which checks that old backups are kept correctly, needs a helper package missing from the machine that ran them the second time, so it was skipped. With the package installed: **94 passed, 0 skipped**. No code differed.

**Conditions checked before release, all passed:**

| Condition | Result |
|---|---|
| Today's backup | Made at 3:22 AM. 19 tables, 83,613 rows |
| Restore test | Passed at 4:47 AM. All 19 tables match, including 73,737 notices |
| Exact code | `c2bd618`, straight after the live version. Three files changed, one of them a test |
| Production quiet | No import or matching running, no waiting locks, no staged changes, one copy of the app |
| Safety check | 11 of 11 passed |
| Way back | The 2:34 AM copy, with AI off. No database step needed |

**After release:** 26 of 26 checks passed.

| | Before | After |
|---|---|---|
| Saved opportunities | 9,438 | 9,438, no status or note changed |
| Accounts, companies, projects, documents | | Identical |
| Notices, duplicates | 73,737, none | 73,737, none |
| Home page, median | 25 ms | 13 ms |
| Dashboard page, median | 31 ms | 23 ms |
| Test company's opportunity list | 0.94 s | 0.58 s |
| Customer email, paid AI | Off | Off, tested again |

Small speed differences like these vary from minute to minute. They only show that nothing got slower.

**First real import, 11:01 AM: passed.**

| | Result |
|---|---|
| Import | 11:01:04 to 11:01:34 AM, 30 seconds (42 the day before, on the old version) |
| Rows read and kept | 72,709 of 72,709. Nothing cleaned up early, so full collection and the 180-day rule hold |
| New notices | 1,322. 1,013 were marked closed. 75,059 stored in all |
| Matching | 3 seconds. 7 companies, 26 opportunities added, 110 updated, 0 failed |
| Slowest page during import and matching | **0.75 seconds**, against 0.70 just before it started |
| Failed pages | 0 of 216. No server errors since the release |
| Duplicates, waiting locks | None |
| Database connections | 4 at most |
| Memory | 116 MB before, 130 MB at its highest |
| Processor | 0.29 of one core in the busiest minute |
| Existing opportunities | None lost, no status or note changed |

My page test ran every 2 seconds, so about 17 requests fell inside the import. On the old version, a 75,000-notice test stopped pages for up to 19 seconds.

**One automatic check failed, and it was a false alarm.** The email log grew by 3. All 3 were alerts the app held back because customer email is off, and the site made no contact with the email service. Nothing was sent. The check counts held-back messages as if they were sent.

The release also rebuilt the nightly backup and restore services, because they follow the same branch. Their own code didn't change. Tomorrow's backup will confirm it.

**Before the change, for comparison** (12:12 AM): home page 18 ms at the median, status page 11 ms, 4 database connections, last import 72,397 rows in 42 seconds.

**I'm not calling it proven.** That takes the 24-hour and 72-hour checks, set for December 31 and January 2 at 12:30 PM.

# 3. Second hotfix

**Package B on its own would have removed package A.** Both start from the same earlier commit. I built the combined version and tested it: 112 passed, 0 skipped.

**Combined commit for your approval:** `ee6b18516dcf2d36b9a548b614b46381dcb2a4b2`

| | |
|---|---|
| Changes against the freeze fix | `main.py` 14 lines, new `signin.py` 64 lines, `sync.py` 1 line, two test files. Exact diff in "6 Code for approval" |
| Database change | None |
| Unrelated features | None |
| Copies of the app running | One, one worker. The sign-in limit relies on that |
| Order | A (`17067fb`), wait 24 hours and one good import, then the combined commit. Not `6e1d01c` |

**Still to happen before A:** 72 quiet hours after the freeze fix, successful daily imports, a current backup and restore, then a fresh check that nothing critical is running and that AI and email are off.

**Package A, number collisions.** A now stops with an error if two saved records ever get the same number. I recommend a small later patch: undo and try once more with new numbers. With 12-character numbers a collision is extremely unlikely, so it shouldn't hold up A.

**Package B, sign-in limits.**

| Checked | Result |
|---|---|
| Normal sign-in | Works. A right password clears that browser's earlier mistakes |
| Too many wrong passwords | Refused after 8 for one email from one connection, 30 for one email from everywhere, or 60 from one connection, in any 15 minutes |
| People already signed in | Not affected |
| An office sharing one connection | Everyone can sign in. 60 wrong tries from the whole office in 15 minutes would block new sign-ins there |
| A browser that has signed in before | Has its own count, so a stranger's guessing can't lock the owner out of it |
| Coming back after the wait | Works with the right password. Trying during the wait doesn't make it longer |
| Account recovery | Production has no "forgot password". Someone who forgot needs you |

**Limits of B:** counts live in memory. They reset on every deploy, and would be per copy if you ever ran two. It slows a guesser down; it doesn't stop one who uses many connections.

# 4. A production fault I found: SAM.gov keys have expired

Every platform SAM.gov key is refused as invalid. The daily import doesn't use them, so contracts still arrive. Filling in a company from its UEI doesn't work. Only you can make a new key.

# 5. A smaller finding: the sign-in secret is short

Production's sign-in secret is 21 characters. The usual minimum is 32. I found this in a warning in the log, not by reading the secret. It isn't evidence of a break-in. Replacing it signs everyone out once, so I suggest doing it with the hardening release. It's a settings change and needs your approval.
