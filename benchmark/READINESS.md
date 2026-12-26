# Benchmark readiness (Dec 26, 2026)

Written after the Dec 25 assignment, Phase 1. Every number below comes from read-only, aggregate queries run on
Dec 26 between 02:26 and 02:35 UTC (`backend/scripts/collection_audit.py`, through the staging pre-deploy, with a
read-only database transaction confirmed: `read_only on`). No individual holdout notice was printed or opened,
nothing was judged, and no engine was run on holdout data. Nothing in the frozen benchmark changed.

## Determination

**The process is ready to run, but the data it will read is incomplete, and part of it will start disappearing
around Jan 6 unless production retention is changed.** The engines, freezes, scripts, scheduled tasks and judging
steps all work (rehearsed end to end on synthetic data). The problems are in the data source, not the protocol:

1. Production's notice copy keeps only notices whose NAICS code matches a current customer. It stores about
   **55% of the construction notices** SAM.gov posts each day. Several benchmark trades are among the missing
   codes: electrical, environmental remediation, roofing, flooring, painting, concrete and specialty trades.
2. Production deletes the NAICS code, PSC code, agency and description of any notice that has been inactive for 14
   days. The frozen selection rule needs those fields, so such notices fall out of the export. The first window
   notices hit this limit around **Jan 6**.
3. Production does not import SAM.gov's archived-opportunities file, although FREEZE.md lists it as a source.
   That import exists only on the development branch.
4. Under the frozen notice-level rule, an amendment posted inside a window brings its whole procurement into that
   window, even when the procurement was first posted earlier. In pre-window development data this was **35 to
   58% of procurements** in a three-week window.

None of these can be fixed in staging alone without changing where the export reads from. That would be a
protocol change, so it waits for Mac's decision (see "Decisions needed" below).

## 1. Freezes, verified independently

| Check | How | Result |
|---|---|---|
| Original engine (Dec 21) | `benchmark/run.py` refuses to run if recommend.py, trades.py, geo.py or ingest.py changed; re-ran it on the preserved development notices (`notices_slice2.json`) and compared with the preserved `run_slice2_final.json` | Hashes match. All 577 rows in 22 profiles are identical in every decision field. The only difference is the `desc` text column, which run.py began writing after that file was saved |
| Original engine's other imports | run.py also uses `main.stage_info`, `sync._naics_match`, `sync.construction_scope`, `sync.trade_titled` and `fit.py`, which are not in the hash list | `stage_info` is byte-identical to the Dec 21 freeze commit. The only sync.py change since then is in `candidate_notices`, which run.py doesn't call. fit.py is unchanged |
| Improved engine | `benchmark/verify_freeze_v2.py` | FROZEN-OK. Frozen 2026-12-24 22:49:30 ET at 63350a6, snapshot 3aedc559…, 43 files, recorded by 90cc41b on origin/improve-v2. The live selection rules match the snapshot |
| Branches | `git ls-remote` | main 7da475e (production, untouched); improve-v2 and redesign-phase1 carry the work |

## 2. Where the notices come from

1. **Collected:** production (service on `main`, 7da475e) downloads SAM.gov's public daily Contract Opportunities
   file about every 24 hours (18:23 UTC since Dec 21; 21:51 UTC before that). The file has about 75,000 rows.
2. **Stored:** production's Postgres table `public_notices`, one row per SAM notice id. Only rows whose NAICS code
   matches a customer's codes are stored (the `STORE_ALL_NOTICES` setting is off), about 14,800 rows.
   - Each SAM amendment is a new notice id with its own posted date. Rows are never rewritten: every daily run since
     Dec 16 reports `updated: 0`.
   - A notice missing from the next file is marked `active = No`.
   - `posted_date` is stored once and never changes. In every stored row it equals the posted date inside the
     notice's data (0 mismatches).
3. **Retained:** at each import, notices inactive for 14 days or more are cut down to title, due date, type,
   solicitation number and place (`prune_inactive`, production version). Their NAICS, PSC, agency, posted date and
   description are removed.
4. **Retrieved:** on the run date, the scheduled task sets `BENCH_EXPORT=1` on staging. The staging pre-deploy runs
   `bench_export.py` against production's table, read-only. It selects by posted date, construction scope (from
   NAICS or PSC), and excludes awards.
   - Both windows use this path: H1 is Dec 22 to Jan 11, exported Jan 12; H2 is Jan 12 to Feb 1, exported Feb 2.
   - The original engine then runs from the working tree (run.py checks its hashes). The improved engine runs from
     the frozen snapshot (run_v2.py).

## 3. Collection since Dec 22 (all import runs, UTC)

A legitimate zero-new day is a run with status `success_zero`: the file downloaded and imported, but nothing in
it was new. A failed day would show status `failed` with an error kind. There have been none.

