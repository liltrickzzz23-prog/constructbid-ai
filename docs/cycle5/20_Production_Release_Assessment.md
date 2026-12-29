---
title: "Full release assessment and checklist"
subtitle: "The improvement branch, separate from the freeze hotfix. ConstructBid AI, Development Cycle 5, December 29, 2026. Nothing was deployed to production."
---

# Verdict

**Don't release the whole branch yet, and don't split it into many pieces.** The upgrade itself rehearsed cleanly: nothing was lost and rolling back works. What's missing isn't code. It's a real person using it, a legal page, and your own decision on each item in the checklist.

Release in three steps:

1. **The freeze hotfix, now.** Three files, no settings, no database change.
2. **Everything else as one release**, after the hotfix has been quiet for a few days and the go/no-go list below is met.
3. **Features that stay off** in that release, each turned on later by its own decision: paid AI, attachments, email forwarding, DC data, live billing, customer email.

Why not smaller pieces? The new screens, proposal workspace, eligibility checks and package status all rely on each other and on the same new tables. Splitting them would create combinations nobody has tested. The safety valve is a setting instead: `UI_DEFAULT=classic` brings back the old screens without a rollback.

# Inventory

| | |
|---|---|
| Commits ahead of production | **204**. Your figure of about 190 was right at the start of this cycle: 189 |
| Changed files | **210** (about +33,700 and −1,170 lines). It was 178 at the start |
| Where they are | About a quarter is the app itself. The rest is tests, checking scripts and benchmark records |
| Web addresses the app answers | 69 in production, 152 here. **None were removed**, so old browser tabs keep working |
| Database | **New tables and new columns only.** Nothing is renamed, dropped or converted. They are created when the app starts, in 1.3 seconds on 75,000 notices |
| Separate migration step | None |
| New packages | `pypdf`, `python-docx`. `stripe` is now held at 17.2.0 instead of "whatever is newest" |
| Background work | Same daily import and matching. New: follow-up checks for the notification center. Weekly archive import exists but is off |
| Railway timers | Unchanged |
| Sign-in | Same passwords and sessions. **New: changing or resetting a password signs out every other device** |
| Customer email | Off, controlled by the same setting. Password reset email also stays off |
| Billing | Same live Stripe settings. **New: two offers of the same subscription can't both be charged** |
| Storage | About 2.9 MB a day from notices, unchanged. The upgrade itself added 39 MB on the test copy |

## Settings the release needs

**None are required.** Everything new is off or safe when nothing is set. That was not true a day ago. While preparing this I found four features that would have **switched themselves on** at release, because production already holds the keys they use:

| Feature | Before | Now |
|---|---|---|
| Paid AI reading of notices | On | Off until `AI_ENABLED=1` |
| Automatic AI reading of new matches | 5 a run | 0 |
| Weekly archive import | On | Off |
| Password reset email while customer email is off | Sent | Not sent |

**One consequence to decide:** production today lets a customer press "Ask AI" and "Draft with AI", which are paid calls. With this release both say the AI is off. That fits your current rule. If you want today's behavior, set `AI_ENABLED=1` and the monthly cap ($50 by default).

# The rehearsal

Production's real code made a database and was used by six made-up people. This branch was then started on that database with production's setting names and none of staging's. Every outside service was replaced by a trap that records calls. Then production's code was put back.

| Check | Result |
|---|---|
| Every original row and column identical after the upgrade | **Pass**, 75,692 rows |
| Old sessions, passwords and an invited team member | **Pass** |
| Company profiles, documents (byte for byte), partners, library, saved searches | **Pass**, 4 companies |
| Opportunities with their statuses and notes | **Pass**, 652 checked |
| Subscription details | **Pass**, unchanged |
| Staging-only features off | **Pass**: attachments, legal drafts, email intake, DC |
| Customer email sent | **None** |
| Paid AI calls | **None** |
| Daily import and matching run on their own | **Pass** |
| New account beside old ones; one company can't open another's proposal | **Pass** |
| **Rollback:** production's code on the upgraded database, old accounts intact | **Pass** |
| **Rollback:** proposals written after the release | Still stored, but the old version can't show them |

**56 checks, 56 passed.** The first run had failures. Two came from a test file that was too small, and one from my own check: it counted alerts to your address as customer email. Both were corrected and it was run again from the start.

