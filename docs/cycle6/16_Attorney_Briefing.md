---
title: "Attorney briefing: ConstructBid AI"
subtitle: "Prepared December 30, 2026 for a lawyer to review. Not legal advice. Nothing here has been sent to anyone."
---

# What we need from you

1. **Terms of service** and a **privacy notice** ready to publish. Drafts exist (about 1,900 and 1,500 words).
2. A **one- or two-page pilot agreement** for 3 to 5 contractors using it free.
3. Advice on the **eight questions** at the end.

# The business

| | |
|---|---|
| Product | A website that finds federal construction bids, explains fit, and helps a contractor prepare a proposal |
| Customers | Small and mid-size construction companies in the United States. Business use only |
| Stage | **No paying customers.** About 17 accounts exist, including tests |
| Owner | Mac Knight, Harrisonburg, Virginia |
| Legal entity | **Not formed or not confirmed.** The drafts have a blank for it |
| Price | $99 a month is being considered. The first pilot is free. The live site currently lists $299 |
| Plans | Later: state and local bids from sources that give permission, and reading alert emails a contractor chooses to forward |

# How it works, in the parts that carry risk

| Area | What happens today or in the next release |
|---|---|
| **Recommendations** | Rules compare a public notice with the company's own profile and say "strong match", "worth reviewing" or "not eligible". They can be wrong. Accuracy hasn't been independently measured yet |
| **Proposals** | The app arranges the contractor's own answers into a Word file. It flags claims it can't trace to something they entered. It never says a proposal is compliant. **The contractor confirms and signs** |
| **Contractor's claims** | Offers to the government carry penalties for false statements. The app lets a contractor confirm a flagged claim as true |
| **Missing requirements** | About 29% of notices point to attachments. The app reads the notice, not those files, unless the contractor uploads them. Scans and drawings can't be read. The app says so |
| **AI** | Off in the next release and for the pilot. The version online today offers it. When on, notice text and parts of the company profile go to Anthropic. Uploaded documents don't |
| **Documents** | Contractors can upload licenses, bonds, insurance and solicitation files. These can hold names, signatures and prices |
| **Payments** | Stripe. No live charge has been made. Automatic monthly renewal, online cancellation |
| **Email** | Customer email is switched off |

# Data

| Who | What | Where |
|---|---|---|
| Account holders | Name, email, scrambled password | Railway, currently in Singapore. A move to Virginia is proposed |
| Companies | Profile, bonding, certifications, notes, proposals, prices, past projects with reference names and phone numbers | Same |
| Uploads | Files, stored in the database | Same |
| Backups | Encrypted. Daily for 35 days, monthly for about 13 months | A separate storage bucket |
| Market check visitors | Trade and states, optional email | Same database |

**Companies that touch the data:** Railway (hosting), Stripe (payments), Resend (email), Anthropic (AI, when on), the backup storage provider, and Google Fonts, which sees a visitor's internet address.

**Public sources:** SAM.gov, USAspending.gov and, on staging only, Washington DC's open data (CC BY 4.0, credit required). Virginia's eVA declined automated use on December 22, and we don't collect from it.

# What the drafts already cover

Not a government site. No guarantee of awards. Trial without a card. Renewal, cancellation and a 14-day first-payment refund (proposed). AI limits. Who sees data. Deletion within 30 days, backups expiring on their own schedule.

# Questions for you

1. **Liability.** What cap and wording fit a $99 product whose user could lose a $1 million bid?
2. **Proposals.** Is it enough that the contractor confirms each claim and signs, or do we need a separate acknowledgment at download?
3. **"Eligible" and "strong match".** Could these be read as professional or legal advice?
4. **Automatic renewal.** Do the sign-up and cancellation steps meet Virginia's rules and other states' where customers may be?
5. **Uploads.** What if a contractor uploads a file marked controlled or confidential by an agency? Should we forbid it?
6. **Privacy.** Do any state privacy laws reach a business this small? What must we promise about a breach? Does storage in Singapore need to be disclosed?
7. **Pilot.** Free use, feedback, permission to quote, no guarantee, how it ends, what happens to their data.
8. **Forwarded email.** If a contractor forwards a state's bid alert to us, does the state's site agreement matter? May we store and summarize it?

# What only Mac can supply

- The legal entity: name, type, state, and who owns it. Your father was handling the registration.
- A business address for legal notices.
- Whether you have, or want, general liability and technology errors-and-omissions insurance.
- Your answer on the 14-day refund.
- Who may sign for the company.
- Any agreement with someone who has worked on the product.

# Options and public prices

| Option | Published price | Notes |
|---|---|---|
| Lawyer marketplace (ContractsCounsel), Virginia, review of terms and privacy | Average **$800** | Marketplace's own average, August 2026 |
| Same, all terms and privacy projects | Average **$1,340** | Includes drafting |
| Same, software subscription agreement | Bids average **$1,280** | From 113 bids, December 2026. One Virginia project drew bids from $249 to $2,500 |
| Terms.Law, a California lawyer: review of one document | **$1,500** | Two documents together $2,500 |
| Mike Young, internet lawyer: privacy, terms and refunds package | **$3,995** | Software agreement $1,975 on its own |
| A local Virginia business lawyer | Not published | Usually hourly. Ask for a fixed price |

**My suggestion:** ask for a fixed price to review the two drafts and write the pilot agreement. Plan for **$1,000 to $2,500**. That range is my reading of the prices above, not a quote. Choose someone licensed in Virginia who has done software subscriptions. I haven't contacted anyone.

**Sources:** contractscounsel.com (Virginia terms and privacy review cost; Virginia SaaS agreement pricing), terms.law, mikeyounglaw.com. Checked December 30, 2026.