| Run date | Ran | Download | Import | Rows in file | New stored | Changed | Marked inactive | Notes |
|---|---|---|---|---|---|---|---|---|
| Dec 22 | yes | ok, 1st try | ok | 75,206 | 127 | 0 | 29 | |
| Dec 23 | yes | ok | ok | 76,148 | 140 | 0 | 84 | |
| Dec 24 | yes | ok | ok | 75,545 | 133 | 0 | 134 | |
| Dec 25 | yes | ok | ok | 74,601 | 9 | 0 | 113 | Holiday: SAM file mostly unchanged |

For context, the runs before the window also all succeeded: Dec 15 (first full load), Dec 16 (two runs) through
Dec 19, Dec 20 (`success_zero`, a Sunday) and Dec 21.

- No collection periods are missing.
- "Changed" is always 0 because SAM.gov publishes amendments as new notice ids, so they are counted as new.
- Amendments, counted as construction notices belonging to a solicitation that already had an earlier notice in the
  public file: Dec 22: 81, Dec 23: 84, Dec 24: 2.

Public file compared with production's stored copy, by posted day (construction scope, awards excluded):

| Posted | Construction notices in today's public file | Stored by production | Share stored |
|---|---|---|---|
| Dec 21 | 142 | 75 | 53% |
| Dec 22 | 148 | 83 | 56% |
| Dec 23 | 166 | 90 | 54% |
| Dec 24 | 3 | 1 | (holiday) |

Since Dec 8, construction notices not stored, grouped by NAICS code (benchmark trades marked with *):
- 541330 engineering: 195
- 811310: 160
- 238210 electrical*: 88
- 238290: 70
- 562910 remediation*: 60
- 238990*: 39
- 238160 roofing*: 19
- 238330 flooring*: 16
- 238320 painting*: 6
- 238110 concrete*: 4

**Unexplained discrepancies:** none in the collection itself. The gap between the file and the stored copy is fully
explained by the NAICS filter.

## 4. Retention

| Question | Answer |
|---|---|
| Amended notices | Each amendment is its own row with its own posted date. Earlier versions stay stored |
| Cancelled, archived, closed or removed notices | Marked inactive and kept, but after 14 days inactive their NAICS, PSC, agency, posted date and description are deleted. The export then can't recognize them as construction work, and they drop out of the benchmark |
| Original publication date | Kept separately: `posted_date` is written once and never changed. There is no separate modification date for a notice, because SAM issues a new notice id instead |
| Can an amendment move a procurement into a later window? | Yes, at the procurement level, by design of frozen selection rule 4 ("every notice is kept, including amendments"). A Jan 15 amendment to a Dec 30 solicitation is an H2 notice. The Dec 30 notice itself can't move: its posted date never changes. See decision D3 |
| Recoverable from an authorized historical source? | Mostly. SAM.gov's public archived file for FY2027 (about 109 MB, refreshed weekly) currently covers notices posted up to Dec 18, with full descriptions. Of 101 stored notices that went inactive since Dec 8, 51 are in the archived file, 1 is still in the active file, and 50 are in neither (likely superseded versions or later archivals the weekly file hasn't picked up yet). Production's copy is the only source for those 50, so its retention matters |

## 5. Scheduled tasks (existing, not duplicated)

| Task | When (ET) | Status |
|---|---|---|
| Freeze check | Jan 8, 13:41 | enabled, runs automatically |
| Freeze check | Jan 10, 13:41 | enabled, runs automatically |
| Final freeze check | Jan 11, 12:41 | enabled, runs automatically |
| Original benchmark | Jan 12, 14:23 | enabled, runs automatically |
| Improved engine evaluation | Feb 2, 14:23 | enabled, runs automatically |

Each task runs in a fresh cloud session with these connectors: Railway (to set staging variables and read
logs), Claude Code Remote (to attach the repository with push access) and Claude Docs. The repository holds
everything they need: both freezes, run, sample and score scripts, profiles, the rubric and the runbook. The
export needs the staging service's `SOURCE_DATABASE_URL` (present; it is what the Dec 26 audit used) and
`COPY_TARGET_IS_PREVIEW=1` (present). Network access from the session isn't needed, because the export runs on
Railway. Push notifications are on; email is off.

**Risks the tasks can't fix:**
- The data gaps above.
- The tasks follow RUNBOOK.md, which doesn't mention the gaps. Unless D1 to D3 are decided, the tasks will report
  results on the incomplete copy, with the gaps listed under coverage, as RUNBOOK section 0 requires.

## 6. Rehearsal (synthetic data, no holdout data)

`python benchmark/rehearsal/rehearse.py <dir>` runs both pipelines on 438 development notices (posted Aug to Sep
2026). The ids are relabeled `SYN-` and the dates are shifted into each window, keeping weekdays and deadline gaps.
Result (Dec 26):

- **Selection** (frozen `bench_export.select`):
  - 444 synthetic rows in, 440 kept.
  - Awards, notices outside the window, and a duplicate id from the archive were all handled correctly.
  - A notice with no description is kept with an empty description.
  - A notice amended into the window is kept. As noted above, the database query excludes it in practice, because
    its stored posted date is earlier.
- **Original engine:** run.py processed 438 notices. sample.py, run in a temporary copy, wrote a 132-item blind
  sheet (25 recommended, 9 speculative, 98 hidden). The sheet contains no ConstructBid labels.
