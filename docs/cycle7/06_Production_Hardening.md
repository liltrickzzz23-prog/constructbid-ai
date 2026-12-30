---
title: "Production hardening package"
subtitle: "ConstructBid AI, December 30, 2026. Built and tested on its own branch. NOT deployed. Each release needs your approval."
---

# The short answer

**Two problems matter more than the rest. The first is new: I found it this week.**

1. **A removed team member keeps full access for up to 30 days.** The app checks that a sign-in token is genuine. It never checks that the person still exists.
2. **Changing a password doesn't sign anyone out.** Someone who has your session keeps it.

Both are fixed on branch `hardening-1`, with no database change. It sits on top of the second hotfix, so it can only be released after A and B.

# What each change does

| # | Problem today | Who it can hurt | Fix | Files | Off switch |
|---|---|---|---|---|---|
| 1 | Removed people and old sessions keep working | Any company with a team | Every request checks the person still belongs. A password change ends every other session | `harden.py`, `main.py` | `HARDEN_SESSION=0` |
| 2 | No limit on new accounts | You. A script could fill the database and slow matching for everyone | 5 an hour and 10 a day from one connection, 100 a day in all | `harden.py`, `main.py` | `HARDEN_SIGNUP=0` |
| 3 | No limit on what can be uploaded | You. One request could use up the server's memory or the 5 GB disk | 2 MB, or a 12 MB file for a document. 200 documents a company | `harden.py`, `main.py` | `HARDEN_BODY=0` |
| 4 | Six-character passwords | Every customer | 10 characters for **new** passwords, common ones refused. Existing passwords keep working | `harden.py`, `main.py`, sign-up page | `HARDEN_PASSWORD=0` |
| 5 | Other sites can show the app inside their own page | Customers, through click tricks | Browsers are told to refuse | `harden.py` | `HARDEN_HEADERS=0` |
| 6 | `/docs` lists every address in the app to anyone | You. It's a map for an attacker | Removed | `main.py` | Redeploy |
| 7 | Each build installs whatever library versions exist that day | You. A build can break with no change of ours | All 38 pinned to the versions tested | `requirements.txt` | Redeploy |

**Cost: none. Database change: none.** Rolling back means redeploying the release before it. The off switches avoid even that.

# What people will notice

- **Changing a password signs out your other devices.** The one you're using stays signed in.
- **People signed in before the release stay signed in.** Their old sessions run out within 30 days. Until then, a password change doesn't end those older ones, but removing the person does.
- A new customer needs a 10-character password. The page says so.
- An office of six people signing up in the same hour sees a short wait message on the sixth.

# Library warnings

I checked all production libraries against the public database of known flaws on December 30.

| Library | Known flaw | Does it affect us? |
|---|---|---|
| Pillow 13.0.0, used when making PDFs | CVE-2026-137940. A crafted picture can crash one arithmetic feature | **No.** The app never uses that feature or opens pictures people send. No fixed version exists yet |
| The rest | None | |

# Tests

| Check | Result |
|---|---|
| New tests for this package | 17 passed |
| Full production test set, with these changes | 129 passed, none skipped |

The older tests sign up many made-up accounts with short passwords from one address, so limits 2 and 4 are switched off for them and tested separately.

# Suggested order

| Release | What | Why then |
|---|---|---|
| 1 | Sessions (1) and pinned libraries (7) | The biggest risk, and it makes later builds repeatable |
| 2 | Sign-up, upload and page limits (2, 3, 5, 6) | Before anyone outside is invited |
| 3 | Password rule (4) | Last, because new customers see it |

They ship as one branch with a switch for each part, so 2 and 3 can go out switched off.

# Still open after this

- **No "forgot password".** It needs customer email, which is off. Until then you'd have to help each person by hand.
- **Changing your email or password doesn't ask for the current password.** The live settings page has no box for it. The new design should.
- **SAM.gov keys are expired.** See the decisions list.
- Limits are counted in memory. A restart clears them, and a second server copy would count on its own. Production runs one.
- **Nobody outside has tested any of this.** An independent security test should come before customers store documents.
