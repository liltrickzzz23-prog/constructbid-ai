---
title: "A separate pilot site: plan"
subtitle: "ConstructBid AI, December 30, 2026. PLANNING ONLY. Nothing was created, bought or changed."
---

# Recommendation

**Yes, run the pilot on its own site.** It lets real contractors use the improved version without releasing 210 changed files to production first, and without real contractors landing on staging, where I test and reset things.

**It must start empty.** No production customer data goes into it, ever. Only public notices.

# What it would be

| Part | Plan |
|---|---|
| Code | The improved version, from a fixed commit. It changes only when you agree, not every time I push |
| Address | Railway's free address at first, such as `constructbid-pilot.up.railway.app`. A name like `pilot.constructbidai.com` needs a DNS change, so your approval |
| Database | New and separate. Its own password |
| Notices | Its own daily read of SAM.gov's public file. No link to production's database |
| Who gets in | **Invitation only.** Open sign-up off. You name each company |
| AI | Off. No Anthropic key on it at all |
| Email | Off at first. Password reset would be done by you or me |
| Payments | No Stripe key. Checkout can't open |
| Uploads | On, with size limits. No virus scanning yet, so the pilot agreement should say what not to upload |
| Backups | Nightly, encrypted, separate from production's, with a restore test |
| Region | **Virginia from day one.** A useful trial of the move too |
| Tracking | Which pages and steps are used, per company, stored in its own database. No outside analytics |

# Cost

| Item | A month |
|---|---|
| App, always on, about 300 MB of memory | $3 to $4 |
| Database | $2 to $3 |
| Backups | Under $0.50 |
| **Total** | **About $5 to $7** |

Estimates from Railway's published rates and what production uses. Your whole Railway bill is about $13 a month now.

# What has to be built first

| Work | Size |
|---|---|
| A switch for invitation-only sign-up | Small |
| A page or script for you to invite and remove a company | Small |
| Weekly use report per company | Small |
| "This is a pilot" notice on every page | Tiny |
| Export and delete a company's data at the end | Export exists. Delete needs a test |

# Setting it up, in order

1. You approve this plan and the monthly cost.
2. I create the services, all empty, in Virginia.
3. First import runs. I check counts against production's.
4. Every test company from this cycle walks through it, then is deleted.
5. Backup and restore test pass once.
6. The lawyer's pilot agreement is signed. **Then** the first contractor gets an account.

# How it ends

Each company gets its data as files. If they stay, their account is moved to production by hand, with their written permission. Otherwise it's deleted, and backups expire within 35 days.

# Risks

| Risk | Limit |
|---|---|
| Two sites to look after | Short pilot, fixed version, one daily check covers both |
| A pilot user hits a bug nobody has seen | Weekly call, and you can reach me |
| The pilot and production versions drift apart | Pilot ends before the next large release |
| SAM.gov sees two downloads a day | It's a public file. Two a day is modest |
