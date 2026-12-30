---
title: "Forwarded bid emails: design and test"
subtitle: "ConstructBid AI, December 30, 2026. Tested with made-up emails only. No address exists and nothing is switched on."
---

# In short

A contractor forwards a bid alert they already receive, and it appears in their own list with its due date. **The design works on ten made-up emails. It hasn't seen a real one**, and real ones are messier.

Writing those ten turned up **a mistake that could have cost someone a bid**. When an email showed both a submission deadline and a bid opening a day later, the reader used the later date. It now uses the earlier one and says there were two.

# How it would work

1. The contractor presses a button and gets a private address. Only they can see it, and they can replace it.
2. They forward an alert from the email they sign in with.
3. The app checks that it really came from them, reads it as plain text, and adds one opportunity **to their company only**.
4. Anything it isn't sure of is marked "check the notice".

# What the ten emails showed

| | Before tonight | After fixing what it missed |
|---|---|---|
| Details right (31 written down beforehand) | 25 | 31, no longer a fair test |
| **Wrong due dates stated** | **1** | **0** |
| Cancelled bid recognized | No | Yes, marked CANCELLED |
| An email listing several bids | Would have become one muddled entry | Refused, with a message to forward the one notice |
| "Friday at noon" | No date stated, asks them to check | Same |

# Risks and what handles them

| Risk | Handling |
|---|---|
| Someone else sends to the address | Must come from a user of that company **and** pass the email sender checks (SPF or DKIM). Anything else is refused |
| Instructions hidden in the email | Stored as text, never followed. No AI reads it |
| Bad links and attachments | Only secure links are kept, look-alikes dropped. Attachments are never opened, and program files get the email refused |
| Another company seeing it | Never shared, never added to the common store |
| **Terms of the site that sent the alert** | **Unsettled.** Virginia has said no to redistribution. A contractor passing on their own alert may be different, but a lawyer should say so |

# Before it could be switched on

1. Two of the first five pilot contractors say they get alerts worth forwarding.
2. The lawyer clears it.
3. You approve a receiving service and the one address record it needs. Expect $0 to $20 a month, which I haven't had quoted.
4. I test it on 20 real alerts the contractors agreed to share, with names removed.

**My advice: don't build further until step 1 happens.**

# DC data, checked again

It stays **off in production** and limited to staging. On the last staging read (December 29) DC had **three open construction bids** it published itself. Credit is shown on every record, federal rules aren't applied to it, a solicitation is never doubled, and bids only open to DC's own approved list are left out. 13 tests cover this. Three bids don't justify more time.
