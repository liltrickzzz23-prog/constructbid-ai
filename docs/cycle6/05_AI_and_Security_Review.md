---
title: "Paid AI check and security review"
subtitle: "ConstructBid AI, December 30, 2026. Read-only on production. No paid AI call was made."
---

# The finding that matters most

**Paid AI is on in production, and anyone on the internet can use it at your expense.** Sign-up is open and unlimited. Every new account gets a trial that includes three AI features. There's no spending limit in the app, no count of what's used and no record of the cost.

I found no sign that anyone has done it. In the last seven days (as far back as the logs go) there were **zero** AI requests, only nine visits by automated scanners that were refused.

**The smallest fix is to remove one setting**, `ANTHROPIC_API_KEY`, from the production service. No code changes. It needs your approval, because it changes a production setting and restarts the app.

| Feature in production | With the key (today) | Without it |
|---|---|---|
| "Can we win?" and questions about a bid | Paid AI answer | A plain message that AI isn't set up. The wording is technical |
| Write a proposal section | Paid AI text | The built-in template |
| Speak your company profile | Paid AI reading | Returns nothing. The contractor types instead |

Until then, set a monthly limit in your Anthropic account. Only you can do that.

# Every AI feature

| | Production | Staging and the unreleased version |
|---|---|---|
| On? | **Yes**, for three features | **No.** Off unless `AI_ENABLED=1` is set. It isn't |
| Model | Claude Sonnet 4.6 | Set per feature, only when on |
| What starts it | A person pressing a button. Never a background job | Same |
| Can it start by itself? | No. I read every place in the code that calls it | No |
| Limit per company | **None** | Daily limit per company |
| Limit per month | **None** | Monthly budget in the app |
| Record of cost | **None** | Each call and its cost |
| Longest answer | 800 to 1,500 tokens, so a cent or two each (my estimate) | Similar |

**What I can't see:** what was spent before December 23. Production never recorded it. Your Anthropic billing page has it.

**The pilot works fully with AI off.** All eight example proposals this cycle were made without it.

# Security: ranked

Severity is harm if it happened. Everything here was tested on private copies, never by attacking production.

| # | Severity | Finding | Where | State |
|---|---|---|---|---|
| 1 | **High** | Unlimited free sign-ups can spend your AI money | Production | **Your decision.** Remove one setting |
| 2 | **High** | Unlimited password guessing | Production | **Fixed, awaiting approval** (second hotfix, package B) |
| 3 | **Medium** | 30 wrong guesses could lock any customer out | Staging only | **Fixed tonight** |
| 4 | **Medium** | Unlimited sign-ups fill the database | Production | Fixed on staging: 20 an hour from one connection |
| 5 | **Medium** | An upload can be any size. A 40 MB file was accepted | Production | Fixed on staging: refused |
| 6 | **Medium** | A stolen sign-in works for 30 days and can't be cancelled | Production | Fixed on staging: changing the password ends the others |
| 7 | **Medium** | Building the app fetches whatever library versions are newest that day, so two builds can differ | Both | Fixed on staging: exact versions. For the freeze fix I ran its tests on the versions a build gets tonight |
| 8 | Low | Another site could show ConstructBid inside its own page to trick clicks | Both | Fixed on staging |
| 9 | Low | Six-character passwords accepted by the server, although the screen asks for eight | Both | Fixed on staging |
| 10 | Low | A public list of every address the app answers to | Both | Fixed on staging: hidden on hosted sites |
| 11 | Low | Sign-up says when an email already has an account | Both | Accepted. Hiding it needs email confirmation, and customer email is off |
| 12 | Low | Known weakness in Pillow 13.0.0, a picture library that comes with the PDF tool (CVE-2026-137940) | Both | No fixed version is published. The app doesn't open customers' pictures with it. Check again monthly |
| 13 | Gap | No two-step sign-in, no virus scanning, no outside test | Both | Before paid customers |

# What held up

| Test | Result |
|---|---|
| One company trying to open, change or delete another's records through every address with an id | **459 tries, none worked** (77 on production's code) |
| Requests without signing in | Refused everywhere they should be |
| Forged sign-ins (guessed secret, no signature) | Refused |
| Fake payment message | Production checks Stripe's signature when its secret is set, and it is set |
| Passwords | Scrambled with bcrypt, never logged |
| Hostile PDF, Word and Excel files | Contained in a separate process with no secrets and no network |
| Instructions hidden inside an uploaded file | Shown as text, followed by nothing |

# What this review isn't

I wrote most of this code, and I reviewed it. An outsider should test it before paying customers store documents in it. I ran no intrusive test on the live site.
