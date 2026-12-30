# Reading real solicitation documents

*No paid text recognition or AI was used. No notice from the protected benchmark period (posted December 22, 2026 or later) was used.*

## The short answer

On real documents it hadn't seen, the reader found **about three quarters of what a careful bidder needs (74%), and 77% of the critical items**. That isn't good enough to bid from. It is a second pair of eyes for someone who also reads the document.

## What was tested

38 public documents from 33 solicitations: roofing, HVAC, electrical, generators and general construction, from federal, state, city, county, school and university buyers.

For each test I wrote down what a bidder needs, with page numbers, **before** running the reader. A date counts only if the day, the time and what it is for are all right.

| Test | Documents | Items | Old reader | Improved reader |
|---|---|---|---|---|
| Used to improve it | 5 | 38 (35 critical) | 66% | 100% (says nothing) |
| 1. First test set | 20 | 159 (131 critical) | 67% (critical 67%) | 87% (critical 88%) * |
| 2. Fresh set | 7 | 88 (80 critical) | 60% (critical 59%) | **68% (critical 70%)** |
| 3. Second fresh set | 4 | 57 (47 critical) | 61% (critical 64%) | **74% (critical 77%)** |

Two more documents were scans with almost no text.

\* Don't use this one. I hadn't tuned on these documents, but I had read them to write the answers, and the fresh sets show the figure was too kind.

**Test 2 found the worst fault so far:** the reader missed the bid due date in five of seven documents. Formal invitations put it in one long sentence ("sealed bids … will be received by … until 11:00 AM on Monday, June 30") with an address in the middle. It also gave a schedule table's issue date as the due date. I fixed both. In test 3 it got the due date right in three of four, and I then fixed the fourth.

With every fix in, tests 2 and 3 score 98% and 91%. Those documents are no longer unseen, so the honest estimate stays at about three quarters until another fresh set is run.

The full list, with what each version found, is in "7 Real document study".

## Is what it shows useful?

I judged 267 findings by hand on the first test set. Useful ones rose from 51% to 71% of what is shown first. The rest is ordinary contract wording, so it is noisier than I'd like. I haven't repeated this after the later changes, which show more findings.

## What it still misses

- Requests worded in an unusual way, or an instruction on a form ("fill in the attached sheet")
- Dates in a table whose labels and dates come out of the PDF in a different order. It now leaves these out instead of guessing
- Scanned pages. Some documents were almost all pictures; it says so and doesn't pretend to have read them
- Drawings

## It finds real mistakes in real documents

- **Raleigh, chiller replacement:** pre-bid meeting at 10:00 in one place and 9:00 in another; questions due at 3:00 and at 4:00 pm.
- **Oregon State University, parking lot:** cover page says proposals are due April 23, 2026; the top of every other page says 2025.
- **Delaware, Carvel roof:** meeting on "Wednesday, September 10, 2026". That day is a Thursday.
- **Red Clay schools, roof:** meeting on "Tuesday, March 20, 2026". That day is a Friday.
- **Newaygo County, electrical:** due "Friday, March 30, 2026". That day is a Monday.

The app now points out a weekday that doesn't match its date and says to ask the agency.

## Several documents and amendments

Upload the solicitation and its amendments and the app lines up the due date, questions deadline, site visit, time to finish, page limit and bid guarantee from each. Where they differ it asks which one controls.

- It never chooses, even when the latest amendment is obvious. It says which is latest.
- It lists the sentences in each amendment that change something.
- It says when an amendment number is missing, such as having 1 and 3 but not 2.
- A new document opens the question again.
- The proposal can't be "ready" while a question is open or an amendment is unread.

This was tested with a made-up solicitation and two amendments through to the revised export, plus automated tests. It has **not** been tested on a real solicitation with its real amendments, because none of the packages I could download had the full set.

## Limits of the test

- One person, me, wrote the answers and judged the results.
- 33 solicitations is a small number. Three quarters could be off by about ten points either way.
- Many agency sites refused the download. I didn't work around that. The refused list is with the data.
