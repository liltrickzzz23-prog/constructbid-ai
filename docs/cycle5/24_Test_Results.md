---
title: "Test results"
subtitle: "ConstructBid AI, Development Cycle 5, December 29, 2026"
---

**Passing tests show that the software does what I told it to. They don't show that contractors want it, or that a proposal would be accepted.**

# Summary

| What | Where | Result |
|---|---|---|
| Automated tests, whole suite | Test machine, final version | **424 passed, 0 failed** |
| Hotfix version's own tests | Test machine | **94 passed, 0 failed** |
| Six fictional contractors, start to finish, in a real browser | **Deployed staging**, version fb17609 | **267 checks, 0 failed** |
| Finished packages opened and checked without the app's code | Test machine | **82 checks, 0 failed**, 5 packages |
| Screens at 1440 and 390 pixels, light and dark | Test machine | **0 layout problems found by the checker.** I found 2 by eye and fixed them |
| Release rehearsal, including rollback | Test machine, production's real code | **56 passed, 0 failed** |
| Freeze check on both benchmark engines | Repository | **FROZEN-OK** |
| Hotfix load test | Test machine and Railway | See the hotfix package |

# The six contractors on staging

| | Company (made up) | Screen | Checks | What it covered |
|---|---|---|---|---|
| 1 | HVAC and roofing, three states | 1440 | 45 | Simple quote from sign-up to submission record |
| 2 | Electrical, Virginia | 390 (phone) | 43 | Technical and price proposal on a phone |
| 3 | General contractor, five states | 1366 | 46 | Multi-volume proposal, attachment reading |
| 4 | New company, almost nothing filled in | 375 (phone) | 43 | Unknown answers stay unknown |
| 5 | Fencing, one state | 1280 | 42 | Very little supply, honest message |
| 6 | Mechanical and plumbing, two states | 1280 | 48 | Amendment after finishing, revised and exported again |

All six accounts were removed afterward. Your walkthrough company and its saved work weren't touched.

# Coverage of your list

| Item | Tested | How |
|---|---|---|
| Registration, onboarding, market checker, matching, filters, contract details | Yes | Staging browser |
| Contract comparison, Field Reports, Library, company settings, calendar downloads | Yes | Staging browser and automated tests |
| Eligibility explanations | Yes | Seven cases, and staging |
| Proposals, amendments, delivery statuses, readiness, Word and ZIP | Yes | Staging browser, files opened |
| PDF | **Partly** | The print page is tested. The PDF itself is made by the contractor's browser or Word. The ones here came from LibreOffice |
| Notifications | Yes, inside the app | Email delivery is off |
| Phone layouts and dark mode | Yes | Headless Chrome. **Not a real iPhone, and not Safari** |
| Failed requests, slow connections | Yes | Automated browser tests |
| Many people at once | Yes | 8 nonstop visitors, 20 sign-ups. **Not 100** |

# Not verified

| Service | Why |
|---|---|
| AI reading and questions | Off. Replaced with a stand-in |
| Award history and recompete screens in the browser walk | Stand-in. The data source itself was read live for the supply report |
| Live SAM.gov registration lookup | Not run |
| Live billing and customer email | Off |
| Real attachments with scans or drawings | The reader can't read them |
| Any real contractor | None has used it |

# Failures along the way

- 10 automated tests failed after the AI and reset email defaults were changed. They assumed both were on. One of them exposed a real bug: with AI off, "Ask AI" gave a server error. Fixed.
- The first browser walk on the test machine stopped for contractor 2 because the test script held on to a form field that had been redrawn. The script was fixed.
- The hotfix check on Railway failed four times because of how I'd set it up: a password guard, two deployments sharing one test database, and a time limit.
- The amended package was refused at first because a requirement about insurance was read as a claim. Fixed in the app.
