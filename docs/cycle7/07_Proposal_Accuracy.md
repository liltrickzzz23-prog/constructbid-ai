# Proposal accuracy: the roofing mistake and what now catches it

> **Corrected January 1, 2027.** The missing price was for extra **wet insulation**, not rotten decking. Decking had a price. Also, "about three in four contradictions" was measured on examples the rules were tuned on. On new sets the first run caught 13 of 36 and 6 of 33. See Cycle 8 report 03.


*All proposals here are for made-up companies. Nothing in this document is on the live site; it is on staging.*

## Why the roofing proposal contradicted itself, and why I missed it

The Cycle 6 small-roof proposal said that extra wet insulation found during the work would be replaced at the unit price in the offer. The price sheet had no such line. (Decking did have one.)

- **Where the sentence came from:** the made-up contractor's own answer to "What could go wrong?". The app copied it word for word, as it should.
- **Why the app said nothing:** it checked each section on its own. It never compared a promise in the text with the price lines.
- **Why my review missed it:** I checked that every sentence came from the contractor and that nothing was invented. I didn't check whether the sentences agreed with the prices. The test asked "is this supported?" and not "is this consistent?".

Opening the original today, the app stops it before export. It shows the sentence, says which price line is missing and has a button to the price sheet. It doesn't add a price or reword the promise.

## Other mistakes I found in my own Cycle 6 proposals

| Proposal | What was wrong | What the corrected version does |
|---|---|---|
| Roof, first of four volumes | 14 days' notice in one place and 21 in another; one day allowed for the agency's product review; cover letter cited a 2024 job without saying which | One figure throughout, a 50-day submittal phase inside a 110-day schedule, the job named |
| Electrical, technical and price | Notice for the outage given two ways | 21 days in both places |
| Boilers | The label "How it compares" printed three times with nothing after it | An empty answer removes its label |
| Small roof | Unit price promised without a line; "no change orders" said alongside a price for extra work | States what the base price includes; the claim is narrowed |
| Renovation | A superintendent "on site at all times" with a day shift and an evening shift. The letter said a job was finished in 2024; its record ends in January 2025 | Two named superintendents, one per shift. The letter gives the right date |
| Simple quote | Clean, apart from a claim about past outages with no record behind it | Contractor confirms it with a reason |

**The renovation mistakes got past my new checker too.** I found them by reading all the corrected files from start to finish. The checker had a rule for the first one that never fired. Both are now caught, with a test for each.

## What the app checks now

It reads the finished proposal, price lines, attached files, answers, company profile, notice and any solicitation or amendment, then sorts what it finds:

1. **Two places disagree.** Blocks "ready".
2. **Missing.** Something promised or required isn't there. Blocks "ready".
3. **No record behind it.** Needs a source or the contractor's written reason.
4. **Only you can confirm.** The contractor ticks it.
5. **Could read better.** Never blocks.

Each finding shows both passages and where they came from. "It isn't a problem" requires a reason, which is kept.

The readiness steps now say only what is true: *Proposal document complete, Required files present, Your review complete, Ready for you to submit, Submission recorded, Delivery confirmed*. The app never says "compliant".

## How well it works

I planted mistakes in finished proposals and also ran unchanged ones to count false alarms. Each new set was written before the checker ran on it.

| Set | Planted mistakes caught | False alarms on clean proposals |
|---|---|---|
| 1, first run | 25 of 28 | 0 of 32 |
| 2, unseen | 14 of 24 | 0 of 26 |
| 3, unseen | 15 of 26 | 4 of 24 |
| **4, unseen, the figure to use** | **21 of 28 (75%)** | **0 of 24** |

After I added rules for what set 4 missed, it catches 27 of 28. That isn't evidence of how it does on new mistakes. **Expect it to miss about one contradiction in four.** The planted mistakes are also mine; real contractors will make others.

The Word files and packages of all eight examples were opened outside the app and checked: prices multiply and add up, names and numbers agree, every enclosed form is there. 126 checks, 0 failed.

Two planted cases in set 2 and two in set 3 turned out not to be mistakes and were left out of the count.

## Can a proposal still contain an unsupported statement?

Yes.

- A contractor can type something untrue. The app marks many claims with no record, but can't know what is true.
- A contradiction in words the rules don't recognize will pass.
- A contractor can dismiss a warning with a reason that isn't a good one.

What it won't do is make up a price, project, certification or number of its own, or change what the contractor wrote.
