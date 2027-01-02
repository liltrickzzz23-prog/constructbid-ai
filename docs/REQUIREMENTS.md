# ConstructBid AI requirements tracker

Sources: master assignment (Dec 22), implementation audit (Dec 24), development-cycle approval (Dec 24, 22:03 ET),
cycle 3 assignment (Dec 25, 21:23 ET). Re-audited Dec 26 against the eight conditions below.
Staging only. Production `main` (7da475e) is untouched. Branch `improve-v2`, staging branch `redesign-phase1`.

## Definition of done (a requirement is "Verified complete" only if all eight hold)
1. Implemented in code on `improve-v2`.
2. An automated test covers the behavior.
3. Checked in a real browser (headless Chrome test or staging), desktop and phone where it has a screen.
4. Company data stays isolated (tested where data is stored).
5. Works with AI unavailable (no key, budget cap, or simulated response).
6. Shows nothing misleading (no unsupported claims, no false certainty).
7. Deployed to staging without errors.
8. Limitations are written down here.

## Statuses
VC = Verified complete. IV = Implemented, verification outstanding. PI = Partially implemented.
NI = Not implemented. BX = Blocked by external dependency. DJ = Deferred with documented justification.

Test names: `v3` = tests/test_zz_v3.py, `e2e3` = tests/test_zz_e2e_v3.py (browser), `e2e` = tests/test_zz_e2e.py
(browser), `cons` = tests/test_zz_checker_consistency.py, `assess` = tests/test_assess.py,
`integ` = tests/test_integrity.py, `scroll` = tests/test_zz_browser_scroll.py, `pg` = tests/test_zz_propgen.py,
`life` = tests/test_zz_lifecycle.py (browser), `n2` = tests/test_zz_notify2.py, `resp` = tests/test_zz_responsive.py (browser),
`wf` = tests/test_zz_walkfix.py, `src` = tests/test_zz_sources.py, `pop` = tests/test_zz_populated.py (browser), `walk` = backend/scripts/staging_walk.py run on deployed staging (real Chromium, four fictional companies).

## B. Benchmark protection

| ID | P | Requirement | Before | Now | Status | Evidence | Limitations |
|---|---|---|---|---|---|---|---|
| B1 | 1 | Freeze the improved engine before Jan 11, 23:59 ET | freeze_v2.py never run, nothing scheduled | Frozen Dec 24, 22:49:30 ET at 63350a6; snapshot SHA-256 3aedc559…5d373, 43 files | VC | 90cc41b; `benchmark/verify_freeze_v2.py` prints FROZEN-OK | Git tag not created: the git proxy refused the tag push and a later attempt was blocked by a safety check. The pushed commit is the record |
| B2 | 1 | The freeze covers engine, rules, configuration, evaluation and scoring scripts, profiles, criteria, dependencies, selection rules and dedupe | Engine files only | All of `backend/app` and its data, run_v2, sample_v2, score_v2, verify, profiles, RUBRIC, HOLDOUT2, RUNBOOK, bench_export, coverage_audit, requirements.txt | VC | `FREEZE_V2.json` lists per-file hashes | Dedupe is the one in the frozen `ingest.py` and `engine.py` |
| B3 | 1 | An independently reproducible copy, not reliant on Claude | None | `engine_v2.tar.gz` and manifest committed; verify rebuilds the tar from the commit with `git show` and compares | VC | verify_freeze_v2.py | Anyone with the repo can reproduce it with Python 3 and git |
| B4 | 1 | Checks on Jan 8, Jan 10 and Jan 11 | None | Scheduled tasks for Jan 8 and Jan 10 at 13:41 ET and Jan 11 at 12:41 ET | IV | Task IDs in ENGINEERING_PROGRESS.md | Verified when they run. They follow RUNBOOK.md |
| B5 | 1 | Original benchmark results on Jan 12 | Manual | Scheduled task for Jan 12, 14:23 ET (sample.py in a temp copy, frozen original engine) | IV | RUNBOOK.md | Judging is done by hand against RUBRIC.md |
| B6 | 1 | Improved engine evaluation on Feb 2, using notices first posted Jan 12 to Feb 1 | Not defined | H2 window, export rules, judging sheet (`sample_v2.py`, seed 20270202) and scoring (`score_v2.py`); scheduled task for Feb 2, 14:23 ET | IV | HOLDOUT2.md | Needs judging after export |
| B7 | 1 | Dec 22 to Jan 11 is not treated as independent; no tuning on the holdout; leakage and gaps recorded | H1 described as independent | HOLDOUT2.md says H1 is contemporaneous for the improved engine. run_v2 reports notices per day and empty days | VC | HOLDOUT2.md; run_v2 coverage report | Staging data is the Dec 21 copy, so there are 0 notices on or after Dec 22 |
| B8 | 1 | Targets: at least 85% relevant top-5 and under 5% clearly incorrect, including contractors who get fewer than five; recall and misses reported separately | Precision only | score_v2 reports top-5 precision, clearly incorrect rate, uncertain and duplicate shares, recall over judged items, missed relevant list, profiles with no recommendations, and too few to judge (under 10) | IV | score_v2.py | Real numbers only after Feb 2 judging |
| B9 | 1 | Selection rules used by the live export match the frozen ones | Not checked | verify compares the live bench_export.py and is_construction() with the snapshot | VC | 7ddbe78 | none |

## M. Misleading information

| ID | P | Requirement | Before | Now | Status | Evidence | Limitations |
|---|---|---|---|---|---|---|---|
| M1 | 1 | Proposals and capability statements make no unsupported claims (4A) | "As a certified firm" with no certifications, "proven experience" | Evidence-only drafting from the contractor's own answers and records; claim_check marks every certification, past performance, safety record, technical commitment, schedule, staffing, bonding or price claim with no support in the company's data or the contractor's own words; AI candidates are shown beside the draft, never saved, with unsupported sentences marked | VC | `pg` (simulated AI invents a certification, past performance, an EMR and a 24-hour response: all four marked); `e2e3` | Changed this cycle: AI text was only flagged at review before; now each unsupported sentence is marked in the candidate itself. Live AI wording not measured (no paid calls) |
| M2 | 1 | The market checker uses the improved logic, with consistency tests (4B) | Frozen engine only | engine.py is the one pipeline for the app and the checker | VC | 2914681; `cons` | none |
| M3 | 1 | Recompete wording (4C) | "Often re-solicited" on one-time construction | Work-type labels: multiple-order, recurring maintenance or service, one-time construction ("finished work isn't usually competed again"), or not enough information | VC | `integ` | none |
| M4 | 1 | DSCR 120 vs 125 miles (4D) | Audit conflated them | Three solicitations: SP470327Q0006 says 120 miles of DSCR; Q0009 and Q0007 say 125 miles of Defense Supply Center Richmond. Each notice shows its own rule | VC | Staging probe Dec 25 03:34 UTC | none |
| M5 | 1 | Separate trade relevance, formal eligibility, geographic eligibility, financial feasibility, bonding, missing information and readiness (4E) | One combined verdict | Seven dimensions (assess-2) shown as a grid on each contract; missing value is missing information, never a reason you can't bid | VC | `assess`; `wf`; `e2e3`; `walk` Dec 26 | Important change Dec 26: the bonding answer was wrong in two cases found by the staging walk and was briefly not VC: amounts without "single project" or "aggregate" wording were dropped ("doesn't state a bonding requirement"), and a company copy with no text was judged without the stored notice text (NIH MACC $3M small business minimum missed). Both fixed (1325ea2, fdc8179) |
| M6 | 2 | Distance questions are not read as rules | A labor questionnaire ("within 50 miles of Watervliet?") was read as a rule | Sentences with "?" or without contractor or location words are skipped | VC | `assess` | none |

