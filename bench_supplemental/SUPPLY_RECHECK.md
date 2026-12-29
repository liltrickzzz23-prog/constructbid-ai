# Supply reassessment (Dec 29, 2026)

The original (benchmark/supply_90d.json, Dec 21) is unchanged. This is a new, separate run on public data posted Sep 22 to Dec 21, 2026.

## What the original used
SAM.gov's full daily public file of Dec 21, construction notices in every trade (5,209). Rerunning it reproduces all 22
profiles exactly. It did not use the customer-trade-filtered database, so missing trades did not affect it. Its real gap: the
daily file drops archived notices, so older weeks were thin. 11 of p01's 14 strong matches, for example, were from the last 30 days.

## Rerun with SAM.gov's archived files added (9,403 notices, same frozen engine and rules)
| | Original | With archived notices | Same, only trades production stored before D2 |
|---|---|---|---|
| Median strong matches per contractor per month | 0.7 | 1.3 | 0.7 |
| Profiles under one a month | 13 of 22 | 9 of 22 | 12 of 22 |
| Profiles with none in 90 days | 4 | 1 | 5 |

In the last 30 days alone the median is 2, and 4 of 22 had none.

| Profile | Original, strong in 90 days | With archive | In trades stored before D2 |
|---|---|---|---|
| p01 Mid-Atlantic HVAC, renovation and roofing | 14 | 17 | 13 |
| p02 Texas highway and site, 8(a) | 5 | 5 | 5 |
| p03 Florida landscaping, WOSB | 1 | 2 | 2 |
| p04 Pacific Northwest site and utility, SDVOSB | 1 | 3 | 3 |
| p05 Nationwide mechanical | 44 | 82 | 70 |
| p06 California electrical, small business | 5 | 8 | 0 |
| p07 Northeast roofing | 2 | 5 | 3 |
| p08 Southeast general contractor, HUBZone | 4 | 7 | 6 |
| p09 Colorado and Utah painting and flooring, VOSB | 0 | 1 | 0 |
| p10 Gulf Coast marine and dredging | 1 | 2 | 2 |
| p11 Midwest abatement and demolition | 0 | 2 | 0 |
| p12 Hawaii and Guam general contractor, SDVOSB | 6 | 6 | 6 |
| p13 Alaska civil and site | 2 | 2 | 2 |
| p14 New England electrical, small business | 1 | 4 | 0 |
| p15 Northern Plains and Mountain roads | 4 | 10 | 10 |
| p16 Florida and Georgia roofing, SDVOSB | 2 | 4 | 1 |
| p17 Southwest fencing | 1 | 2 | 1 |
| p18 Mid-Atlantic fire protection | 1 | 1 | 1 |
| p19 Texas and Oklahoma HVAC and plumbing, small | 0 | 2 | 2 |
| p20 California general contractor, 8(a) | 10 | 12 | 12 |
| p21 Central Plains concrete and paving | 0 | 0 | 0 |
| p22 Nationwide environmental remediation | 13 | 21 | 3 |

## Reading it
- Archived history: raised p05, p15, p22, p06, p14, p07, p08 and p01 most.
- Trades production didn't store before D2: p22 (3 of 21 kept), p06 (0 of 8), p14 (0 of 4), p16 (1 of 4), p11 (0 of 2) and p09 (0 of 1) lose most. D2 is meant to close this; not proven until imports run.
- Truly thin federal supply, even with complete public data: p21 none, p09 and p18 one, p03, p10, p11, p13, p17 and p19 two in 90 days.
- p10's 47 open strong matches vs almost no new ones: 45 are long-running New Orleans District dredging notices, first posted as far back as early 2025.

## Limits
22 invented profiles, one season, 90 days, one engine whose strong matches are not all right. Fewer strong matches appear in
the first month (a procurement is dated by its latest notice, and archived rows can carry less text), so early weeks may
still be understated. Good enough to say supply varies widely by trade and region. Not good enough for a claim such as "X
matches a month". Data after Dec 21 was dropped on its date and never evaluated.
