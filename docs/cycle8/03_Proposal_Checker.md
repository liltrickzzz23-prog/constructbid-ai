---
title: "The proposal checker"
subtitle: "ConstructBid AI, January 1, 2027. The roofing correction, and how much the checker really catches."
---

# The roofing case

**I got this wrong in Cycle 7.** Report 07 said the missing price was for rotten decking. It wasn't. Decking had a price: $14.50 a square foot for 400 square feet. What had none was extra **wet insulation**, which the text promised to replace "at the unit price in our offer".

- **Does the checker name it now?** Yes. Run on the original text and prices, it says no price line covers wet insulation beyond what shows, and doesn't mention decking.
- **Is it guarded?** The exact case is a permanent test, with eleven more pairs of easily confused items and six cases where the same item is worded differently.

# How many contradictions it catches

In Cycle 7 I said it catches about three in four. **That was misleading.** It came from contradictions I had written and then tuned the rules on. Two new sets, written first and run once before any change, say otherwise:

| Set | Caught, first run | Serious ones caught | False alarms |
|---|---|---|---|
| Fifth, 36 planted contradictions | **13 of 36** | 9 of 28 | 0 of 30 |
| Sixth, 33 planted contradictions | **6 of 33** | 5 of 29 | 0 of 30 |

After fixing rules, the fifth set went to 36 of 36 and the sixth to 13 of 33. Those are corrected numbers, not evidence of how it does on the next proposal.

**What that means.** Fixed rules catch numbers, dates, prices, forms and names that don't match. They mostly miss a sentence that quietly says the opposite of a requirement in different words.

# What I changed because of it

Instead of pretending to catch everything, the Readiness step now puts **each requirement next to the sentences you wrote about it**, and asks you to tick that they agree. In the sixth set, 20 of the 21 mistakes that broke a requirement landed beside that requirement, four to ten rows a proposal. I tuned the placement on that set, so expect less on new ones.

Your tick covers the exact words shown. If either side changes, it opens again.

# The seven misses from the fourth set

**I can name only one.** The list was in a temporary file that a later run overwrote. The one I can show is a "fifteen-year" warranty written in words, which the rules didn't read. They do now. Every first run is saved in the repository from here on.

# Scenario 8

The concern was right. When a solicitation contradicted itself, one click on "I checked, it's right" cleared it with no evidence. Now it needs the written answer or the amendment: which value, from whom, on what date. Or you can follow the stricter one, and that choice stays visible in the package. The proposal is then checked against the answer. That caught a compliance table still quoting the old ten-page limit.

# Three more things the demonstration turned up

| Found | Fixed on staging |
|---|---|
| An attached amendment never had to be acknowledged | It's now listed, and final files wait for it |
| A mandatory site visit nobody said they attended didn't hold up "Ready" | It does now |
| You could say you attended a visit that hasn't happened yet | It's flagged |

# Contradictions that can still pass

- A method the solicitation forbids, described in other words.
- A promise that's possible but not in your price.
- Anything that depends on a drawing, a scan or a page it couldn't read.
- Anything where you tick without reading.