## P. Proposal workflow

| ID | P | Requirement | Before | Now | Status | Evidence | Limitations |
|---|---|---|---|---|---|---|---|
| P1 | 1 | Reachable from a pursued opportunity, Pipeline, the checklist and the Library | Classic dashboard only, no link reached it | Proposal button on pursued contracts, Pipeline column, checklist section links, Library entry; Proposals page | VC | 9b1c63c; `e2e3` starts it from the panel | none |
| P2 | 1 | Step 1: requirement review | None | Deadline in Eastern time, amendments, submission method, required sections, forms with signature flags, evaluation, qualifications, attachments, disqualifiers, what wasn't found | VC | `v3`; `e2e3` checks "Who may bid" | Reads the notice text only; attachments that aren't text aren't read |
| P3 | 1 | Step 2: workspace with sections, progress and editing | None | Sections from the solicitation plus standard sections; autosave every 25 s, Ctrl+S, leave warning, version conflict (409) | VC | `v3`, `e2e3` | none |
| P4 | 1 | Step 3: company and Library; structured past performance records, selectable; confidential records not included automatically | Projects table nothing could write to | PastPerformance records with CRUD; insert menu; confidential excluded from auto-insert and the capability statement | VC | `v3`; `e2e3` creates one in the UI and inserts it | none |
| P5 | 1 | Step 4: deterministic drafting; AI optional, budget-protected, simulated in development; no private documents sent to AI | Template with claims | Guided questions per section; notes turned into plain sentences without adding facts; AI modes off (default), simulated, or live behind the cap; Library and past performance never sent to AI | VC | `pg`; `v3`; demo run (qa/demo_proposals.py) | Live AI drafting quality not measured (no paid calls) |
| P6 | 1 | Distinguish facts, requirements, entered information, suggestions, missing information and approvals | Not distinguished | Facts tab, requirement list, [[ADD]] = missing, [[CONFIRM]] = needs approval, suggested wording marked until edited | VC | `v3` review checks | none |
| P7 | 1 | Step 5: review checklist with no compliance guarantee | None | Review lists empty required sections, markers, unsupported claims, forms, signatures, amendments, attachments and deadline, plus "does not check compliance" | VC | `v3`, `e2e3` | none |
| P8 | 1 | Step 6: Word export plus PDF or print; the downloaded file itself verified | None | Solicitation font and size, cover page for proposals, letterhead for quotes, volumes on new pages, price table, page X of Y; working draft carries labels and an open-items box; final export refused (409) while required items are open and contains no markers or guidance | VC | `v3`; `e2e3`; three demo files rendered and inspected page by page | PDF comes from the browser's print dialog, not a server-made PDF. No compliance guarantee |
| P9 | 1 | Step 7: save, resume, versions, external submission record; never overwrite contractor content; never submit or sign | None | Versions (50 kept, restore), 409 on conflict, inserts append, submission record moves the contract to Submitted; no submit or sign actions exist | VC | `v3`; `e2e3` signs out and back in and recovers the text | none |

## W. Bid preparation and pipeline

| ID | P | Requirement | Before | Now | Status | Evidence | Limitations |
|---|---|---|---|---|---|---|---|
| W1 | 1 | Task types (required, recommended, optional, verify), deadlines, states (open, done, N/A, passed), custom tasks, notes, documents, proposal section links | Ticks only | All of these on checklist items | VC | c5120f8; `v3`; `e2e3` adds a custom task | none |
| W2 | 1 | Amendment changes flagged without erasing work | Re-merge could replace | merge marks changed items with the old values; you choose to accept | VC | `v3` | none |
| W3 | 2 | Preparation-focused next action after Pursue | Generic | First open required task in list order | VC | `e2e` | none |
| W4 | 1 | Pipeline shows progress, next action, deadline, risks, values, proposal status, submission and outcome | Status columns | All shown per card | VC | `e2e3` | none |
| W5 | 1 | Full workflow through win or loss | Win had no amount or notes; Insights ignored wins set from the Pipeline | Outcome form with amount and debrief notes; Insights counts Won and Lost status and refreshes | VC | 553031f; `e2e3` records a $612K win and checks Insights | Bug found and fixed by the new browser test |

## N. Notifications (delivery off)

| ID | P | Requirement | Before | Now | Status | Evidence | Limitations |
|---|---|---|---|---|---|---|---|
| N1 | 1 | Deadline, question, site visit and document reminders with 14/7/3/1-day preferences | None | Reminder at the tightest threshold crossed; preferences in Settings | VC | `v3` | none |
| N2 | 1 | Safeguards: duplicates, stale and out-of-order updates, time zones, DST, missing and changed deadlines, cancellations, preference changes, backlog, disabled delivery, retries | None | Dedupe keys, stale guard, Eastern-time deadlines and day counts, deadline_moved and cancelled alerts, first scan sends no email, 48-hour delivery cutoff, 3 attempts, suppressed while CUSTOMER_EMAIL_MODE=off | VC | `v3`; `n2` (both DST changes, missing and stale dates, duplicates) | Live delivery not tested (email is off by instruction). Tests that start before and finish after midnight Eastern fail once (they compute today at import); rerun passes |
| N3 | 1 | Changes shown in the app, rendered examples, links verified | None | Notifications page with unread count, email preview per notification, deep link to the contract | VC | `v3` checks the link; `e2e3` loads the page at phone width | No email is sent; previews only |

## F. Field Reports

| ID | P | Requirement | Before | Now | Status | Evidence | Limitations |
|---|---|---|---|---|---|---|---|
| F1 | 1 | Projects, dates, original notes, editable structured report, draft and final, history | One-off report, no history | Projects, report date, notes kept, sections editable, draft or final (final needs work and safety), revisions (20 kept) | VC | `v3`; `e2e3` drafts, edits and finalizes | none |
| F2 | 1 | Search, filter, export, copy | None | Search text, project, status and date range; export txt and docx; copy | VC | `v3` | none |
| F3 | 1 | Never fabricate, especially safety | AI could add facts | Manual sorting uses only the notes' words; safety says "Not reported in the notes. (Silence is not a statement that conditions were safe.)"; AI mode only with a key and checked against the notes | VC | `v3`; `e2e3` | none |
| F4 | 1 | Company isolation, phone layout, manual template without AI | Not tested | Isolation test; works with no key; fits at 390 px | VC | `v3`, `e2e3` | none |