- **Improved engine:** run_v2.py evaluated the frozen snapshot (3aedc559…) on 439 notices, 212 procurements.
  sample_v2.py wrote a blind sheet with no labels. A mechanical stand-in judge (reading only the sheet) produced
  judgments, and score_v2.py scored them: 23 top-five items, plus recall and the missed list.
  - These numbers are meaningless as accuracy; they only prove the arithmetic runs.
- **Safety checks:** run_v2.py refuses notices outside its window, score_v2.py refuses to overwrite a report, and no
  file under benchmark/ changed (SHA-256 of every file compared before and after).
- **Gap found in the frozen scoring:** score_v2.py lists only profiles that had at least one sampled item. A
  profile with no matched notices at all is missing from both `per_profile` and `profiles_with_no_recommendations`.
  The Feb 2 report must list all 22 profiles from profiles.json and mark the absent ones as "no matched notices".
  This is a reporting step, not a scoring change.
- The original benchmark has no scoring script. On Jan 12 the agent computes FREEZE.md's figures by hand from
  sample3_key.json and judgments3.txt.

## 7. Judging

- **Who judges:**
  - A separate AI agent, started by the scheduled task. It receives only the blind judging sheet and RUBRIC.md: no
    keys, run files, labels or ranks.
  - No human judges in the current protocol, and Mac isn't required.
- **What the tasks do automatically:** verify the freeze, export, run the engine, draw the blind sample, have it
  judged, score it (by hand from FREEZE.md for H1; with score_v2.py for H2), commit the results, and message Mac.
- **What remains afterwards:**
  - Reading the report.
  - Deciding whether a re-export a week later is needed (RUNBOOK 4.3; the task schedules it itself if coverage
    shows gaps).
  - Optional human spot checks.
- **Independence:** the sheet is generated from the run but carries only public notice fields. Recommendations,
  miss candidates and other sampled items are shuffled together with a fixed seed, so the judge can't tell which is
  which.
- **Disagreements and uncertain cases:**
  - There is one judge, so no disagreement process exists.
  - Uncertain cases are marked U and reported as their own share. They are never counted as relevant, so they
    can't inflate precision.
- **Bias risks that remain:**
  - The judge is an AI model from the same family that built the engine.
  - A single judge with no agreement check.
  - Mitigation proposed in D4.

## 8. What the reports will contain

- **H2 (score_v2.py plus the task's write-up):**
  - Top-five precision and clearly-incorrect rate on what was actually received, with the number judged.
  - Uncertain and duplicate shares.
  - Recall over judged items, plus the missed relevant list.
  - Profiles with no recommendations (completed from profiles.json, see section 6). Profiles with fewer than five
    can be read off `per_profile.t5`.
  - Coverage: notices per day, empty days, failed imports.
  - "Too few to judge" when fewer than 10 items were judged.
- **H1 (by hand from FREEZE.md):** the same figures for the original engine, defined as strong-fit precision, with
  per-trade results ("too few to judge" below 10), misses, and supply versus matching.
- **Targets (unchanged):** at least 85% relevant, under 5% clearly incorrect.

## Decisions needed from Mac

- **D1. Production retention (production configuration change, needs approval).**
  - The change: on the production service only, set `PRUNE_INACTIVE_DAYS=180`.
  - Effect: notices stay whole for 180 days after going inactive instead of 14. No code changes, no customer-visible
    change. Storage grows by roughly 100 inactive notices a day (each a few KB), an estimate, not measured.
  - Risk: none to customers. Railway restarts the production service once to apply a variable.
  - Deadline: approve before **Jan 5** to protect every H1 notice.
- **D2. Complete the notice set (production configuration change, or a protocol change; needs approval).**
  - Option A (production):
    - Set `STORE_ALL_NOTICES=1` on production. All roughly 75,000 daily rows are stored, not only customer NAICS.
    - Matching to customers is unchanged: production's `candidate_notices` still filters by each company's NAICS in
      the database. The first import after the change adds about 60,000 rows; later daily runs take somewhat longer
      than today's 6 seconds (not measured).
    - From the next import, notices still in the public file are picked up. Notices that already left it can come
      only from the archived file.
  - Option B (staging, protocol change):
    - Keep production as is, and build the benchmark export from the union of production's copy, today's public
      file and SAM.gov's archived file.
    - This changes the data source named in RUNBOOK section 3.1, so it is a protocol change. It would be written
      down before the window closes and applied identically to H1 and H2.
  - Without D2, the export represents what ConstructBid stored for current customers, not every construction notice.
    Precision is still meaningful. Misses and supply for profiles in the unstored trades will be understated, and
    the report must say so.
- **D3. Amendments of earlier procurements.**
  - No change to the frozen rule. Proposed addition to the report only: precision computed separately for
    procurements whose earliest stored notice falls inside the window.
  - Also count H2 procurements that appear in any development-era file, as leakage.
- **D4. Second judge (optional).**
  - Mac, or a second independent agent, judges a fixed 20% subset blind. Agreement is reported. The primary
    judgments stay as they are.
