---
title: "What's still wrong, worst first"
subtitle: "ConstructBid AI, December 30, 2026"
---

# Still open

| # | Severity | Problem | Where | What it could do | Way out |
|---|---|---|---|---|---|
| 1 | **High** | Paid AI is open to anyone who signs up, with no spending limit | **Production** | Spend your money | Remove one setting. **Your decision** |
| 2 | **High** | Passwords can be guessed without limit | **Production** | Someone gets into an account | Second hotfix, package B. **Your decision** |
| 3 | **High** | Requirements in scans, drawings and SAM.gov attachments aren't read | Every version | A missed requirement or deadline | Warnings are shown. The contractor must open every file |
| 4 | **High** | Pages freeze about 30 seconds during the daily import | **Production** | A failed click, once a day | The freeze fix. See document 02 |
| 5 | Medium | One company's matching fails for a day if two numbers clash | **Production** | Leads arrive a day late | Second hotfix, package A. **Your decision** |
| 6 | Medium | The attachment reader misses things. 30% of what I planted in an unseen file | Staging | False comfort | It says "read the file yourself". Test on 20 real files |
| 7 | Medium | **A contractor with $150,000 of bonding was shown a large military design-build job as a strong fit**, because the notice gave no value | Every version | Wasted reading. A small firm may doubt the rest | The matching engine is frozen until the benchmarks are done, so I recorded it and changed nothing. Decide after February 2 |
| 8 | Medium | Two uploaded files for one job are compared with the notice, not with each other | Staging | A contradiction between them is missed | Build it if a pilot user runs into it |
| 9 | Medium | Sites run in Singapore. Each click travels about a quarter second further | All | Feels slow | Virginia move, after January 12 |
| 10 | Medium | First matches can take over a minute, and the market check up to 30 seconds, when several people start at once | Staging | Someone gives up | Fine for five companies. Needs work before a public launch |
| 11 | Medium | No two-step sign-in, virus scanning or outside security test | All | | Before the first charge |
| 12 | Low | A proposal asks for 76 to 91 boxes | Staging | First-timers stop halfway | Do the first with them on a call |
| 13 | Low | The picture library has a known weakness with no fix published | All | Not reachable that I can find | Check monthly |
| 14 | Low | Production messages about AI use technical words | Production | Confusing | Replaced in the unreleased version |

# Found and fixed this cycle, on staging

| Problem | How it was found | Checked again |
|---|---|---|
| **Today said "Nothing is waiting on you. No bids due within a week" while strong matches were due in five days** | Comparing two live staging screenshots | Strong fits closing within a week now come first. Confirmed on live staging: "2 strong fits close within a week" |
| Empty Submitted, Subcontract and Done lists said **"undefined"** | Audit on live staging | Audit run again on live staging: gone |
| Setup never asked for the business ZIP after the market check | Walk on live staging | Walked again on live staging: ZIP asked and saved for all ten who gave one |
| **Setup lost what you were typing** when your matches finished loading in the background | The second walk on live staging: a ZIP code vanished | Real browser: name, services, ZIP and job size all lost before, all kept now. Walked again on live staging |
| **Pressing Next twice on a slow connection skipped a setup step**, and on the last one left a blank page | One of three final walks on live staging stopped there | Real browser with a slow line: blank page before, right step now. Walked again on live staging |
| The compare bar covered Next and Save buttons | Audit on live staging | Audit run again on live staging: gone |
| **On phones and tablets, the compare and "select several" bars hid the last job's buttons completely** | Audit of the local copy. My first fix only worked on desktops | Real browser at 390, 768 and 1440 wide: 4 buttons hidden before, none after |
| Calendar items 18 pixels high on phones | Audit on live staging | Audit run again on live staging: gone |
| "23 open matches" that were all unsuitable | Screenshot from live staging | Walked again on live staging: ZIP asked and saved for all ten who gave one |
| **A forwarded email with a deadline and a bid opening used the later date** | Ten made-up emails. Not switched on anywhere | Test |
| 30 wrong passwords from a stranger could lock out a customer | Security review | Test |
| A proposal's requirement table pointed to past projects for work still to be done | Reading the examples | Proposals made again and read |
| A solicitation that contradicts itself wasn't noticed | Example 8 | Test. The final file stays locked |
| Contractor's plans, risks and reasons had nowhere to go | Reading as an evaluator | Eight examples |
| Uploads of any size, six-character passwords, a public list of addresses, no protection against being framed by another site | Security review | Test and scan |

# Not defects, but things the audit reported

- **"Failed" award-history look-ups and slow recompetes** came from my test blocking the outside call on purpose. Those two features weren't checked live this time.
- **"Typed words lost"** in the ZIP and CAGE boxes: those boxes only accept 5 characters, and the test typed more.