## L. Library

| ID | P | Requirement | Before | Now | Status | Evidence | Limitations |
|---|---|---|---|---|---|---|---|
| L1 | 1 | Reusable information: past performance, templates, personnel bios, safety, insurance, certifications, bonding | Snippets and documents | Adds company overview, proposal template, personnel biography types and a Past performance tab | VC | c5120f8; `e2e3` | none |
| L2 | 2 | Search and expiry | Expiry only | Search across entries and documents; expiry status everywhere a document is linked | VC | `v3` | none |
| L3 | 1 | Links to bids and proposals; past performance inserts into proposals | None | "Where this is used" note; checklist document links; proposal insert | VC | `e2e3` | none |
| L4 | 1 | Isolation; no paid processing; no AI transmission | Not tested | Company-scoped queries; nothing in the Library is sent to an AI provider | VC | `v3` isolation | none |

## R. Remaining audit items

| ID | P | Requirement | Before | Now | Status | Evidence | Limitations |
|---|---|---|---|---|---|---|---|
| R1 | 2 | Market checker hand-off into signup | Done earlier | Answers carried into the new account | VC | `scroll` (browser) | none |
| R2 | 2 | Geography and travel radius with approximate ZIP distances and verification warnings | None | ZIP-centroid straight-line distance labeled approximate; travel radius filter and check; never decisive | VC | `assess` | ZIP centroids, not driving distance |
| R3 | 2 | Calendar includes your own task deadlines | Notice dates only | Checklist due dates added | VC | 5f3adab; `e2e3` | none |
| R4 | 2 | Company editing including travel radius | Partial | max_travel_miles (0 to 3000) in Settings | VC | `v3` | none |
| R5 | 2 | Award intelligence | Done Dec 22 | Similar-size awards, largest and latest per firm | VC | b6f8513 | Federal awards only |
| R6 | 2 | Recompete descriptions and tracking, possible follow-ons | No follow-on tracking | Watched contracts show possible follow-on notices (same NAICS and office, shared words), never called confirmed | VC | 5f3adab; `integ` | Heuristic match |
| R7 | 2 | CSV import safety and attribution | Formulas kept | Formula prefixes stripped on import, escaped on export, "Imported from" file tag | VC | `v3` CSV test | none |
| R8 | 3 | Forwarded email intake | None | Not built | BX | none | Needs real sample forwarded notices and a decision on a receiving address (DNS change, not authorized) |
| R9 | 2 | Subscription and account: export, deletion request, support contact | None | JSON export, deletion request recorded for review (nothing deleted automatically), support email from config | VC | `v3` | Deletion is processed by hand |
| R10 | 3 | Two-factor sign-in | None | Not built | DJ | none | Needs an email or authenticator flow; email delivery is off and an authenticator adds setup risk before launch. Deferred until after the first paying customers |
| R11 | 2 | Phone layouts of the new pages | Not checked | Pipeline, Proposals, a proposal, Field Reports, Notifications, Library and Settings fit at 390 px | VC | `e2e3` (found and fixed header button overflow) | none |
| R12 | 2 | More filters: value, trade match, bonding, new since last visit, amended, within travel radius | None | All added | VC | 38e7b36; `e2e` | none |

## S. State and local supply

