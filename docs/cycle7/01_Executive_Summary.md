# Development Cycle 7: summary

> **Corrected January 1, 2027.** Four statements in Cycle 7 were wrong: the roofing item (wet insulation, not decking), Mac's city (Hampton), "nobody has been contacted", and "three in four contradictions". See Cycle 8 report 01.


**My advice: stop adding features. The next useful fact is whether one real contractor will use this, and no more building can tell us that.**

*December 30, 2026. "Staging" is the private test site. "Production" is what the public sees.*

## Production

- **Paid AI is off.** Removed at 2:33 AM and tested.
- **Freeze fix:** released at 5:00 AM after every condition passed. 26 checks passed afterwards and nothing was lost. **It passed its first real import at 11:01 AM:** slowest page 0.75 seconds, none failed.
- **Second hotfix:** not released. Package B alone would have removed package A, so I built and tested the two together. That commit needs your approval.
- **New risk found:** a person removed from a team keeps access for up to 30 days. The fix is ready for your approval.
- **New fault found:** every platform SAM.gov key has expired. Only you can make a new one.

## Product, on staging only

| | Before | Now | How sure |
|---|---|---|---|
| Roofing-type contradictions | Not checked | Blocked until fixed | 21 of 28 unseen planted mistakes caught, no false alarms on 24 clean proposals |
| Questions shown first for a full proposal | 32 to 51 | 8 to 14 | Counted. Not timed with a person |
| Real documents: what a bidder needs | 61% found | **74% found, 77% of critical items** | 4 unseen documents, 57 items. Rough |
| Solicitation against its amendments | One at a time | Compared, you choose which controls | Made-up documents only |
| Award history, recompetes, SAM.gov links | Not tested live | Work live | Real look-ups |

## What didn't go well

- **The attachment reader isn't good enough to rely on.** On the first fresh set it missed the bid due date in five of seven documents. That cause is fixed; about a quarter of what matters still gets past it.
- **My own corrected renovation proposal still had two mistakes** that the new checker missed. Both are now caught.
- **Not finished:** a real solicitation with its real amendments, the 24-hour and 72-hour freeze checks, and any test by a real contractor.

## Business

- **Costs about $18 a month today.** At $99 a month, 5 customers cover the costs once you charge, and 17 make $1,000. Several inputs are guesses.
- **25 companies researched, five picked, messages drafted.** Nobody has been contacted. For legal help, start with the free SBDC near you.
