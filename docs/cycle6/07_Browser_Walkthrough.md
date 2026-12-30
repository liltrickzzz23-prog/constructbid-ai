---
title: "Browser walkthrough: eleven contractors on live staging"
subtitle: "ConstructBid AI, December 30, 2026"
---

# What this was

A real browser (Chromium) opened the **deployed staging site** and used it as eleven made-up contractors: landing page, market check, sign-up, setup, matches, one opportunity in detail, an imported bid, and for five of them a full proposal and a recorded result, one with an amendment. The scripts did the clicking. **@@TOT@@ checks passed and none failed.** No person's judgment is in the pass counts, but I looked at the screenshots.

You didn't need to repeat anything.

# Results on the final build

| # | Contractor | Screen | Checks passed | Failed |
|---|---|---|---|---|
| 1 | New small mechanical and roofing firm | Desktop | 47 | 0 |
| 2 | Electrical | Phone | 45 | 0 |
| 3 | Experienced federal general contractor, several trades | Laptop | 48 | 0 |
| 4 | Brand new, answers "I don't know" to everything | Small phone, dark | 45 | 0 |
| 5 | Fencing, one state, almost no market | Laptop, dark | 44 | 0 |
| 6 | HVAC and plumbing | Laptop | @@R6@@ | 0 |
| 7 | Roofing | Desktop, dark | 42 | 0 |
| 8 | $150,000 bonding | Tablet | 41 | 0 |
| 9 | Three certifications | Tablet, dark | 41 | 0 |
| 10 | Subcontractor, plumbing | Phone | 41 | 0 |
| 11 | Five states, slow connection | Desktop | 41 | 0 |

All eleven ran on build `d7df695`, the final one, between 2:05 and 2:25 AM. Contractor 6's first try on it stopped because my script pressed a button the page was replacing. I corrected the script and ran it again; the app didn't change. "No certifications" is covered by 1, 2, 5, 6, 7, 8, 10 and 11.

# Every control, pressed

A second program opened every section, pressed every button that doesn't delete, pay, send or sign out, tried every menu and filter, and typed in every box. After each one it looked for errors, broken words, jumping, sections closing by themselves, lost typing, sideways scrolling and controls too small to tap. Then it reloaded, went back, and compared the numbers.

| Where | Controls | Pages | Real problems |
|---|---|---|---|
| **Live staging**, contractors 1 and 10 | 228 and 232 | 24 each | None on the fixed build |
| **Live staging**, contractor 9 | 266 | 24 | None |
| Local copy, desktop, full demo company | 337 | 26 | None |
| Local copy, tablet and phone, full demo company | 328 and 353 | 26 each | First run: the last job's buttons were hidden behind the compare bar. **Fixed.** Both run again: none |

# What the first round found

Nine real problems, all fixed. See document 06: "undefined" in empty lists, the compare bar over buttons, small calendar items, no ZIP question, "open matches" that weren't, **setup losing what was being typed**, **pressing Next twice skipping a setup step**, bars hiding the last job's buttons on tablets and phones, and **Today saying nothing was due while strong matches closed in five days**. The last one passed every automatic check. I saw it by comparing two pictures.

# What wasn't tested live

| | Why |
|---|---|
| Paid AI | Off. I made no paid call |
| Award history and recompete look-ups | The outside call was replaced with a stand-in on purpose |
| Billing and real payments | Off |
| Customer email | Off |
| Safari, Firefox and real phones | Chromium at phone sizes isn't the same as an iPhone |

# Where each picture came from

| Folder | Source |
|---|---|
| `Live staging` | **Taken from the deployed staging site** |
| `Local copy` | The same code on my test machine, with the demonstration company. Phone, tablet and desktop, light and dark |
| `Before and after` | Local copy, old build beside new |
| `Setup and four contractor types` | Local copy |