| ID | P | Requirement | Before | Now | Status | Evidence | Limitations |
|---|---|---|---|---|---|---|---|
| S1 | 2 | Research lawful sources for the listed Virginia, DC and Maryland areas | None | Findings in docs/SUPPLY_RESEARCH.md and the audit doc: channels per jurisdiction, accessible vs reusable, top 3 routes | PI | Audit doc, supply section | Terms of use for eVA, OpenGov, Bonfire and BidNet were not read in full; no agency was contacted |
| S2 | 2 | Measured volumes where permitted | None | Staging probe Dec 25 04:16 UTC. Montgomery County: 1,271 solicitations since 2019, 165 to 225 a year, of which 37 to 51 a year match construction words. DC OCP PASS: first 20,000 rows read (the probe's cap); rows are per commodity line, so they overcount solicitations | VC | backend/scripts/supply_probe.py; probe turned off afterward | DC counts after 2022 look small because of the 20,000-row cap and should not be read as volume. Keyword matching is approximate |
| S3 | 3 | Staging prototype only if reuse is explicitly permitted | None | Not built | DJ | none | Only DC (CC BY 4.0) is clearly licensed; a prototype waits for Mac's decision on whether DC is worth it |
| S4 | 1 | Do not advertise state and local coverage | n/a | Not advertised anywhere | VC | Landing claim test | none |

## E. End-to-end verification

| ID | P | Requirement | Before | Now | Status | Evidence | Limitations |
|---|---|---|---|---|---|---|---|
| E1 | 1 | The contractor flow, failure, empty and isolation cases, AI unavailable, phone and desktop, realistic data | Classic scenario | `e2e`, `e2e3`, `life`, `resp`; `v3` covers isolation, conflicts and empty states | VC | 277 tests Dec 26 (273 passed in one run plus 4 date-boundary reruns passed; see N2) | Seed data is fictional plus real pre-Dec 22 notices. 256 vs 257 on Dec 25: 257 was the count after the agency-name test was added following the tracker update; both were correct at their time |
| E2 | 1 | Deployed to staging and checked | Older build | Each commit of this cycle deployed from redesign-phase1 (Railway SUCCESS). The deployed site was walked in a real Chromium by `walk` with four fictional contractors; /api/status reports the commit and the walk compares it | VC | Walks Dec 26 04:39 to 05:24 UTC (builds 1325ea2, cadbb47, fdc8179) and the final one recorded in E3 | Runs from inside the staging container because the sandbox can't reach the staging address and Claude in Chrome wasn't connected. Screenshots of the deployed site are not exported (log only); the local browser tests produce the screenshots |

## C3. Added in cycle 3 (Dec 25 assignment)

| ID | P | Requirement | Before | Now | Status | Evidence | Limitations |
|---|---|---|---|---|---|---|---|
| B10 | 1 | Collection integrity for the benchmark windows: where notices are collected, stored, kept and retrieved; per-day collection since Dec 22 | Not measured | benchmark/READINESS.md: all daily runs succeeded; production keeps only customer-NAICS notices (about 55% of construction notices) and strips text after 14 days inactive | PI | READINESS.md; `[COLLECT]` staging logs | Needs Mac's decisions D1 (keep text 180 days, by Jan 5) and D2 (store all notices) on production. Not changed: production changes need separate approval |
| B11 | 1 | A rehearsal of both benchmark pipelines on synthetic data | None | benchmark/rehearsal/rehearse.py runs export, sampling, stand-in judging and scoring in a temp copy; the benchmark folder hash is unchanged afterward | VC | rehearsal output in READINESS.md | Found: score_v2 leaves out profiles with no items (recorded, frozen script not changed) |
| P10 | 1 | Solicitation-specific requirements with level (required, recommended, unknown, confirm, attachment) and source | Generic list | propgen.requirement_items, 19 categories, each with the notice wording it came from | VC | `pg`; demo run | Reads notice text only, not attachments |
| P11 | 1 | Guided sections with questions, guidance and notes-to-prose; practical controls (use, append, replace with confirm, discard) | Free text | Work tab with questions per section, guidance, candidate box | VC | `pg`; `e2e3`; `resp` at 320 to 1920 px | none |
| P12 | 1 | Readiness that never inflates progress, never says ready with mandatory items open, with go-to links; working-draft download kept | Percent of sections | Counts only solicitation requirements; status "ready" refused (409) while items are open; Go buttons | VC | `pg`; `v3`; demo example 1 (21 open items) | No compliance guarantee |
| P13 | 1 | Three examples built through the app: incomplete draft, complete proposal, simple quote | None | qa/demo_proposals.py drives the UI; Word and print/PDF of each rendered and checked page by page | VC | demo_log.json; files in the deliverables | Built on a local server with fictional companies; without live AI |
| W6 | 1 | Separate status model (review, pursuit, proposal, submission, outcome, checklist, eligibility), consistent across views, through refresh and logout | One status | Lifecycle phases, outcome mirrors status, reopening resets the submitted proposal to draft | VC | `life` (14 scenarios in a browser, refresh and logout) | none |
| N4 | 1 | Notifications say what changed, cover your own tasks, mark reminders for work already submitted, Eastern time with DST | Generic text | facts/diff_facts, task_due (custom tasks), superseded flag | VC | `n2`; rendered previews | Built and tested; live delivery needs email turned on (not authorized) |
| U1 | 1 | Phone, tablet, laptop and large-desktop widths with real interactions and dark mode | Spot checks | 320, 375, 390, 430, 768, 1280, 1920 px, light and dark | VC | `resp`; `walk` at 320, 375, 390, 1280, 1440 | Found and fixed: titles with no spaces widened phones by 65 to 276 px; step labels at 320 px |
| U2 | 1 | Scroll and open sections kept when AI, award history, checklist, autosave, amendment or a notification arrives | Jumped to top | keepView keeps scroll and open or closed sections | VC | `resp` (async test); `scroll`; `walk` (award history kept its place on deployed staging) | Found and fixed: the award history box closed itself after loading; opening a pursued contract froze the browser |
| E3 | 1 | Contractor walkthrough on deployed staging with four fictional accounts and the historical cases | Local only | `walk`: A Atlantic Mechanical & Construction (VA/MD/DC, HVAC, renovation, roofing, $2M), B small roofing sub, C established GC with fictional past performance, D minimal profile; cases 70 ton AC rental, NIH MACC, DSCR Building 70 (120 mi), DSCR B201 (125 mi) | VC | Railway logs `[SWALK]` Dec 26 | No AI and no government request during the walk (both answered in the browser) |
| E4 | 1 | No 502s or failed requests in normal use | 502 on every panel open without AI | /analyze returns 200 with ai_unavailable when AI isn't configured | VC | `wf`; `walk` reports 0 problems per account | Fonts from Google are blocked in the sandbox only |
| M7 | 1 | A ZIP distance never establishes eligibility; a missing value never becomes a financial determination | Implied | Mileage rules stay "confirm"; missing bonding is "add your bonding", never a blocker | VC | `walk` RULE lines PASS for all four accounts; `wf` | ZIP centroids, straight line |
| M8 | 1 | Every bonding requirement in the notice is read, including amounts without "single" or "aggregate" and bid/performance bond mentions | Some dropped | See M5 | VC | `wf`; `walk` | Wording outside the patterns can still be missed; the panel says to confirm with the surety |

## C4. Added in cycle 4 (Dec 28, 16:55 ET product-quality assignment)

| ID | P | Requirement | Before | Now | Status | Evidence | Limitations |
|---|---|---|---|---|---|---|---|
| Q1 | 1 | Source labels: official, award, imported, entered, profile, confirmed, calculated, AI, missing, confirm. An import never inherits an official label | One “Verified” label for any field | app/sources.py is the single definition; every check, card, panel, requirement, calendar entry, alert and CSV export uses it; comparisons say what they compared | VC | `src`; `pop`; `walk` founder labels line | Records matched by solicitation number only. A different number for the same job isn't matched |
| Q2 | 1 | An import that matches an official notice keeps both values and shows differences | Not done | official_matches, use/restore per field, previous value kept | VC | `src`; not shown in the demo company because adding notices to staging could touch benchmark data | Needs the official notice stored in ConstructBid |
| Q3 | 1 | Requested font, size and margins everywhere, exceptions only when stated | Table 1 point small, headers 8.5 | app/docfmt.py; Word export sets all text, tables, headers and footers | VC | `src`; demo files checked with check_docx and page by page | The app can't see formatting rules that are only in attachments |
| Q4 | 1 | Honest PDF: substitutions disclosed, finished file checked | Claimed the solicitation's font | Print view and Export step say to use Word's Save as PDF; Check a finished file reads fonts, embedding, sizes, pages | VC | `src`; demo print PDF reports LiberationSerif substituted | No Times New Roman PDF was produced here: the font isn't licensed for this environment |
| Q5 | 1 | Submission package: true status per document, ZIP and contents list | Forms ticked ready were called included | app/package.py, Package step, package.zip, one file or one per volume | VC | `src`; `pop`; `walk` | Documents named only in attachments must be added by hand |
| Q6 | 1 | Prose reads like a contractor wrote it; schedule, lead time, crew, price and scope agree | “We will” on every line; 4-week lead time ignored | compose/steps in propgen, app/consistency.py with confirm-or-fix items | VC | `src`; `pg`; demo examples | Rules, not judgment: unusual phrasing in notes can still read roughly |
| Q7 | 1 | Past performance ranked by similarity; confidential never added automatically | Unranked list | rank_pp with reasons and cautions | VC | `src` | Keyword based |
| Q8 | 1 | Less repeated entry | Draft each section one by one | Draft all empty sections; amendments answered once; company answers reused | VC | `src`; qa/demo_proposals.py effort.json | Time figures are an estimate, not a user study |
| Q9 | 1 | Setup covers trades, services, states, ZIP, travel, role, size, bonding, small business, certifications, with don't know and not applicable | 5 basic steps | Searchable trades, one reason per question, answers saved per step, unknown answers stored | VC | `src`; `scroll`; qa/screens.py for four contractor types | none |
| Q10 | 1 | A short starting list; uncertain matches labeled and filtered, never hidden | 186 “worth reviewing” for a minimal profile | app/focus.py after the engine; at most 10; Less certain filter | VC | `src`; `pop`; `walk` starting list lines | General rules, not measured against judged samples yet |
| Q11 | 1 | Phone layout with full data | Tested with nearly empty accounts | Compact header, collapsed filters, readiness summary, clamped titles | VC | `pop`; qa/screens.py 0 problems at 7 widths, light and dark | none |
| Q12 | 1 | Each notification says what, which contract, why, when and what next | Headline and body | notify.explain, tabs, mark one read, email preview | VC | `src`; `n2`; `pop`; `walk` | Email delivery stays off |
| Q13 | 1 | Test runs can't fail by crossing midnight or by reaching real sites | 4 failures on Dec 26 | tests/conftest.py: one clock from noon Eastern for tests, servers and pages; no background lookups | VC | clean full run | none |
| Q14 | 1 | Founder walkthrough company, fictional and isolated | None | scripts/founder_demo.py, third button on the preview page, banner | VC | `src`; `walk` | Built once and left alone by later deploys since Dec 29 (was rebuilt on every staging deploy), which resets changes made in it |

## Backlog recorded Dec 29, before Development Cycle 4 (B1 and B2 are now done: see V5 and V6 below)

Neither is a data-integrity emergency: today a document marked "sent separately" still shows under "Left to do outside
ConstructBid", and the schedule check still asks for an explanation.

| ID | P | Requirement | Today | Wanted | Accept when | Status |
|---|---|---|---|---|---|---|
| B1 | 1 | Keep planned external delivery apart from confirmed external delivery | app/package.py treats "sent separately" as settled as soon as it is chosen, so a note that a bond will be couriered can count toward a complete package | Two states: "Will be sent separately" (open, with method, who, by when) and "Sent, confirmed" (date, method, tracking or receipt reference, who confirmed). Only the second settles the item | A planned courier never raises package readiness or removes the item from what's left; the contents list words the two differently; existing "separate" records become planned, not confirmed; changing back to planned reopens the item | Not started |
| B2 | 1 | Flag schedule dependencies where lead time runs from an approval | app/consistency.py compares an estimated arrival day with the first phase that needs the material, but never says when approval is required | Show the latest approval day that still protects the phase, what must be submitted before it, and what is still unknown | Example: roof installation starts day 36, material takes four weeks after approval. The check says approval is needed by about day 8, asks when submittals go in and how long review takes, and says the date is uncertain until the review time is known. Nothing is assumed about the agency's review time | Not started |

## D4. Development Cycle 4 (Dec 29, 2026 assignment: reliability, contractor experience, commercial readiness)

Naming: the Dec 28 work above is headed "C4". This assignment, sent Dec 29, is titled "Development Cycle 4". Its rows are V1 to V26.
Evidence: `cy5-*` are tests/test_zz_cycle5_*.py; `att` is tests/test_zz_attachments.py; `acc` is scripts/accept_walk.py on deployed staging; `scr` is qa/screens.py.

| ID | P | Requirement | Before | Now | Status | Evidence | Limitations |
|---|---|---|---|---|---|---|---|
| V1 | 1 | One event model for every date, with source words, time, zone, mandatory, confirmed or not, revision | Agenda dropped times; .ics made all-day events | app/events.py feeds the panel, agenda, notifications and .ics. No zone: the time stays in the title and the event is all-day with a note | VC | `cy5-events`; `acc` with the icalendar parser | Not opened in Outlook, Google or Apple Calendar |
| V2 | 1 | Time zones, daylight saving, noon and midnight, year ends, cancelled and amended events, stable IDs | Partly | Covered, IDs don't change between exports, cancelled dates export as cancelled | VC | `cy5-events` | Same |
| V3 | 1 | The app says exactly what changed in a solicitation, reopens only what it affects and locks final files on the server | A general warning; final files still downloaded | app/revisions.py compares aspects; 409 until each change is handled; drafts always work; outside submissions can still be recorded | VC | `cy5-changes`; `acc` contractor 6 | Reads the notice and what the contractor enters, not SAM.gov attachments |
| V4 | 1 | The format checker judges only the contractor's document | Flagged ConstructBid's own notes | Checks the final file's parts separately and says what needs a person | VC | `src` | Page count is only certain in Word |
| V5 | 1 | Planned outside delivery isn't confirmed delivery (was B1) | One state | Planned needs how, who, when; only confirmed settles it | VC | `cy5-changes`; scenario 3 | none |
| V6 | 1 | Schedule shows the latest approval date for long-lead material (was B2) | No | Yes, and demolition doesn't wait for new material | VC | `pg` | Uses the days the contractor gives |
| V7 | 1 | No broken sentences or unexplained scores | "Confirm Bonding required: the description asks for bid first"; scores of 100 | Rewritten; scripts/wording_scan.py read 1,722 distinct sentences from 1,500 notices for 4 profiles | VC | `cy5-panel`; scan | Rules, not a human editor |
| V8 | 1 | Opening a contract answers eight questions, next step first, with section navigation and place kept | Long page | Decision block, seven sections, scroll and typing kept | VC | `cy5-panel`; `acc` | none |
| V9 | 1 | Official values never replaced by the contractor's; questions ready to send | Partly | Correct a detail or record an amendment; both values kept; copyable questions | VC | `src`; `acc` | none |
| V10 | 1 | Proposal requirements link to where they are answered, with levels and page references | List | Linked, five levels, compliance section, evaluated items get their own section | VC | `pg`; four scenarios | Attachment-only requirements need the attachment |
| V11 | 1 | Four fictional proposals finished to final files and opened | One | Simple quote, technical and price, multi-volume, amended | VC | qa/four_scenarios.py | Answers were scripted |
| V12 | 1 | UEI and CAGE can be given in the proposal and are saved to the profile; schools and cities aren't asked | No place; a new contractor could never finish | Questions added | VC | `cy5-accept`; `acc` | A value is checked for length only |
| V13 | 2 | Today, Opportunities, Pipeline and Proposals redesigned | See screenshots | Done | VC | `scr`; before and after set | No contractor has been watched using them |
| V14 | 1 | No clipping or sideways scroll from 320 to 1920 px in light and dark | 320 px overflow in two places | 0 problems at 9 widths, both modes, 26 screens | VC | `scr` | Headless Chromium, not real phones or Safari |
| V15 | 1 | Unknown answers stay unknown; an incomplete profile gets a short list and the one most useful question | Partly | Done, whole list one click away | VC | `acc` contractor 4 | none |
| V16 | 1 | Market check answers carry into sign-up | Refresh after sign-up went back to the market check | Fixed | VC | `cy5-accept`; `acc` | none |
| V17 | 1 | Attachment prototype: PDF and Word, on our server, page references, conflicts settled by a person | None | app/attach.py, staging flag only | VC (prototype) | `att` 15 tests; `acc` contractor 3 | No scans, drawings or spreadsheets. Not on production |
| V18 | 1 | Nothing written is lost | Lost on failed saves, refreshes and background redraws | Local backup, atomic versions, saves in order, chosen files kept | VC | `cy5-safety`; `cy5-accept` | The backup lives in one browser |
| V19 | 1 | Double clicks and repeats make one record | Two proposals possible | One | VC | `cy5-safety` | none |
| V20 | 1 | Other companies' work can't be opened by ID | Held | Checked again across 20 calls | VC | `cy5-safety` | Not an outside penetration test |
| V21 | 1 | Matching and the daily import don't stop the site | One sign-up or the import froze every visitor | Run off the main loop, one match per company at a time | VC on staging | `cy5-accept` | **Production still has the old behavior** until this branch is approved |
| V22 | 1 | Faster list and market check | 3.7 MB list; market check timed out at 90 s with three visitors | 201 KB; 1 to 10 s | VC | qa/perf.py; `acc` | Measured with 3 at a time, not 100 |
| V23 | 1 | Supply by profile with what-ifs | Median only | docs/SUPPLY_CYCLE4.md | VC | staging run | Recompetes measured for 7 of 22; values understated |
| V24 | 1 | Remaining state and local research | 11 areas open | docs/SUPPLY_RESEARCH.md update | Partial | public pages | Prince William, Alexandria, HRSD, two housing authorities and several terms pages not read |
| V25 | 1 | Six fictional contractors walk the deployed site | None | scripts/accept_walk.py: 267 checks, 0 failed (Dec 29, 09:58 UTC) | VC | `acc` | AI, award history, email and billing were not exercised |
| V26 | 1 | A failed look-up doesn't take the page down | Notifications page could fail | Shows what it has | VC | `cy5-accept` | none |

## Development Cycle 5 (assignment of Dec 29, 2026, 15:21 ET)

| ID | Pr | Requirement | Before | Now | Status | Evidence | Limits |
|---|---|---|---|---|---|---|---|
| W1 | 1 | Isolated production hotfix for the import and sign-up freeze | Fix only on improve-v2 | Branch hotfix-import-freeze, c2bd618, 3 files | Ready, **awaiting Mac's approval** | 94 tests; load tests on a test machine and on Railway | Not deployed. Imports are slower while the site is very busy |
| W2 | 1 | Production-representative load test, before and after | None | 10 situations, 75,000 to 150,000 notices | VC | docs/cycle5/05 | 150,000 only on the test machine |
| W3 | 1 | One document-status model for every statement | Three places disagreed | package.py decides, everything reads it | VC | integrity tests, about 2,560 combinations; regenerated packages | none |
| W4 | 1 | Six separate stages, submission never called ready while something is outstanding | One flag | Done, in the app and the ZIP | VC | `integrity`; package 3 | none |
| W5 | 1 | Eligibility says who stated what | "Confirmed in SAM.gov" without a check | Seven states, dated look-ups only | VC | 7 cases | Live SAM.gov look-up not exercised |
| W6 | 1 | Every generated claim has a source and a condition | None | docs/PROPOSAL_CLAIMS.md; sentences traced in finished files | VC | `integrity` | Can't tell if a contractor's own statement is true |
| W7 | 1 | Quality review as a contracting officer, four packages in Word, PDF and ZIP | Not done | Done; 11 wording and layout fixes | VC | qa/check_packages.py; docs/cycle5/10 | No real contracting officer has read them |
| W8 | 1 | Federal supply with complete text | 62% of descriptions cut | 9,403 notices, complete | VC | docs/cycle5/11 | Attachments not read |
| W9 | 1 | 54 regional companies and variations | None | 54 done, variations for 31 | Partial | docs/cycle5/11 | Time limit reached for 23 variations |
| W10 | 2 | Recompetes for the other 15 profiles | 7 of 22 | See docs/cycle5/11 | VC | staging run | "+" means a page limit was reached |
| W11 | 1 | Pricing and competitors from official pages | None | Seven price points, ten products | VC | docs/cycle5/17 | Two vendors' pages conflict, two don't publish |
| W12 | 1 | DC data on staging, off in production | Research | app/dcsource.py, own table and run log, credited | VC on staging | `dc` 15 tests; live run Dec 29 | About 1 open-to-all job a month |
| W13 | 1 | Permission drafts, none sent | None | Seven drafts | VC | docs/cycle5/16 | Three have no published email address |
| W14 | 2 | Remaining buyer research and ranked roadmap | 6 areas open | Done | VC | docs/cycle5/15 | Portal terms not read in full |
| W15 | 1 | US hosting proposal and runbook | None | Done, nothing moved | VC | docs/cycle5/18 | Virginia speed is an estimate |
| W16 | 1 | Contractor pilot kit | None | 12 items and a tracker | VC | docs/cycle5/19 | Nobody contacted. Legal pages not reviewed |
| W17 | 1 | Full release assessment and rehearsal | Partial | 56 checks, 0 failed, on made-up accounts | VC | qa/release_rehearsal.py; docs/cycle5/20 | Not rehearsed on a production backup |
| W18 | 1 | Nothing costly or outward switches itself on at release | Four features did | All off unless set | VC | rehearsal; `walkfix` | none |
| W19 | 1 | AI switched off is an answer, not an error | 429 and 500 | Plain reading, plain message | VC | `walkfix` | none |
| W20 | 1 | Password guessing is limited | No limit | 8 tries in 15 minutes a connection, 30 an address | VC on staging | `login_limit` | **Production has no limit.** In memory only |
| W21 | 1 | Two opportunities can't share a number | 8 characters | 16 | VC on staging | rehearsal | Production still has 8 |
| W22 | 2 | Calendar limits and schedules with no slack are raised | Missed | Done | VC | `quality` | Common wording only |
| W23 | 1 | Archived notices and the benchmark | Unknown | 3 of the 122 fall in the first window, none in the second | VC | counts only | See ENGINEERING_PROGRESS |

## Development Cycle 6 (assignment of Dec 29, 2026, 23:43 ET)

| ID | Pr | Requirement | Before | Now | Status | Evidence | Limits |
|---|---|---|---|---|---|---|---|
| X1 | 1 | Release exactly c2bd618 after every condition passes (W1) | Awaiting approval | Approved. Preflight passed except the Dec 30 backup, due 4:51 AM ET. Scheduled 5:08 AM ET | **Pending** | scripts/release_watch.py; docs/cycle6/02 | First import after release, 24 h and 72 h still to come |
| X2 | 1 | Second hotfix: sign-in protection, longer numbers | On staging only | Two branches off c2bd618: hotfix-opportunity-ids 17067fb, hotfix-signin-limit 6e1d01c | Ready, **awaiting Mac's approval** | 97, 109, 112 tests; upgrade and rollback on Postgres | Not deployed |
| X3 | 1 | Paid AI verified read-only | Assumed | On in production for 3 features, no limit or record; off on staging | VC, decision open | code read; 7 days of logs | Spend before Dec 23 unknown here |
| X4 | 1 | Defensive security review | Partial | 13 findings ranked, 9 fixed on staging | VC on staging | tests/test_zz_security.py; docs/cycle6/05 | No outside tester |
| X5 | 1 | Ten-contractor browser audit of deployed staging | Six contractors, scripted path | 11 contractors plus a program that presses every control | VC | scripts/accept_walk.py, scripts/ui_audit.py | AI, award look-ups, email, billing not exercised |
| X6 | 1 | Supply for all 54, all variations | 31 of 54 | 54 of 54, ranked table | VC | docs/cycle6/10 | Historical estimates. Closes W9 |
| X7 | 1 | Proposals more persuasive, never invented | Plain | Condition by condition plans, reasons, risks, comparisons, advice, contradictions caught | VC | tests/test_zz_cycle6_proposals.py; 8 examples | No evaluator has read them |
| X8 | 1 | Attachments prototype | PDF, Word | Excel schedules, 14 more patterns; 14 of 20 on an unseen file before fixes | VC (prototype) | qa/attachment_recall.py | No scans or drawings |
| X9 | 1 | Onboarding measured and improved | Not measured | Actions and times by step; ZIP asked after the market check | VC | docs/cycle6/15 | Times for a person are estimates |
| X10 | 1 | Attorney briefing | Drafts only | docs/cycle6/16 | VC | | Nobody contacted |
| X11 | 1 | Permission drafts corrected | Unsupported statements | Three rewritten, eVA on hold | VC | docs/cycle6/17 | Not sent |
| X12 | 1 | Pilot site, backup rehearsal and Virginia plans | Partial | docs/cycle6/18, 19, 20 | VC (plans) | | Nothing created |
| X13 | 1 | Pilot package | Kit | docs/cycle6/21 | VC | | Nobody contacted |
| X14 | 2 | Competitors with GovWin | Not covered | docs/cycle6/22 | VC | public pages | Products not seen from inside |
| X15 | 1 | Benchmark integrity | Protected | 12 checks | VC | docs/cycle6/23 | Two runs still to come |
| X16 | 1 | Exact library versions | Newest at each build | Pinned | VC on staging | requirements.txt | Production still takes the newest |
| X18 | 2 | Email forwarding designed and tested on made-up emails | Prototype | 10 emails, 31 planted details; earlier of two dates used, cancelled marked, digests refused | VC (prototype), **deferred** | qa/email_samples.py; tests/test_zz_intake.py; docs/cycle6/09 | No real emails, no address, off |
| X17 | 1 | Defects found by the audit are fixed | Nine: "undefined" in empty lists, bars over buttons, tiny calendar items, ZIP never asked, typing lost in setup, a skipped step, closing jobs not announced, wrong wording | Fixed | VC | live staging walk on d7df695: 485 checks, 0 failed; docs/cycle6/06 | Bar fix for phones checked on a local copy |

## Development Cycle 7 (assignment of Dec 30, 2026, 02:30 ET)

| ID | Pr | Requirement | Before | Now | Status | Evidence | Limits |
|---|---|---|---|---|---|---|---|
| Y1 | 1 | Paid AI off in production | On, no limit | ANTHROPIC_API_KEY removed 2:33 AM ET; 22 variables; AI answers "not configured" | VC | docs/cycle7/02; release_watch post | Key still exists in Mac's Anthropic account |
| Y2 | 1 | Freeze fix c2bd618 released under the original conditions (X1) | Pending | Released Dec 30 5:00 AM ET (b1880261). Before: 11 of 11. After: 26 of 26 | Live, first real import passed Dec 30 11:01 AM ET. **24 h and 72 h checks pending** | docs/cycle7/02 | First import, 24 h and 72 h checks |
| Y3 | 1 | Second hotfix, combined so B can't remove A (X2) | Two sibling branches | hotfix-2-combined ee6b185, 112 tests | **Awaiting approval and the 72 h condition** | docs/cycle7/02; diff in the package | Not deployed |
| Y4 | 1 | Production hardening package | None | hardening-1 d21a240: sessions, sign-ups, uploads, passwords, headers, /docs, pinned versions; 129 tests | Ready, **awaiting approval** | docs/cycle7/06 | Not deployed |
| Y5 | 1 | Roofing inconsistency explained and prevented | Missed by app and by me | Promise is compared with price lines, blocked until fixed | VC on staging | docs/cycle7/07; tests/test_zz_cycle7_consistency.py | |
| Y6 | 1 | Consistency review, five kinds, sources, fix, reason | Partial | 21 of 28 unseen mistakes, 0 of 24 false alarms | VC on staging, **misses about 1 in 4** | qa/consistency_eval.py | Mistakes were planted by me |
| Y7 | 1 | Real solicitations, answers written first, dev apart from unseen | None | 38 documents, 33 solicitations. Unseen: 74% of items, 77% of critical | Evaluated. **Not accurate enough to rely on** | docs/cycle7/10; c7 dataset | Small sample, one judge |
| Y8 | 1 | Several documents and amendments compared | One at a time | Six points lined up, contractor chooses, amendments block until read | VC on made-up documents | app/docset.py; tests/test_zz_cycle7_documents.py | **No real solicitation with its real amendments tested** |
| Y9 | 1 | Fewer questions per proposal | 10 to 51 shown | 5 to 14 first time, 3 to 12 next time | VC on staging | app/inputs.py; docs/cycle7/12 | Price lines, files and confirmations unchanged; not timed with a person |
| Y10 | 1 | Connections tested for real on staging | Stubbed | Award history, recompetes, SAM.gov links, calendar, exports, sessions | VC | scripts/live_checks.py; docs/cycle7/14 | Calendar apps, real phones, keyed SAM.gov look-ups |
| Y11 | 1 | Affordable legal routes | General | Five ranked, entity questions listed | VC | docs/cycle7/15 | Nobody contacted |
| Y12 | 1 | Montgomery County inquiry and four-way data rights table | Draft | Exact text and official form | VC, **not sent** | docs/cycle7/15 | |
| Y13 | 1 | 25 companies, top ten, first five, drafts | None | Done from public records | VC | docs/cycle7/16, 18 | Nobody contacted |
| Y14 | 1 | Editable financial model and pricing test | None | xlsx, 15,316 formulas | VC | docs/cycle7/19 | Churn, support and cost to win are guesses |
| Y15 | 1 | Pilot copy can be set up quickly | Plan only | PILOT_MODE refuses unsafe settings; pilot_admin adds, lists, resets, deletes | VC locally | app/pilot.py; tests/test_zz_cycle7_pilot.py | Nothing created |
| Y16 | 1 | Minimum pilot product classified | None | Five classes, three obstacles, price recommendation | VC | docs/cycle7/20 | |
| Y17 | 2 | Saved recompete list showed contracts that had ended | Wrong for up to 7 days | Dropped, days recounted | VC on staging | live_checks | On staging only |

## Development Cycle 8 (assignment of Jan 1, 2027, 10:39 ET)
Statuses as above. "VC on staging" means verified on staging only; production is unchanged at c2bd618.

| ID | Requirement | Result | Evidence | Status | Left |
|---|---|---|---|---|---|
| Z1 | Missed 24-hour check done and explained | Done late, Jan 1. 0 lost, changed or duplicated | docs/cycle8/02; release_watch | VC | New-session tasks failed Dec 31 (access denied); cause not visible |
| Z2 | Package A (17067fb) | **Live Jan 2, 12:39 PM ET.** 72-hour check passed; 22 of 22 after release | docs/cycle8/02 | VC in production | |
| Z3 | Combined hotfix (ee6b185) | Not released | 112 tests; rehearsal | Scheduled | 24 hours after A and an import |
| Z4 | Hardening (d21a240) and new sign-in secret | Not released | 129 tests; rehearsal 139 of 139 | Scheduled | 24 hours after the combined fix; Mac's password confirmation |
| Z5 | Roofing record corrected | Wet insulation, not decking; permanent test | test_zz_cycle8_checker; docs/cycle7/07 | VC | |
| Z6 | Checker measured on new contradictions | First runs 13 of 36 and 6 of 33; 0 of 60 false | docs/cycle8/03 | Evaluated. **Not enough on its own** | Side-by-side review added |
| Z7 | Conflicting solicitation needs evidence to clear | Written answer, amendment or the stricter value | docs/cycle8/03 | VC on staging | |
| Z8 | Reader on new documents | 16 of 30 found. Critical 93 of 119 first run | qa/reader_eval; docs/cycle8/04 | Partial | 14 documents short; same author wrote the key |
| Z9 | Dates labeled correctly | 39 of 71 first run; repaired | qa/reader_eval | Partial | Not yet proven on new documents |
| Z10 | Real amendments | Six packages. Changes 13 of 33, then 32 of 33 | qa/amendment_packages | VC on staging | No federal amendment tested |
| Z11 | Contractor demonstration | 30 of 30 checks, desktop and phone; recording | qa/contractor_demo | VC | No contractor has seen it |
| Z12 | Journey defects | Ten fixed | docs/cycle8/09 | VC on staging | Needs a real person |
| Z13 | Public pages without a price | Staging and branch website-pilot-copy | docs/cycle8/06 | Awaiting Mac's review | Testimonials |
| Z14 | Help in Hampton Roads | Five options, email and phone script | docs/cycle8/07 | VC | Nobody contacted |
| Z15 | Prospects rechecked, drafts rewritten | Five plus five local | docs/cycle8/08 | VC | Some sites not opened |
| Z16 | Financial model v2 | 0 errors; recomputed separately | 19_Financial_Model.xlsx | VC | Assumptions untested |
| Z17 | Strategy, tracker, pilot checklist | Written | docs/cycle8/11, 18 | VC | |
| Z18 | SAM.gov and AI key steps | Written from official pages | docs/cycle8/12 | VC | Mac does them |
| Z19 | Operations table with real last runs | Written | docs/cycle8/02 | VC | |
| Z20 | Government data kept on hold | Nothing sent or switched on | docs/cycle8/10 | VC | |

## Counts, Jan 1 (Development Cycle 8)
- Total requirements: 187 (167 earlier plus Z1 to Z20). Verified complete: 168 (Z2 released Jan 2; 153 earlier plus Z1, Z5, Z7, Z10 to Z12, Z14 to Z20, and Y2, whose checks are now done). Scheduled: 2 (Z3, Z4; Z3 finishes Y3, Z4 carries out Y4).
  Awaiting Mac: 1 (Z13). Approved and waiting for their release: 2 (Y3, Y4). Evaluated or partial: 7 (Z6, Z8, Z9, S1, B10, Y7, Y8). Verification outstanding: 4 (B4, B5, B6, B8). Blocked: 1 (R8). Deferred: 2 (R10, S3).

## Counts, Dec 30 (Development Cycle 7)
- Total requirements: 167 (152 earlier plus Y1 to Y17, with Y2 the same as X1 and Y3 the same as X2). Verified complete: 153. Live, checks still running: 1 (Y2).
  Awaiting approval: 2 (Y3, Y4). Partially implemented: 4 (S1, B10, Y7, Y8). Verification outstanding: 4 (B4, B5, B6, B8 benchmark runs). Blocked: 1 (R8). Deferred: 2 (R10, S3).

## Counts, Dec 30 (Development Cycle 6)
- Total requirements: 152 (135 earlier plus X1 to X18, with W1 and X1 counted once). Verified complete: 141 (124 earlier, W9, X3 to X18). Pending: 1 (X1).
  Awaiting approval: 1 (X2). Verification outstanding: 4 (B4, B5, B6, B8 benchmark runs). Partially implemented: 2 (S1, B10). Blocked: 1 (R8). Deferred: 2 (R10, S3).

## Counts, Dec 29 (after Development Cycle 5)
- Total requirements: 135 (112 earlier plus W1 to W23). Verified complete: 124. Awaiting approval: 1 (W1). Verification outstanding: 4 (B4, B5, B6, B8
  benchmark runs). Partially implemented: 3 (S1, B10, W9). Blocked: 1 (R8). Deferred: 2 (R10, S3). Not implemented: 0. V24 is completed by W14.

## Counts, Dec 29 (after Development Cycle 4)
- Total requirements: 112 (86 earlier plus V1 to V26). B1 and B2 of the Dec 29 backlog are V5 and V6, not counted twice.
- Verified complete: 102 (77 earlier plus 25). Verification outstanding: 4 (B4, B5, B6, B8 benchmark runs). Partially implemented: 3 (S1, B10, V24).
  Blocked: 1 (R8). Deferred: 2 (R10, S3). Not implemented: 0.

## Counts, Dec 28
- Total requirements: 86 (72 earlier plus 14 new in C4). Verified complete: 77. Verification outstanding: 4 (B4, B5, B6, B8).
  Partially implemented: 2 (S1, B10). Blocked by external dependency: 1 (R8). Deferred: 2 (R10, S3). Not implemented: 0.

## Counts, Dec 26 (re-audited against the eight conditions, counted from the tables above)
- Total requirements: 72 (58 earlier plus 14 new in C3; no ID was removed or renumbered).
- Verified complete: 63. Implemented, verification outstanding: 4 (B4, B5, B6, B8: they complete when the scheduled
  benchmark tasks run). Partially implemented: 2 (S1, B10). Blocked by external dependency: 1 (R8).
  Deferred with documented justification: 2 (R10, S3). Not implemented: 0.
- Re-audit changes: E2 moved from IV to VC (deployed staging walked in a browser). M5 was found wrong on deployed
  staging (two bonding cases) and was not VC until fdc8179; details in its row. M1, P5, P8, N2 and E1 were rewritten for
  this cycle's code and re-verified. No other status changed: each VC row was checked for a test, a browser check,
  isolation where data is stored, AI-off behavior, nothing misleading, a staging deploy and written limitations.
- Dec 25 said 256 tests; a 257th (agency names) was added after that tracker update. Today: 277 tests.
