---
title: "Release readiness, checked again from scratch"
subtitle: "ConstructBid AI, December 30, 2026"
---

# Seven stages

| Stage | Ready? | What stands in the way |
|---|---|---|
| **1. Production today** | **Running, with three known faults** | Freezes for about 30 seconds a day. Unlimited password guessing. Paid AI open to anyone who signs up |
| **2. Production after the freeze fix** | **Ready, waiting for the 4:51 AM backup check** | Everything checkable before then passed. Fixes the freeze only |
| **3. Second hotfix** | **Ready, needs your approval** | The freeze fix must be live and quiet first |
| **4. The whole improved version** | **Not yet** | Not rehearsed on a real backup. No outside reviewer. Terms not approved. About 34,000 changed lines |
| **5. Unpaid pilot** | **Close. Three things** | Pilot agreement from a lawyer, a separate pilot site, and contractors who say yes |
| **6. Paid pilot** | **No** | Everything above, plus a legal entity, terms, insurance, someone who agrees to pay, and an accuracy number |
| **7. Public launch** | **No** | Everything above, plus state and local supply or a narrow market that proves it pays, two-step sign-in, an outside security test, and support cover beyond you |

# What each feature's evidence really shows

"Independently verified" means something other than my own tests agreed: real SAM.gov data checked against the source, a checksum, or a separate program reading the output. **No contractor, lawyer or outside tester has verified anything yet.**

| Feature | Status |
|---|---|
| Daily SAM.gov import, every notice kept | **Independently verified** in production |
| Nightly backup and daily restore | **Independently verified** in production |
| 180-day retention | Partially verified. The real test is January 1 |
| Freeze fix | Partially verified. Not yet in production |
| Sign-in protection, longer numbers | Partially verified, not in production |
| Matching and "strong match" | **Partially verified. Accuracy unknown** until January 12 and February 2 |
| Eligibility wording | Partially verified |
| Deadlines, calendar and calendar file | Partially verified. A separate calendar reader accepted the file |
| Proposal writing, Word and ZIP files | Partially verified. A separate checker and I read them. No evaluator has |
| Amendment tracking | Partially verified, with made-up amendments |
| Attachments: PDF, Word, Excel | Partially verified, staging only |
| Attachments: scans and drawings | **Missing** |
| Market check, setup, Today, Pipeline, Library, Field Reports | Partially verified, on live staging |
| Award history, recompetes | Partially verified. Outside calls were stood in for during tonight's walk |
| Paid AI on staging | Implemented, unverified since it was turned off |
| Stripe checkout and renewal | Partially verified in test mode. Never with a real payment |
| Customer email and password reset by email | Implemented, unverified with real customers. Off |
| Email forwarding | Partially implemented. Tested with made-up messages. **Deferred** by you |
| DC data | Partially verified, staging only. **Off in production** |
| State and local bids | **Missing**, apart from DC |
| Two-step sign-in, virus scanning | **Missing**, deferred |
| Legal pages | Partially implemented. **Blocked** on a lawyer and an entity |

# Go or no-go for the whole version

All of these, not most of them: freeze fix quiet for 72 hours · rehearsal on a real backup passes · legal pages approved · a second person reads the settings list · February benchmark reported, whatever it says · at least one pilot contractor has finished a proposal in it.
