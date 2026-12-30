---
title: "Second hotfix: sign-in protection and opportunity numbers"
subtitle: "Two release packages for your decision. ConstructBid AI, December 30, 2026. NOT DEPLOYED."
---

# Recommendation

**Release them as two separate packages, a day apart, after the freeze fix has been quiet for 72 hours.** They touch different things. If sign-in misbehaves, you want to undo that without also undoing the other. The number fix is nearly risk-free, so it goes first.

**Neither needs a database change or a new setting.** Both start from the freeze fix, `c2bd618`, so that one has to be live first.

| | Package A: opportunity numbers | Package B: sign-in protection |
|---|---|---|
| Branch | `hotfix-opportunity-ids` | `hotfix-signin-limit` |
| Commit | `17067fb` | `6e1d01c` |
| Changed files | `sync.py` 1 line, `main.py` 1 line, tests | `signin.py` new, 64 lines. `main.py` about 8 lines. Tests |
| Risk | Very low | Low |
| Way back | Redeploy the version before it, about 2 minutes | Same |

# Package A: opportunity numbers

**The problem.** Each saved opportunity gets a random number with 8 characters. When two match, that company's matching stops for the day. With about 9,400 saved now, the chance that a clash happens somewhere is still small, but it grows with the square of the number of opportunities.

**The fix.** New ones get 16 characters. **Numbers already saved never change**, so links, statuses, notes, proposals and pipeline records keep working.

| Test | Result |
|---|---|
| Forced clash on today's production code | **Fails, as expected.** The whole company's match is lost |
| The same clash with the fix | Works |
| An old 8-character opportunity: status, notes, saving a change | Unchanged and still works |
| The same notice arriving again | Not added twice |
| Six matches at once for one company | Nothing added twice |
| An opportunity added by hand | Works |

# Package B: sign-in protection

**The problem.** Production lets anyone try passwords forever.

**The rule, in any 15 minutes**

| After | What stops |
|---|---|
| 8 wrong passwords for one email from one internet connection | That email from that connection |
| 30 wrong for one email from everywhere | That email, from browsers that never signed in to it |
| 60 wrong from one connection | All sign-ins from it |

**Why customers don't get locked out.** A browser that has signed in to an account before carries a signed marker, and it has its own limit. So a stranger guessing someone's password, even from the same office, **can't lock the owner out of the browser they already use**. The version on staging until tonight didn't do this. Anyone could have locked a customer out with 30 wrong guesses.

| Test | Result |
|---|---|
| Normal sign-in, and seven mistakes followed by the right password | Works, and the count starts again |
| Eight mistakes, then the right password | Refused, with a clear message and how long to wait |
| After 15 minutes | Works without help |
| Trying again during the wait | Doesn't make the wait longer |
| The owner on another connection, or in their usual browser | Works |
| Twelve people in one office, three mistakes each | All get in |
| 40 connections guessing one password | Stopped at 30 |
| One connection trying many accounts | Stopped at 60 |
| Made-up address headers, forged or borrowed marker | No help to the attacker |
| 30 tries at the same instant | Exactly 8 counted, 22 refused |
| People already signed in | Not affected |
| An email that doesn't exist | Same answer as a wrong password |

**What it doesn't do**

- **Production has no "Forgot password" page.** It exists on staging only. So the message tells people to wait or email support.
- Counts are kept in memory. A restart clears them, and each running copy would count separately. Production runs **one copy with one worker**, which I checked in Railway tonight. If you ever run two, the limits double.
- It isn't two-step sign-in.

# Tested together

| Check | Result |
|---|---|
| Full test suite: package A, package B, both together | 97, 109 and 112 tests passed |
| Upgrade from the freeze fix on Postgres 18's little sister, version 16, with 75,000 made-up notices | 21 checks passed. No row lost or changed |
| Daily import and matching during it | 22 checks passed |
| **Rollback:** the freeze-fix code started again on the same database | 21 checks passed |

Not tested: real customer sign-ins on production. That can only happen after release.

# After each release

Sign-in as the internal test company, wrong password refused, opportunity list, one profile change matched, no duplicates, then the next daily import. **Roll back if** a correct password is refused in normal use, or any company's match fails.
