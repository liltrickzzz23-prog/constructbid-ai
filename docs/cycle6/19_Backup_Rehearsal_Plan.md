---
title: "Rehearsing the full release on a real backup: procedure for approval"
subtitle: "ConstructBid AI, December 30, 2026. Not run. No copy of production data was made."
---

# Why bother

I've rehearsed the big release many times with made-up data, and it works. **Made-up data doesn't have the odd things real history has.** A failed release is much cheaper to find on a copy.

# The rule

Real customer data goes into a sealed copy that nobody can reach from the internet, for about an hour, and is then destroyed. **Never into ordinary staging.**

# The procedure you'd be approving

| Step | What happens | Safeguard |
|---|---|---|
| 1 | Create a temporary database and a temporary job in the same Railway project | No public address on either. Names start with `rehearsal-` |
| 2 | The job reads last night's **encrypted** backup and restores it there | Same key and code as the daily restore test, which already does this every morning |
| 3 | Check every table's rows and checksums | Stop on any difference |
| 4 | **Switch off everything that reaches out:** customer email off, no Stripe key, no AI key, no SAM.gov key, background jobs off | The job refuses to start if any of those settings is present |
| 5 | Start the new version on the copy. Time the upgrade | |
| 6 | Compare every original row and column with what was there before | Counts and checksums only. No customer content is printed |
| 7 | Open the main pages as the internal test company | Not as a customer |
| 8 | Start today's production version on the upgraded copy: this is the rollback test | |
| 9 | Delete the database, its disk and the job | I confirm in Railway that they're gone and report it |

**Who can see it:** only this project's Railway account, which already holds production. **How long:** under two hours. **Cost:** about 10 cents. **If something goes wrong:** production isn't touched at any step. It isn't even connected.

**The one real risk** is a second copy of customer data existing for an hour. Railway also keeps a deleted disk for a short time before erasing it, and I'll check and report how long.

# Already covered with made-up data

| Check | Result |
|---|---|
| Upgrade keeps every original row and column | Passed, December 29 |
| Old passwords and sign-ins still work | Passed |
| Production's code runs on the upgraded database | Passed |
| No outside call is made | Passed. Every outside service was a trap |
| **New tonight:** the same for the freeze fix and the second hotfix, with 75,000 notices | Passed, 75 checks |

# What I need from you

"Approved: run the backup rehearsal as written." Until then I won't make the copy. The daily backup checks carry on as they do now.
