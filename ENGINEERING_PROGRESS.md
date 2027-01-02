# ConstructBid AI: engineering progress

Persistent log for the Dec 22 improvement assignment (Mac's walkthrough). Update at each milestone so work can resume
without repeating investigations.

## Baselines (do not change)
- Production: `main` at c2bd618 since Dec 30, 2026 (freeze fix on top of 7da475e).
- Release candidate 1: branch `release-candidate-1` at be12212 (frozen, recoverable).
- Staging deploys branch `redesign-phase1`. Improvement work happens on `improve-v2` and is pushed to `redesign-phase1`
  to deploy staging. RC1 stays untouched.
- Staging database reset is OFF (`RESET_PREVIEW_DB=0`) so Mac's preview account survives deploys. Staging data is the
  production copy of Dec 21 19:52 UTC; background jobs are disabled there, so no Dec 22+ notices enter staging.

## Frozen accuracy benchmark (holdout Dec 22 to Jan 11, results Jan 12)
- Frozen logic commit: 8ef5db6 (see `benchmark/FREEZE.md`).
- File hashes checked by `benchmark/run.py` (refuses to score if changed):
  recommend.py c1c14f5662f37174, trades.py 356cc69d651a7a15, geo.py eb2dc44b5fb671f8, ingest.py 4789373c9fddd742.
- Rule for this work: those four files are not edited. Matching improvements live in a separate layer
  (`app/assess.py`) applied after the frozen recommendation, so the benchmark keeps scoring the frozen engine.
- Development data: only notices first posted before Dec 22 (staging copy, fixtures, earlier judged samples).
  Nothing from the holdout window is looked at while developing.
- Improved engine evaluation: a second untouched holdout (notices first posted Jan 12 to Feb 1, 2027), same rubric
  and blind judging, with the improved layer's code hash recorded before Jan 12. See `benchmark/HOLDOUT2.md`.

## Status
See sections below; newest first.

## Dec 30, cycle 7: paid AI off, freeze fix, proposal consistency, real documents, pilot copy

Assignment of Dec 30, 02:30 ET. Documents: `docs/cycle7/`. IDs Y1 to Y17. Frozen files not edited; FROZEN-OK before the last push.
- **Production (Y1, Y2):** AI key removed as deployment fc7bf37b (7da475e). **Never roll back to 5115efc8 or older: AI is on there.** c2bd618 released Dec 30 10:00:53 UTC by fast-forwarding main (deployment b1880261); pre 11 of 11, post 26 of 26. First import 16:01:04 UTC passed: 72,709 rows, 30 s, slowest page 745 ms, 0 failed. `release_watch` counts suppressed_off rows as email; use RELEASE_WATCH=emails to tell them apart. JWT_SECRET in production is 21 bytes. Roll back only to fc7bf37b. Pushing main also rebuilds backup-nightly and backup-restore-test.
- **Second hotfix (Y3):** A and B are siblings; B alone removes A. Use `hotfix-2-combined` ee6b185 after A.
- **Hardening (Y4):** branch `hardening-1` d21a240 on top of ee6b185. HARDEN_*=0 switches each part off.
- **Consistency (Y5, Y6):** `crosscheck.review()`; kinds in KINDS; `acks.reasons` needed for contradictions. Planted sets in `qa/consistency_cases.py`; all four have now been tuned on, write a fifth before quoting a new number.
- **Attachment reader (Y7):** `attach.received_until`, `schedule_block`, `wrong_weekday`, MORE. Every document collected so far has been tuned on. Collect fresh ones with `scripts/real_docs.py` (REAL_DOCS=1) before quoting a new number, and write the answers first.
- **Documents compared (Y8):** `app/docset.py`; decisions in OppDocument.detail.controls.
- **Questions (Y9):** `app/inputs.py` classes need, extra, saved, elsewhere.
- **Staging flags:** LIVE_CHECKS=1 runs `scripts/live_checks.py` (real USAspending and SAM.gov, no paid call).
- **Pilot (Y15):** `app/pilot.py`, `scripts/pilot_admin.py`.
- **Open production fault:** every platform SAM.gov key is refused as invalid. Mac must make a new one.

## Dec 30, cycle 6: production release of the freeze fix, security, proposals, supply, pilot preparation

Assignment of Dec 29, 23:43 ET. Documents: `docs/cycle6/`. IDs X1 to X17. Frozen files not edited; FROZEN-OK before each push.
- **Release (X1):** `scripts/release_watch.py` (staging flag RELEASE_WATCH=pre|post|import, RELEASE_WATCH_PROFILE=1) reads production read-only, signs in only as co-verify-a, and
  compares before and after. `pre` passed 11 of 11 on Dec 30 05:12 UTC. The release itself waits for the 09:51 UTC restore test. Rollback: redeploy 5115efc8 (7da475e).
  The hotfix has no pinned libraries, so its build takes the newest. Its tests and the Postgres rehearsal were rerun on the versions staging built with on Dec 30 (93 passed, 1 skipped; 54 of 54).
- **Second hotfix (X2):** two branches off c2bd618. `app/signin.py`: a browser that signed in before has its own limit, so nobody else's guessing locks the owner out. Uses X-Real-IP.
- **Paid AI (X3):** production has ANTHROPIC_API_KEY, open sign-up and no cap. Fix is to remove the variable. Mac decides.
- **Proposals (X7):** `propgen.conditions`, `job_questions`, `plan_text`, `stronger`; answer ids `plan_*`, `why_us`, `risks`, `rel_<record id>`. New fixed sentences must be added to `qa/provenance.py`.
- **Attachments (X8):** xlsx in `extract_worker.py`, `attach.MORE`, `attach.price_rows`; `qa/attachment_recall.py` holds two made-up files with planted requirements. Both have now been tuned on.
- **Audit (X5):** `scripts/ui_audit.py` presses every control. ACCEPT_ONLY, ACCEPT_AUDIT, ACCEPT_PARALLEL choose contractors on staging.
- **Setup (X9, X17):** `P.obBusy` stops a second press; `input` events keep typed values when a background load redraws the step. Today announces strong fits closing in 7 days.
- **Forwarded email (X18):** `intake._deadline` takes the earliest date ahead, or the one marked new. `qa/email_samples.py`.
- **Tests:** 474 passed, 1 skipped (Python 3.13, exact production libraries). Staging `d7df695` walked by all eleven contractors.
- **Reading staging pictures:** they print as `[SWALKIMG]` log lines. The log service lags, so the walk waits 75 seconds before it ends.
- **Security (X4, X16):** headers, 8-character passwords, SIGNUPS_PER_HOUR (20), no public API map on hosted sites, exact library versions.

## Dec 29, cycle 5: production stabilization, proposal integrity, market expansion, commercial readiness

Assignment of Dec 29, 15:21 ET, ten phases. Production `main` 7da475e untouched, no production setting changed. Frozen files not edited; FROZEN-OK.
Documents for review: `docs/cycle5/`. IDs W1 to W23 in `docs/REQUIREMENTS.md`.

- **Freeze hotfix (W1, W2):** branch `hotfix-import-freeze` c2bd618, one commit on 7da475e. Slowest 5% of page loads during the daily import: 26.9 s to 3.9 s on
  Railway, 12.9 s to 1.0 s on a test machine, with eight people clicking nonstop. 0 failed requests, same data, no settings or schema. The cost: that import
  took 9 minutes on Railway under that load instead of 34 s. Lowering Python's thread switch interval was tried and didn't help. **Awaiting approval.**
- **Proposal integrity (W3 to W6):** `app/package.py` is the only source of document status, `app/eligibility.py` of eligibility wording.
- **Quality (W7, W22):** requirements list is a table, points to the section that answers it, company after approach, superintendent asked and not assumed,
  calendar limits, no title page on a letter, plainer letter. `qa/check_packages.py` checks finished ZIPs without the app's code.
- **Supply (W8 to W10):** complete text changed no strong match in 22 profiles. Median 1.3. Best region and trade: multi-trade in Maryland, 10.7.
- **DC (W12):** live on staging, no account receives it (`DC_SOURCE=1`, `DC_COMPANIES=none`). 46 construction jobs in 14 months, 15 open to all.
- **Release (W17 to W21):** paid AI, automatic AI, archive import and reset mail would have switched on by themselves; now off by default. Rehearsal 56 of 56.
  Found: clashing opportunity numbers, no limit on password guessing. Both fixed here, both still in production.
- **Archived notices and the benchmarks (W23):** of the 122 construction notices archived before full collection, 119 were posted before Dec 22 and matter to
  neither test. 3 were posted Dec 22 or 23, so the first window (Dec 22 to Jan 11) is short by 3 of about 324 so far, under 1%. The second window (Jan 12 to
  Feb 1) starts after full collection. **No backfill is needed.** Say "3 archived notices missing" in the January 12 report.
- Staging flags left: ATTACHMENTS_PROTOTYPE=1, DC_SOURCE=1, DC_COMPANIES=none; all one-off flags 0.

## Dec 28, cycle 4: product quality (staging only)

Assignment of Dec 28, 16:55 ET, nine areas. Production `main` 7da475e untouched. Frozen files not edited; FROZEN-OK.
- **Sources:** `app/sources.py` is the only definition of source labels. The engine's own codes stay; `relabel()` translates. Never add a label anywhere else.
- **Formatting:** `app/docfmt.py` (spec, page estimate with real font widths, file check). **Package:** `app/package.py`, `proposals.package` JSON. "In the package" means a file is attached.
- **Consistency and ranking:** `app/consistency.py`. Confirmed items are kept in `acks.checked` by a hash of the values, so a change raises them again.
- **Starting list:** `app/focus.py`, after the engine. **Setup:** `profile_notes` JSON on companies stores "unknown" and "na".
- **Notifications:** `notify.explain`, `notifications.detail` JSON. **Demo:** `scripts/founder_demo.py`, FOUNDER_DEMO=1 on staging, rebuilt on every deploy.
- **Tests:** `tests/conftest.py` sets one clock (noon Eastern, CB_TEST_START overrides) and stops background lookups. Install requirements-dev.txt to run them.
- **Evidence tools:** `backend/qa/demo_proposals.py local <dir>`, `backend/qa/screens.py <dir>`. Don't put "pkill -f chrom" in the same shell command as a test run started with sh -c: it kills its own shell.
- **Staging walk guard:** counts real records and stored notices dated Dec 22 or later; the fictional demo records are counted apart.
- **Known limits:** recommend.py still reads "not mandatory" as mandatory when an AI reading supplies the site visit (frozen file, AI is off). A PDF with real Times New Roman wasn't produced here.

## Dec 22, Phase 1 milestone: assessment layer, one count definition, scroll fix

Frozen engine untouched (hashes recommend c1c14f56, trades 356cc69d, geo eb2dc44b, ingest 4789373c). All new logic sits after it:

- `app/assess.py` reads the notice text after the frozen recommendation. It checks work type (rental, supply, design and services are separated from construction), bonding minimums, distance limits, site visits, question deadlines, NAICS mismatches in the text, sole source and holders-only wording, and whether each AI note's quote actually appears in the notice. It can only lower a recommendation, never raise one. `rec.assess.frozen_key` keeps what the frozen engine said, so before and after can always be compared.
- `rec_for()` in main.py is the single call used by the list, the detail panel, alerts and AI pre-selection.
- `app/buckets.py` is the single list definition, with deadlines compared in Eastern time; `/api/summary` serves it, and the browser reads `base_bucket` from the server.
- Insights counts only relevant open leads and groups them by state.
- Trial days are rounded up and shown with the end date.
- The panel and page keep their scroll position and open sections on re-render; `tests/test_zz_browser_scroll.py` runs headless Chrome and fails on the old code.

Atlantic Mechanical & Construction (staging, Dec 21 data), before → after:
- To review 36 → 35, Not a fit 332 → 333; everything else unchanged. Exactly two records changed, both checked by hand.
- Server and browser lists agree on all 487 records.
- Insights open count 382 → 49.
- Rental of 70 Ton AC Unit: Strong → Not a fit (equipment rental, NAICS 532490).
- NIH MACC: Strong → Blocker (bonding minimum $3M single on the small business reserve vs $2M profile; $100M full and open).
- DSCR Building 70 Roof: stays Strong, with the 120-mile place of business requirement as the first thing to confirm, the passed site visit and questions dates, and the likely 238150/238160 typo.
- Trial: 13 → 14 days (ends Jan 5).

False alarms caught by the probe and fixed with tests: FAR clause text read as sole source; task order wording read as holders-only; a competitive single award ("award to one responsive, responsible offeror") read as sole source; sources-sought wording ("not a request for proposals") read as sole source.

None of this is an accuracy claim. These are rule fixes on development data; the ≥85% / <5% targets will only be measured on the second holdout (notices posted Jan 12 to Feb 1).

## Dec 22 (evening), Phase 1 complete

Mac's three clarifications:
1. **Distance rules never read as met.** A required distance ("within 120 miles of DSCR") always shows as *Eligibility unconfirmed*: without a business location in the profile; and with a ZIP, because ConstructBid does not measure distance. The DSCR headline now leads with it.
2. **Open leads broken down.** `buckets.insight_group` sorts every open lead into one group: actionable, uncertain, subcontract, potentially blocked, or in progress. The groups always add up to the open-lead count, and the same groups appear on Insights and Today. "Unconfirmed eligibility" now means a specific requirement the profile can't settle (distance, license or clearance, set-aside or size status, or a bonding minimum with no bonding on file), not missing information. Atlantic Mechanical: 49 open = 11 actionable (8 need an eligibility check first, mostly small business set-asides; a profile answer settles those) + 27 uncertain + 6 subcontract + 4 blocked + 1 in progress.
3. **Separate frozen evaluation.** `benchmark/HOLDOUT2.md`, `freeze_v2.py` and `run_v2.py`. The original Jan 12 benchmark is untouched. The improved engine must be frozen by Jan 11, 23:59 ET; it is scored on H1 (Dec 22 to Jan 11, side by side with the original engine) and H2 (Jan 12 to Feb 1). Safeguards: the probe checks staging holds no notice from Dec 22 or later (count 0); hashes are checked; out-of-window notices are refused; results are never overwritten; judging is blind; no AI is used.

Other Phase 1 work:
- **Decision summary:** marked preliminary while the notice is still being read; it says "No blocker found so far. Not checked yet: …" instead of "None", and adds a "Can you bid?" line, seven checks with sources, and a note when the AI reviewer is more cautious.
- **Next action:** follows the contract's stage, on the server too, so "Decide now" disappears once pursued.
- **Match labels:** plain labels (Direct, Close, Partial, Weak) replace 100/100.
- **Calendar:** real Sunday-to-Saturday weeks; same-day items sorted by actual time across time zones (`localeCompare` had put untimed items first); site visit and question dates from the notice text; watched recompete end dates; .ics export, tested in a browser.
- **Service area:** defaults to "My service area only" (the engine rates neighboring states as outside, so the old default overpromised).
- **Recompetes:**
  - 1x single-project bonding instead of 3x
  - narrow size bands (values now spread: <150K 17, 150-350K 22, 350-750K 12, 750K-1.5M 24, 1.5-3M 25)
  - real descriptions (100/100)
  - contract length and type labels; office volume as a quiet note, not a "repeat buyer" tag on 96% of rows
  - filters by state, NAICS, months and value
  - a Watch list that also shows on the calendar
- **Who has won:** similar-size awards by default (2x bonding), any-size option, each firm's largest and most recent award with a link, and the exact number of awards read and whether the search was complete.
- **Bid checklists:** built from each contract (`app/checklist.py`), with a source and date on every item; AI items are included only if their quote is in the notice; saved lists keep their ticks and are offered new findings.
- **Profile:** small business answer (with a clear option), business ZIP, aggregate bonding, work types.

Tests: 230 passing, including two headless-browser tests. Frozen hashes unchanged.

## Dec 22 (night), Phases 2 to 4

**Phase 2 (acquisition and onboarding)**
- **Landing page:** rebuilt in the app brand: charcoal, orange, warm white, the same building mark.
  - Removed claims the product doesn't support: "State & Local Support", "every 6 hours", award history showing "what they bid", 0-100 scores, AI best-pick comparison, teaming directory, email alerts (delivery is off).
  - Added a plain "what it does / doesn't do" section.
  - The price is still the server's `advertised_price()` ($299 in production, unchanged).
  - `tests/test_landing_claims.py` fails if any of the removed claims return.
  - The server now reads `backend/landing.html`, the deployed copy; the root copy is kept identical.
- **Market checker:** three steps, plus a value test without savings claims ("worth $X a month only if at least one of these is a job you'd bid on and wouldn't have found otherwise").
- **Answers carried over:** they are applied to the new account right after signup, and setup opens at the first unfinished step (company name already known). Tested end to end in a headless browser.
- **Signup:** password show/hide (also on sign-in and reset); Terms and Privacy links only where the pages are on (staging); `/api/public-config`.
- **Save and resume:** each setup step saves to the account, so setup can be finished later or on another device.

**Phase 3 (core workflow)**
- **Submissions:** each record holds a date, amount and confirmation; the date fills itself in when a bid is marked submitted; the status value is validated.
- **Pipeline summary:** deadlines within 7 days, next due, bid total, bids without an amount, won value, win rate "N of M decided".
- **Library inside a contract:** a pursued contract shows matching library entries by plain shared words (no AI; nothing written).
- **Filters:** Actionable, Uncertain and Potentially blocked on To review.

**Phase 4 (research and account)**
- **Library documents:**
  - an upload form replaces the browser prompt
  - new types: bonding letter and license
  - expiry dates, with a 30-day warning, a renewal banner and a Today item
  - editing
  - uploads are never sent to AI (verified in code: no AI call reads Document or ContentSnippet).
- **Field reports:** a deterministic check after the AI. Every number and most words in a section must come from the notes, or the section is replaced by the notes' own sentences and the report says which sections were replaced. The date is in Eastern time.
- **Settings:**
  - says plainly that email delivery is paused
  - alert wording uses labels, not "fit score 75"
  - opportunity CSV export
- **CSV import:** server-side, columns matched by header name, dates validated, duplicates skipped (solicitation number, or title plus agency), row-by-row report, preview before adding, 500-row limit.
- **Capability statement:** rebuilt from the company's own data:
  - NAICS names, wrapped text, long-name fit
  - optional UEI, CAGE and website (validated), library overview and past performance
  - a list of what's missing. Checked visually.

**AI cost review** (read-only staging report from the Dec 21 copy of production; `scripts/ai_cost_report.py`, `docs/ai_cost_projection.py`):
- **Measured:** 4 recorded calls, $0.05 in total.
  - notice analysis (Haiku, text only) about $0.002 each, about 4.2K in and 3.3K out
  - company analysis (Sonnet) about $0.023 each
  - 119 construction notices stored per posting day
- **Assumptions (not measured):** an analysis that reads attachments costs about $0.015; an Ask-AI question about $0.015; per-customer usage per month is 10/25/60 analyses and 5/20/60 questions (light/typical/heavy); notice analyses are shared across customers.
- **AI cost per month at typical usage:** about $10 (10 customers), $25 (25), $50 (50), $100 (100), $240 (250), $458 (500), or about $1 per customer.
- **The $50 cap is reached at about 51 customers.** Raising it is Mac's decision; not changed.
- **Analyzing every construction notice:** $7.50 a month for text only, about $54 with documents (not enabled; needs approval).
- **Hosting today:** about $10 to $13 a month (Railway hobby; this period's projection $10.45). Estimated at scale: $30 (50 customers), $60 (100), $120 (250), $220 (500), plus about $20 to $35 for email when delivery is on.
- **Gross margin** after AI, hosting/email and card fees (2.9% + $0.30): 94 to 97% at every price ($99, $149, $199, $299) and size. At $99 with heavy usage it's still about 93%. This excludes founder time, support, legal, accounting and marketing, which will dominate at these sizes.

**Supply assessment** (benchmark/supply_90d.json, frozen-engine run on 90 days before Dec 21): the median of 22 profiles gets 0.7 strong federal matches a month, and 13 of 22 get fewer than one.
- Broad trades and regions get plenty (nationwide mechanical 14.7 a month; Mid-Atlantic HVAC/roof 4.7).
- Narrow trades in thin regions get nearly none.
- This is the main commercial limit, and it's why the market checker is honest about it.
- The Gulf Coast marine profile shows 47 open strong vs 0.3 a month new, an anomaly to investigate (likely grouping).

## Dec 22 (late), Phase 5 and release prep

- **End-to-end browser scenario** (`tests/test_zz_e2e.py`, desktop and phone), from signup to submission. It caught and fixed: saving the submission form cleared the recorded date; status changes now pick up the server's date; the decision headline wraps on phones; "Can you bid?" no longer repeats itself; the next action asks to confirm eligibility first; Insights results use recorded bid amounts.
- **Basic accessibility checks** (names, labels, alt text, one h1): no problems on 11 pages at both sizes. No full audit yet.
- **Migration rehearsal:** staging runs on a copy of the production database. 14 new columns and the watch-list table were added at startup, with no errors.
- **Final review:** new tab "Final review (Dec 22)" in the review doc: 20 sections, 6 screenshots, answers to the final questions, and the decisions list.
- **Preview link:** sent through the secure mechanism to the approved address only, valid until Dec 30; flag switched back off. AI cost report flag off.
- **Tests:** 242 passing. Frozen hashes unchanged. Production untouched (main 7da475e).

## Dec 24, implementation audit (no new development cycle)
Audit doc: "ConstructBid AI implementation audit". The only code change was b85e6dc: actionable leads are split by
eligibility on cards and To review filters, and the probe lists each actionable lead with its open checks.
- Staging probe (Dec 24, same Dec 21 data, 125 now closed): relevant open 48; actionable 11 = 3 with no known barrier,
  6 needing only the small-business answer, 2 DSCR leads with a 125-mile place-of-business rule. None has a published
  value, so job size is unverified for all 11. Holdout guard: 0 notices on or after Dec 22.
- Gaps confirmed:
  - The proposal generator exists only in the classic dashboard. /dashboard now serves the new app, so the "Classic
    dashboard" menu link doesn't reach it; only /classic does.
  - The proposal template writes "As a certified  firm" with no certifications, plus unsupported claims.
  - Past performance reads the Projects table, which nothing can write to.
  - The market checker still scores with the frozen engine only.
  - The recompete label "often re-solicited" is applied to construction-only contracts.
  - No deadline or amendment alerts, no field report history, no account deletion, support link or 2FA.
- HOLDOUT2.md corrected: H1 is contemporaneous, not independent, for the improved engine; only H2 counts.
  freeze_v2.py has not been run and nothing schedules it (deadline Jan 11, 23:59 ET).
- The commit count in the Dec 22 final review was corrected from "about 35" to 24.
- Frozen hashes unchanged; benchmark files unchanged since 903dd0f. Production untouched.

## Dec 24 (night) cycle 2: staging-only development (Mac's approval of Dec 24, 22:03 ET)
Resume notes (read first if the session restarts):
- Benchmark: freeze_v2.py now snapshots the whole backend/app package plus data files, the evaluation and scoring
  scripts (run_v2, sample_v2, score_v2, verify_freeze_v2), the selection rules (backend/scripts/bench_export.py,
  coverage_audit.py, RUNBOOK.md), profiles, rubric and requirements into a deterministic tar with a manifest.
  run_v2.py evaluates the snapshot, not live code. RUNBOOK.md has every procedure. Scheduled tasks exist for
  Jan 8, Jan 10, Jan 11 (12:41 ET) freeze checks, Jan 12 original-benchmark run and Feb 2 H2 evaluation.
  FROZEN Dec 24, 22:49:30 ET at 63350a6 (snapshot 3aedc559...5d373, 43 files), recorded by 90cc41b on
  origin/improve-v2. verify_freeze_v2.py prints FROZEN-OK and also checks that the live selection rules match.
  No git tag: the proxy refused the tag push, and a second attempt was blocked by a safety check.
- Engine work this cycle (pre-freeze): engine.py single pipeline used by app and market checker; assess-2 adds seven
  independent dimensions, approximate ZIP distances (app/data/zip_points.json.gz, MIT source documented) and travel
  radius, both never decisive; distance questions are no longer read as rules.
- DSCR 120 vs 125 (4D): staging probe shows three different solicitations. SP470327Q0006 (Bldg 70 roof) requires a
  place of business within 120 miles of DSCR; SP470327Q0009 (B46 MultiStack) and SP470327Q0007 (B201 restroom)
  require 125 miles of Defense Supply Center Richmond. No amendment changes a mileage. Displays are per notice and
  were already correct; the Dec 24 audit text conflated them.
- New backend modules: proposal.py (review, plan, drafting, review checks, docx/print), routes_v3.py (proposals,
  past performance), routes_ops.py (field reports, projects, notifications, prefs, saved sync, checklist items),
  notify.py (scan and delivery; email suppressed while CUSTOMER_EMAIL_MODE=off). Tests: tests/test_zz_v3.py.
- Done after the freeze: new-app UI (9b1c63c), Library, filters, account, CSV safety, recompete follow-ons, calendar
  tasks, supply probe (7ddbe78), browser e2e for the whole flow (553031f). The e2e found two real bugs, both fixed:
  Insights ignored wins set from the Pipeline status and showed stale totals; header buttons overflowed on phones.
- Tests: 256 passed (Dec 25). Staging: 553031f deployed from redesign-phase1.
- Tracker: docs/REQUIREMENTS.md (58 requirements, counted from the tables). Supply: docs/SUPPLY_RESEARCH.md.
- Open: forwarded email intake (blocked), 2FA (deferred), supply research for the areas listed in SUPPLY_RESEARCH.md,
  the scheduled benchmark runs (Jan 8, 10, 11, 12 and Feb 2).

## Dec 26 cycle 3 (assignment of Dec 25, 21:23 ET) — resume notes
- Phase 1 done: benchmark/READINESS.md (collection evidence, retention gaps, rehearsal, judging). Rehearsal:
  `python benchmark/rehearsal/rehearse.py /tmp/<new dir>` (synthetic only). Collection audit: staging variable
  COLLECTION_AUDIT=1 then redeploy staging; read `[COLLECT]` logs; set back to 0 (it is 0 now).
- Waiting on Mac: D1 PRUNE_INACTIVE_DAYS=180 on production (by Jan 5), D2 STORE_ALL_NOTICES=1 or protocol change,
  D3 report addition, D4 second judge. Nothing changed in production.
- Next: Phase 2 proposals (requirements with sources, guided sections, notes to prose, simulated AI claim checks,
  readiness, export quality, three demo documents), then Phases 3 to 7.
- Phase 2 done (commits 66f7be3, 3ba68b7): app/propgen.py (requirements with levels and sources, quote/sealed bid/proposal
  plans, guidance and questions, notes-to-prose drafting, claim checks, readiness), UI rewrite of the proposal workspace in
  app_ui/v3.js, draft/final export in app/proposal.py. Demo: `python qa/demo_proposals.py local <dir>` (or a staging URL).
  AI modes: off (default), PROPOSAL_AI_SIMULATE=1 (fixed fake response, no network), PROPOSAL_AI=on + key (budgeted, never used).
- Found and fixed: imported/manual opportunities could not be pursued from the panel (stage unknown); proposal text came
  only from SAM description (now pasted/imported text too); section header overflow on phones.
- Next: Phase 3 status model.
- Phase 3 done (366864c): lifecycle-aware pipeline cards, outcome mirrors status, reopening resets a submitted proposal to
  draft, Today/Calendar/Pipeline filter by phase. tests/test_zz_lifecycle.py runs 14 scenarios in a browser.
- Phase 4/5 (cf4a550): browser freeze fixed (opening a pursued contract before Documents or Library loaded re-rendered
  forever: a re-render was chained onto pageLoad, which returns at once while a load is in flight). Notifications say
  what an amendment changed, remind about your own tasks, mark reminders for submitted work as out of date, Eastern
  times. tests/test_zz_notify2.py and tests/test_zz_responsive.py.
- Phase 6: the staging site can't be reached from the development sandbox (proxy 403) and Claude in Chrome was not
  connected, so the walkthrough runs from the staging container itself: backend/scripts/staging_walk.py, turned on with
  staging variable STAGING_WALK=1 (on now). It runs in the pre-deploy against the site that is live at that moment and
  prints both commits. Four fictional companies co-walk-a..d (walk-*@constructbid.invalid), real Chromium, AI reading
  and award-history requests answered inside the browser so there is no AI spend and no government request.
  Read it with railql `logs{service=constructbid-preview "[SWALK]"}`. Screenshots off (WALK_SHOTS=1 puts JPEGs in
  the log; there is no other way out of staging without a new bucket, which would add cost).
- Found by the walk and fixed: bonding amounts without "single project"/"aggregate" wording were dropped and the panel
  said the notice states no bonding requirement (1325ea2); bid/performance bond mentions likewise; /analyze answered
  502 when AI is not configured (now 200 with ai_unavailable); award-history box closed itself after loading (my
  keepView change); company copies with empty text were judged without the stored notice's text, so NIH MACC's
  $3M small business bonding minimum was missed (fdc8179); 65 px page overflow at 375 px (being diagnosed).
- Final walk Dec 26 05:38 UTC on live 7f773b5: 0 problems for all accounts, no sideways scroll. STAGING_WALK set to 0
  (no redeploy). Staging now runs 78fb90b (backend identical to 7f773b5). Report: cycle 3 section of the audit doc.
- Phase 7 done: 277 tests; tracker re-audited (72 requirements, 63 VC); docs/FROZEN_VS_APP.md; FROZEN-OK.
- Open for Mac: D1, D2, D3, D4 (production decisions). Next work if approved: onboarding that requires location,
  bonding and trades; "Strong fit" wording when eligibility is unconfirmed; attachment reading.
- Dec 28 (Mac's D1 to D4 decisions): D1 applied on production web: PRUNE_INACTIVE_DAYS=180 (21:43 UTC, redeploy of
  the same commit 7da475e, verified). D2 assessed, recommendation A with exact approval wording. D3 and D4 prepared in
  bench_supplemental/ (outside the frozen folder); Jan 12 and Feb 2 task prompts updated. Full report:
  bench_supplemental/D1_D2_REPORT.md. Follow-up check scheduled Jan 1.
- Dec 29 (Mac's D2 approval and founder preview): STORE_ALL_NOTICES=1 on production web, 05:55:57 UTC, same commit 7da475e
  (bench_supplemental/D2_ACTIVATION.md). Supply reassessed with archived notices: bench_supplemental/SUPPLY_RECHECK.md.
  Staging f5c9f42 (app identical to 94fcd00). Deploys no longer rebuild the walkthrough company (FOUNDER_DEMO=0, and
  founder_demo.py leaves an existing one alone unless FOUNDER_DEMO_REBUILD=1). One preview email, link valid to Jan 12,
  2027 06:02 UTC. Daily read-only storage and import check scheduled. Two backlog items in docs/REQUIREMENTS.md.
  Mac released the staging reservation Dec 29, 1:33 AM ET. Reset done: bench_supplemental/INDEPENDENT_WALKTHROUGH.md.
  NO NEW DEVELOPMENT until Mac's next assignment, which will include the independent review's findings.

## Dec 29 — Development Cycle 4 (assignment sent 1:59 AM ET)
- Commits 432a30a to the head of improve-v2 (staging from redesign-phase1). main stays 7da475e. Tracker rows V1 to V26.
- Phases 1 to 9 done. Supply: docs/SUPPLY_CYCLE4.md. State and local: docs/SUPPLY_RESEARCH.md (update at the end).
- Tools now in backend/qa (demo_proposals, four_scenarios, screens, perf). `SHOT_WIDTHS=390 python qa/screens.py <dir> main,public`.
- Staging flags: ATTACHMENTS_PROTOTYPE=1 (keep). STAGING_ACCEPT, SUPPLY_DETAIL, DC_VOLUME are one-off runs, back to 0 afterwards. The walk tests the
  site that is live, so deploy first, then redeploy with STAGING_ACCEPT=1. SUPPLY_DETAIL's recompete part is too slow for the 1,200 s limit (7 of 22 done).
- Found by the walk: no place for UEI and CAGE; refresh after sign-up returned to the market check; half-typed forms and chosen files lost when the page
  redrew; checklist saves landing out of order; matching and the daily import froze the whole site; market check over 90 s; first matches after 73 s.
- Production facts to raise: the web service and database run in Singapore; the daily import blocks production while it runs (fixed on this branch only).
- Still scheduled: D2 first import check Dec 29 18:41 UTC, storage check daily, Jan 1 retention, benchmark Jan 8, 10, 11, 12 and Feb 2.

## Jan 1, 2027 — Development Cycle 8 (assignment sent 10:39 AM ET)
- Production unchanged: c2bd618. Releases follow docs/cycle8/RELEASE_RUNBOOK.md: 17067fb (Jan 2), ee6b185 (Jan 3), d21a240 with a new sign-in secret (Jan 4), each only if its
  conditions hold. Never redeploy 5115efc8 or older (paid AI on). Never merge improve-v2.
- Staging: redesign-phase1, same as improve-v2. Website for review: branch website-pilot-copy (b866a83, on d21a240), not to be released without Mac's yes.
- New: app/notice_facts.py (job size from the notice), qa/contractor_demo.py (`/tmp/vprod/bin/python qa/contractor_demo.py <out> [phone]`, DEMO_PACE), qa/amendment_packages.py,
  qa/reader_eval. PRICE_FINAL=1 brings a public price back when Mac approves one.
- A mandatory visit in the past is a question ("Only if you attended"), not a "no".
- Measured on first sight: reader 79% and 76% of critical items; checker 13 of 36 and 6 of 33; amendments 13 of 33 changes. Later scores are after repairs.
- Corrections to Cycle 7: wet insulation not decking; Hampton not Harrisonburg; the lead agent had emailed 244 companies; "three in four" was not a fair measure.
- Don't add features until there is customer feedback.

## Jan 2, 2027: package A released
- 72-hour check passed. 17067fb live at 12:39 PM ET (deployment 7e925406; roll back to b1880261, c2bd618). 22 of 22 checks after release.
- A fresh build pulls newer unpinned libraries (PyJWT 2.16, FastAPI 0.170.10 and others). Retest the combined fix on a same-day install before releasing it.
- Import time moved to about 12:39 PM ET. Combined fix: Jan 3, 2:15 PM ET at the earliest.
