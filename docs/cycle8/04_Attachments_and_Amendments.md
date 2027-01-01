---
title: "Reading attachments and real amendments"
subtitle: "ConstructBid AI, January 1, 2027. Tested on public solicitations published before December 22, 2026."
---

**I wrote both the reader and the answer key, so this is not independent human validation.** The answer keys were written from the documents before the reader ran on them, and they're in the repository.

# What I could get

**16 new solicitations, not the 30 you asked for.** Nineteen more were tried: most of those websites refuse automated downloads, and our SAM.gov keys no longer work. I didn't work around any refusal. The 16 come from eight states and nine buyers; six are from one California county, so they say less than 16 unrelated ones would.

| Group | Solicitations | Use |
|---|---|---|
| Development | 2 | Writing new rules |
| Validation | 3 | Checking them |
| Final | 9 | Run once, rules frozen |
| Last | 2 | Kept back, run once after the fixes that followed |

# How much it finds

"Critical" means a deadline, visit, form, bond, insurance limit, price item or anything that can get an offer thrown out.

| First run on documents it had never seen | All | Critical |
|---|---|---|
| Final set | 72 of 92 | 65 of 82, or 79% |
| Last set | 29 of 39 | 28 of 37, or 76% |
| **Together** | **101 of 131** | **93 of 119. It missed 26, about one in five** |

Cycle 7's figure was 77%. **So on new documents the reader is about where it was.** Rules I write fix the documents in front of me and help the next ones only a little. After the fixes, the same sets score 96% and 100% on critical items, and those numbers don't predict the next document.

# How much of what it finds is right

| | |
|---|---|
| Key findings, 60 picked at random from the final set | 52 useful, 8 wrong or noise (87%) |
| Dates, final set, first run | **39 of 71 right.** Most wrong ones called a question deadline or a job walk an offer deadline |
| Dates, last set, after the first repair | 9 of 15 right. Four completion dates were called offer deadlines, and an earlier meeting was listed twice |
| Dates, both sets, after the second repair | 50 of 52 right. The other two are that earlier meeting. Not unseen any more |

**The wrong dates were the worst finding of this cycle.** Cycle 7 measured what was missed and never measured how many dates were mislabeled. That's corrected.

# The critical ones it missed on first sight

**Final set:** the offer deadline in two solicitations (Park Hill schools, Alameda first floor). No fax or email (Albany). Name subcontractors (Albany, Rockford). The changed unit size and the $10,000 allowance (Chester). Questions seven days before, no substitutions, manufacturer approval (Park Hill). Acknowledge the addendum, the addendum governs, 5% bid deposit (Rockford). License and registration (two Alameda jobs). Labor agreement, prevailing wage (Alameda first floor).

**Last set:** attend one of two meetings, numbers in words and figures, no exceptions, non-collusion form, price held 90 days, surety rating, liquidated damages, $50,000 contingency, disqualified without the pre-bid meeting.

**Still missed after the fixes:** the allowance, one registration rule, one prevailing wage line, a few lower-value items.

# What the product does about it

- **A deadline found in a file never replaces the official one.** Both are shown and you choose.
- **If a solicitation has no offer deadline the reader can find, it's marked "Partly read"** with the reason, and the proposal can't be called ready until you've read it yourself.
- **Pages it can't read are named**, and hold up the ready status.
- The warning that documents may contain more requirements stays.

| Outcome | How it's handled |
|---|---|
| Found correctly | Shown with its page and words |
| Missed | Can't be shown. The warning is there for these |
| Found wrongly | You'll see the quote, so you can judge |
| Unreadable | The page is named |
| Needs professional judgment | Listed for you to confirm, never decided |

# Real amendments

Six real packages, each with its original and its published addenda. Expectations written first.

| Package | Addenda | What really changed |
|---|---|---|
| Miami-Dade switchgear, I190058 | 1 | Due date September 2 to 16, 2025 |
| Oregon State, Skoro House, 2025-016603 | 1 | Due date October 8 to 10, 2024 |
| Alameda HVAC, 08-24/25 | 2 | Units move from roof to ground, alternate dropped, $500 a day, new finish date, new forms |
| Alameda electrical, 09-24/25 | 2 | Same kind of changes |
| Alameda painting, 07-24/25 | 2 | What gets painted, $500 a day, new forms |
| Alameda first floor, 01-25/26 | 2 | Specifications, drawings, list all subcontractors |

| Behavior | First run | After fixes |
|---|---|---|
| Notices the amendment | 6 of 6 | 6 of 6 |
| Shows what changed | **13 of 33** | 32 of 33 |
| Keeps your work | Not measured: my test saved it wrongly | 6 of 6 |
| Reopens the readiness review | 12 of 12 | 12 of 12 |
| Asks when it isn't clear which document controls | **6 of 9** | 9 of 9 |
| Keeps old information out of the final | **2 of 10** | 13 of 13 |

**Some of the first-run misses were faults in my test, and the later tests are slightly wider, so don't read the two columns as a pure before and after.** Two of the six packages had been read in Cycle 7.

**Is it verified on real amendments?** On these six, after repairs, yes. On a seventh it hasn't seen, expect it to notice the amendment and hold the proposal, and expect it to miss some of the changes. None of these was a federal amendment, and none changed quantities in a price schedule.
