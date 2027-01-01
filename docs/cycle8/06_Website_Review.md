---
title: "Public website: what's wrong now, and the version for you to review"
subtitle: "ConstructBid AI, January 1, 2027. Nothing here is public."
---

# Look at this first

**The live homepage shows three customer quotes with no names:** "We used to spend 15 hours a week…", "The proposal generator alone is worth it…", and "Getting an alert 10 minutes after…". They're credited only to "Government Contractor", "Construction Firm Owner" and "BD Manager". I can't find anyone behind them. If they aren't real people who said those words, they should come down soon, whatever you decide about pricing. Made-up testimonials break federal advertising rules. I'm not a lawyer, but this isn't a gray area.

**Are they real?** If not, tell me to release the package below after you've seen the pages. It removes them.

# What the live site says that isn't true

| Where | It says | The facts |
|---|---|---|
| Homepage, how it works, feature list, FAQ | Scans SAM.gov every 6 hours | Once a day |
| Homepage, search description, Twitter card | Free 14-day trial | True today, but it reads as the offer |
| Pricing section, FAQ | $299 a month | Not the price you plan to charge |
| Google's structured data | Price 299, valid to December 31, 2027 | Same |
| Feature list, pricing list | State and local support | The product covers federal notices only |
| Feature list, pricing list | Email, SMS and weekly digest | Customer email is off. I found no text messages being sent |
| Homepage, feature list | AI scoring, one-click proposals, unlimited proposals | Paid AI is off |
| FAQ | You need a SAM.gov API key | You don't |
| Headline, feature list | "Win more", "dominate", "the edge your competitors don't have" | Promises about outcomes |
| Dashboard banner, billing card, upgrade window | $299 a month, Upgrade to Pro | Same price problem, inside the product |
| Sign-up button | Start Free 14-Day Trial | Could be read as joining the pilot |
| Terms and privacy | There are none on the live site | Drafts exist on staging. A lawyer hasn't reviewed them |
| Promotional offers | None found in the code | I didn't open Stripe |

# The version for you to review

The pictures are in `Website pages`: "Live now" is today's homepage, drawn from the live version's code. "Release package" is what would go public. "Staging version" belongs to the newer product. The new pages say:

- We're looking for a few construction contractors for a pilot, **free for the companies we select**.
- **Standard pricing hasn't been finalized.** No number anywhere.
- Asking, or making an account, **doesn't reserve a place**.
- No promise about eligibility, compliance or winning.

| Place | Staging | Release package |
|---|---|---|
| Homepage, menu, FAQ, search text, structured data | Done | Done |
| Sign-up screen | Done | Done |
| Account banners and billing card | Done | Done |
| Market check page | Price line removed | Not on the live site |
| Terms | Trial section rewritten | Not on the live site |

**The release package** is branch `website-pilot-copy`, commit `b866a83`, built on top of the hardening release so it can follow it. Four files of wording. It doesn't touch Stripe, checkout, prices or billing settings. Its 128 tests pass. It describes only what the live product does today, so it's plainer than the staging version.

# Decide these when you look

1. **The Subscribe buttons.** The package replaces them with "Ask about pricing", so nobody can start a $299 subscription from inside the product. Checkout itself stays as it is. I think that's right, and it's your call.
2. **The mailbox.** Every button writes to support@constructbidai.com. Check that mail sent there reaches you before this goes live.
3. **Samuel's quote.** It stays, with his name. Make sure he's still happy with it.
