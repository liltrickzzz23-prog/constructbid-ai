---
title: "Risk register"
subtitle: "ConstructBid AI, December 29, 2026. Ordered by what could hurt most."
---

Chance and harm are my judgment. "Live" means it affects production today.

| # | Risk | Live? | Chance | Harm | What limits it now | What would fix it | Owner |
|---|---|---|---|---|---|---|---|
| 1 | **Not enough good bids for many contractors**, so they leave | Yes | **High** | High | Honest market check before sign-up | Choose the right customers first. Bring in the contractor's own alerts | Mac |
| 2 | **Nobody has shown they'll use or pay for it** | Yes | **High** | High | None | The pilot | Mac |
| 3 | A contractor relies on the notice text and misses a requirement in an attachment | On release | Medium | High | Warnings on every requirements page. "Ready" never says compliant | Attachment reader released and tested on scans | Build |
| 4 | A false statement the contractor confirmed goes into a federal offer | On release | Low | **Very high** (legal) | Unsupported claims flagged. The file says who stated what | Terms of service. A plain warning beside the confirm box | Mac, lawyer |
| 5 | No terms, privacy notice or insurance before real customers | Yes | Certain | High | Drafts | Lawyer and insurance agent | Mac |
| 6 | The site freezes for 30 seconds or so during the daily import | **Yes** | Daily | Medium | Few visitors | Approve the hotfix | Mac |
| 7 | **Passwords can be guessed without limit** | **Yes** | Low | High | Passwords are scrambled, 17 users | On staging. Release it, or approve a tiny second hotfix | Mac |
| 8 | One company's matching fails for a day when two numbers clash | **Yes** | Low now, grows with customers | Medium | Corrects itself the next day, admin alert | On staging | Mac |
| 9 | A wrong recommendation wastes a contractor's bid effort | Yes | Medium | Medium | Reasons shown. Benchmark on January 12 and February 2 | Real results from the benchmark and pilot | Build |
| 10 | Everything runs once, in Singapore | Yes | Low | High | Encrypted daily backups, restored and checked daily | US move. Later, a second copy of the app | Mac |
| 11 | The latest verified backup is from before the full collection | Yes, until tomorrow | Low | Medium | Notices can be downloaded again | Tomorrow's 4:51 AM restore test | Automatic |
| 12 | Storage fills | Yes | Low | Medium | Daily check, alerts at 60, 70 and 75%. 31% used | About 300 days to 75% | Automatic |
| 13 | SAM.gov changes or stops its daily file | Yes | Low | **Very high** | Alert within a day, old data kept | A second route (its API) tested in advance | Build |
| 14 | A real customer's file is lost or leaks | Yes | Low | Very high | Companies kept apart, backups | Outside security test, two-step sign-in, virus scanning, a written plan | Mac |
| 15 | Paid AI costs run up | No | Low | Medium | Off by default now, monthly cap, daily cap per company | Keep off | Mac |
| 16 | The large unreleased branch keeps growing: @@COMMITS@@ commits | No | High | Medium | Rehearsed upgrade and rollback | Release it in one go after the hotfix. Stop adding features | Mac |
| 17 | The only reviewer is the one who wrote it | Yes | Certain | Medium | Tests, your independent reviewer | A second person reads the release | Mac |
| 18 | A state agency objects to how data is used | No | Low | Medium | Only licensed DC data, off in production | Written permission first | Mac |
| 19 | The benchmark comes back below target | No | Medium | Medium | Both engines frozen, blind judging | Say so publicly and fix it | Build |
| 20 | One founder does sales, support and product | Yes | High | High | None | Keep the pilot to 3 to 5 companies | Mac |

**New this cycle:** 7, 8, 11. **Reduced:** 6 (fix ready), 4 (claims audit), 15 (off by default). **Raised:** 1, because the fuller supply numbers and DC didn't change the picture enough.
