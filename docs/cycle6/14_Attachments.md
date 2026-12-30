---
title: "Solicitation attachments: what works, what doesn't, and what it would take"
subtitle: "ConstructBid AI, December 30, 2026. Staging prototype only. Off in production."
---

# In short

**Yes, the staging version now does useful work on text files a contractor uploads.** It finds requirements, dates, conflicts and price lines, and gives the page for each. **No, it can't replace reading the solicitation**, and it says so on the screen.

The honest number is **70%**. I wrote a second made-up solicitation in different words after finishing the search patterns. The reader found **14 of 20** planted requirements in it, every one with the right page. Then I fixed what it had missed, including a due date. It now finds 30 of 30 and 19 of 20 in the two files, but those are no longer a fair test. **Expect it to miss something in every real file.**

# What it handles

| Document | State | Notes |
|---|---|---|
| Searchable PDF | **Works** | Page by page. Up to 400 pages, 15 MB |
| Word (.docx) | **Works** | Refers to parts, because Word files don't store page numbers |
| **Excel price schedule (.xlsx)** | **New tonight** | Reads item, description, quantity and unit. The contractor copies them into the proposal's price table in one press. **Prices are never filled in** |
| Statement of work, instructions, evaluation criteria | **Works**, if text | Sorted by type from its name and first pages |
| Amendments | **Works, with a check** | Differences from the notice wait for the contractor to say which is right. The final proposal stays locked until then |
| Several files for one job | **Works** | Each is compared with the notice. **They aren't compared with each other** |
| Wage determinations | Partly | Recognized. Rates aren't checked against the price |
| Drawings | **Not read** | Only printed text is found. The app says a person must look |
| Scanned pages | **Not read** | Named page by page. Never called read |
| Password-protected, old .doc/.xls, macros, ZIP | Refused, with the reason and what to do | |

# What it looks for

Scope, time allowed, due date, questions, site visits and registration, how to submit, page limits, forms, amendments, bonds, **insurance, damages for delay, how offers are judged, past projects asked for, people and licenses, permits, close-out, payroll and reports, security and Buy American, subcontracting rules.** The ones in bold are new tonight.

Every line shows the exact words and the page. "Conflict" means the file and the notice give different answers, such as a March 16 due date against March 10.

# Safety

| Risk | What stops it |
|---|---|
| A hostile file | Read in a separate process with no secrets, no network, and limits on memory, time and size. A zip bomb and hidden entity tricks were tried and contained |
| Text that tells the app what to do | Searched and shown, never followed |
| Another company seeing it | Every address refuses. Tested |
| Leaving ConstructBid | Never. No AI, no outside service |
| **Viruses** | **Not scanned.** The file is only given back to the company that uploaded it |

# What would make it dependable

| Step | Cost | When |
|---|---|---|
| Test on 20 real public solicitation files from before December 22, scored by a person | My time | **First.** No point adding more until we know the real number |
| Compare files with each other | A few days' work | After the test |
| Read scans on our own server with free software (Tesseract) | No fee. About $3 to $8 a month more memory (estimate). Slow: a few seconds a page | If the pilot shows scans are common |
| Paid reading of scans and tables | Roughly $1.50 for 1,000 pages for plain text, more for tables. **From memory, not checked** | Only with your approval |
| Fetch attachments from SAM.gov automatically | Build work. Files are large, and storage would grow | After the pilot asks for it |
| Virus scanning on our own server (ClamAV) | No fee. About 1 GB of memory, so $10 a month (estimate) | Before paid customers |

**My advice:** turn it on for the pilot, tell contractors it misses things, and count what they find that it didn't.