It also **found a real bug**. Opportunity numbers were short enough that two could clash by chance, and one clash stopped that company's matching for the day. It would have become likely as customers were added. Fixed here. **Production still has it**, and I kept it out of the hotfix because you asked for nothing unrelated there.

**What the rehearsal doesn't prove:** it used made-up accounts, not a copy of production. Production's own data has history that made-up data doesn't. Restoring last night's encrypted backup into a private database and repeating the upgrade is on the checklist, and it needs your approval because it handles real customer records.

# Security review

Checked with controlled test accounts. This is my own review, not an outside one.

| Area | Finding |
|---|---|
| One company reading another's data | Blocked in every route tested, including proposals, files, notes and exports |
| Team roles | Only an admin of the company can invite or remove people. Removed members lose access |
| Passwords | Stored with bcrypt. Reset links last one hour, work once and are stored scrambled |
| File uploads | Type and size limits. **No virus scanning** |
| Formula tricks in uploaded CSVs | Stripped |
| Web page injection from notices or file names | Escaped, with tests |
| Two-step sign-in | **Not available** |
| Guessing passwords | **There was no limit at all, and production still has none.** Added on staging this cycle: 8 wrong tries in 15 minutes from one connection, 30 for one address. Kept in memory, so a restart resets it |
| Password length | 6 characters minimum. **Should be longer** |
| Encryption of stored files | By the hosting disk only. Not separately encrypted |
| Outside penetration test | **Never done** |

# Risks that could hurt a customer

1. **A missed requirement.** The app reads notice text, not drawings or specifications. The screens say so. A hurried contractor may still trust it too much.
2. **A wrong statement the contractor typed.** It's flagged when nothing on file supports it, but the contractor can confirm something untrue.
3. **Work written after the release is hidden if we roll back.** It isn't lost.
4. **One server, one region, one database.** A Railway outage in Singapore takes everything down.
5. **No staging copy of real customer use.** Nobody except you and test accounts has used the new screens.

# Go / no-go checklist

**Go only if every line is "yes". I can't approve my own release.**

| # | Condition | Now |
|---|---|---|
| 1 | Freeze hotfix live and quiet for 3 days | **No**. Needs your approval |
| 2 | Full automated tests pass on the exact version | **Yes.** 424 passed, 0 failed |
| 3 | Browser acceptance passes on deployed staging | **Yes.** 267 checks, 0 failed, version fb17609 |
| 4 | Rehearsal passes with made-up accounts | **Yes** |
| 5 | Rehearsal repeated on a private copy of last night's backup | **No**. Needs your approval |
| 6 | Last night's backup restored and checked, **with the full 72,000 notices in it** | **Not yet.** Today's restore test passed at 4:51 AM Eastern, before the first full import. Tomorrow's will be the first with the full set |
| 7 | Benchmark freeze check says FROZEN-OK | **Yes** |
| 8 | Someone other than me has reviewed the change | **No** |
| 9 | You've done the walkthrough on the final version | **No**. The December 29 walkthrough was an earlier version |
| 10 | Legal pages reviewed, or the release goes out without them | **No** |
| 11 | You've decided whether contractor-pressed AI stays on | **No** |
| 12 | Customers told that the screens will change | **No**. Customer email is off, so this needs a plan |
| 13 | A quiet time is chosen, away from the daily import and backup | **No** |

**No-go, stop at once, if:** any original row differs after the upgrade; sign-in fails for an existing account; one customer email or paid AI call goes out unexpectedly; the first import fails; pages take over 3 seconds for more than 5 minutes; or anyone sees another company's data.

# Release steps, when you say so

1. Check the list above. Write down the running version and the row counts.
2. Take a backup by hand and confirm it uploaded.
3. Merge the exact tested version. Railway builds it and starts it beside the old one, so the expected interruption is **zero to a few seconds**.
4. Within 10 minutes: sign in with an existing account, open an opportunity, a document and a proposal, and look at the admin health page.
5. Compare row counts.
6. Watch the next daily import and matching.
7. After 24 and 72 hours: errors, storage, speed.

**Rollback:** redeploy the previous version from Railway. No database step. About two minutes. New proposals and packages written in between stay stored and reappear when the new version returns.
