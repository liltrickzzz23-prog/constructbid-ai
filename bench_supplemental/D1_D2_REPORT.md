# D1 to D4 report (Dec 28, 2026)

Mac's decisions of Dec 28: D1 approved with safeguards, D2 investigation only, D3 and D4 approved.
This report supersedes the archive figures and the amendment wording in benchmark/READINESS.md (left unchanged).
"Measured" means read from production or staging today. "Estimated" means computed from measurements with the
stated assumption.

## 1. D1: done

| Check | Result |
|---|---|
| Target | Railway project 885a9fe4 (environment "production", 8c302b9f), service **web** (bcd683c3), domains constructbidai.com and www, deployment ab3bee44 running commit **7da475e** (branch main). Production database: service **Postgres** (9374b431, 2 GB volume). "Postgres-oUin" is staging's database |
| Code (7da475e, backend/app/sync.py line 312) | `prune_inactive(se, days=int(os.environ.get("PRUNE_INACTIVE_DAYS", "14")))`, called once at the end of each daily import. The default is read when the module loads, so a restart is needed (the variable change redeploys) |
| What it touches | Only `public_notices` rows with active = "No", last_changed_at older than the cutoff, and a description. It replaces `data` with six fields (title, due date, type, solicitation number, place state and country) and empties `description_text`. Rows are never deleted. The `naics` and `posted_date` columns stay |
| What it doesn't touch | Companies, users, opportunities (company copies, their status and notes), documents, proposals, email logs, billing. Customer matching reads only active notices by NAICS, plus notices a company already holds, and never erases an opportunity's text when a notice's text is empty, so nothing customers see changes |
| Capacity (measured) | Database 72.6 MB; `public_notices` 46.3 MB (15,942 rows); volume 310 MB used of 2 GB (15%); Hobby plan volume limit 5 GB |
| D1 storage impact (estimated) | About 101 notices go inactive per day (Dec 16 to 28). Keeping their text 180 days instead of 14 keeps about 16,800 more full rows at about 2.9 KB (measured average row plus index share): about **+50 to 65 MB** by late June 2027, then flat. Volume use stays under 20%. Cost about $0.01 a month ($0.15 per GB-month) |
| Setting before | Not set, so the default 14 applied |
| Recovery | Remove PRUNE_INACTIVE_DAYS (or set 14) on the web service; it redeploys. The next import strips text from notices inactive over 14 days. Nothing is lost by the change itself |
| Rollout | The daily import runs about 18:23 to 18:26 UTC and takes about 20 s (measured, Dec 21 to 28). The change was made at 21:43 UTC, 3 hours after the last import finished. On restart the job loop imports only if the last success is 20 or more hours old, so no import started |
| Applied | 21:43 UTC Dec 28: `PRUNE_INACTIVE_DAYS=180` on web, nothing else |
| Restart | Deployment 26dbfa9a, SUCCESS, same commit 7da475e (no new code deployed). Pre-deploy ran as usual; "Tables created/verified" (database connected); "customer email mode at startup: off"; the old container shut down cleanly |
| Health | Railway shows web Online with 0 failures; GET / answered 200 at 21:49 UTC |
| Config | 22 variables: the same 21 as before plus PRUNE_INACTIVE_DAYS. Build, start, pre-deploy, domains and replicas unchanged. A staged patch with 0 changes from Dec 21 exists in the environment; it isn't mine and was left alone |
| Scheduled collection | Unchanged code and loop. Next import expected about 15:50 UTC Dec 29 (first 6-hour loop after the 20-hour mark). Follow-up scheduled for Jan 1 to confirm imports since Dec 29 report `pruned 0` |
| Retention verified without touching production | Production's own sync.py (commit 7da475e) run on a throwaway SQLite database: with 14 it strips notices inactive 15, 90, 179 and 181 days; with 180 it keeps all but the 181-day one |
| Why now | No notice had been stripped yet (pruned 0 in every import). The first strip would have hit the Dec 16 batch (217 notices) on Dec 30, and the first benchmark-window notice (inactive since Dec 25) on Jan 8. Now the earliest is Jun 23, 2027 |

## 2. Collection status through Dec 28 (aggregate, read-only)

| Import (UTC) | Status | File rows | Stored | New | Deactivated | Pruned |
|---|---|---|---|---|---|---|
| Dec 22 18:23 | success | 75,206 | 14,874 | 127 | 29 | 0 |
| Dec 23 18:23 | success | 76,148 | 14,931 | 140 | 84 | 0 |
| Dec 24 18:24 | success | 75,545 | 14,930 | 133 | 134 | 0 |
| Dec 25 18:24 | success | 74,601 | 14,825 | 9 | 113 | 0 |
| Dec 26 18:25 | success, no new | 73,650 | 14,720 | 0 | 105 | 0 |
| Dec 27 18:25 | success | 72,759 | 14,640 | 4 | 84 | 0 |
| Dec 28 18:26 | success | 71,619 | 14,625 | 5 | 20 | 0 |

- No failed or missed day. The low counts from Dec 24 to 27 match SAM.gov's own holiday lull: the public file holds 39,
  2, 18 and 159 notices posted on those days (all industries).
- Every import reports 0 in-place updates. No notice posted since Dec 8 has a data date different from its posted_date column.
- Window construction notices (posted Dec 22 to 27) in today's public file: 322; stored by production: 177 (55%).
  The other 145 are still in the active file.
- 5 window notices are inactive, all with text.

Archive reconciliation. READINESS said 101 inactive notices: 51 in the archived file, 1 in the active file, 50 in
neither. Those add to 102 because one notice was in both files at once (the counts overlapped; "neither" was computed
by subtraction). The archived file then covered notices posted only up to about Dec 18. Today, with a refreshed
archived file: 137 inactive since Dec 8, **136 in the archived file, 1 still active, 0 in both, 0 in neither**. The
50 were notices the weekly archive hadn't picked up yet, not lost notices.

## 3. D2 assessment

### Facts (measured)
- STORE_ALL_NOTICES=1 stores **every row of SAM.gov's active file, all industries** (71,619 rows today), not just
  construction. The code path is one line: the NAICS filter becomes "none". Customer matching still filters by each
  company's NAICS codes, so customers see the same matches.
- Isolated staging test (scratch schema, production import code, today's file, then dropped): first import of all
  71,619 rows took **21 s wall, 15 s CPU, +17 MB memory (peak 155 MB)**; the next-day re-import took **4.5 s**. Table
  **211 MB** (heap 107 MB, text 89 MB, indexes 15 MB), about **2.95 KB per notice**. Queries: a three-NAICS customer
  fetch of 5,107 rows took 302 ms; the import's id scan took 138 ms. Write-ahead log rose temporarily by about 170 MB.
- Row sizes in production now: full notices average 2.6 KB (median 1.9 KB, p95 5.7 KB, p99 11.5 KB, max 16.5 KB);
  stripped rows 1.3 KB. In the public file (raw JSON plus text): all industries average 4.4 KB (median 2.7, p95 15.6,
  p99 35.0); construction average 3.9 KB.
- Production web memory today: 125 to 145 MB. Database: 137 MB memory, CPU near zero.
- Only three places read public_notices in production code: the import, the prune, and the NAICS-indexed candidate
  query. No dashboard page reads it.

### Size projections (estimated; public_notices only; assumes D1's 180 days, about 1,070 new notices a day across
all industries and 155 a day for construction, from file counts plus 15% for notices already gone)

| | Now | Day 0 | 30 days | 90 days | 180 days | 365 days |
|---|---|---|---|---|---|---|
| A. All notices | 46 MB | 211 MB | 306 MB | 495 MB | 780 MB | 1.08 GB |
| B. Construction mode | 46 MB | 53 MB | 66 MB | 94 MB | 135 MB | 178 MB |
| D. Today (customer NAICS) | 46 MB | 43 MB | 53 MB | 72 MB | 101 MB | 132 MB |

Add about 30 MB for other tables and 70 to 250 MB of write-ahead log and vacuum overhead. Option A reaches about
1.3 to 1.5 GB of the 2 GB volume after a year, then grows about 0.6 GB a year (stripped rows are never deleted). The
volume would need to grow before year two; Hobby allows 5 GB.

### Cost (Railway Hobby: $0.15/GB-month storage, $10/GB-month RAM, $20/vCPU-month; current bill projected $12.91 this period)
- A: storage +$0.03 a month at first, about +$0.17 at one year; brief import memory and CPU, cents. Nightly backups get
  bigger: object storage at $0.015/GB-month times however many backups are kept (that number can't be determined
  from here). Estimated total **+$0.10 to $0.60 a month**.
- B: about +$0.02 to $0.10 a month. C: a scheduled staging job and its storage, about $0.50 to $2 a month (estimated).
  D: $0.
- Can't be determined accurately: backup retention count, whether Railway bills allocated or used volume space (both
  are cents here), and SAM.gov's future volume.

### Risks of A, checked
- Customer matching, onboarding, dashboards: unchanged results; candidate queries are indexed by NAICS (302 ms for 5,107
  rows). New accounts no longer wait for a targeted import of their codes.
- Scheduled imports and workers: first run about 21 s and +17 MB, then about 5 s a day; one import at a time (lock).
- Backups: bigger dumps; the daily restore test takes longer.
- Storage: fine for a year on 2 GB; needs watching after that.
- Availability: no new code; turning it off stops new non-customer rows, while existing rows stay (deleting them would
  be a separate cleanup).

### Options

| | A. STORE_ALL | B. Construction mode | C. Separate benchmark source | D. Keep as is |
|---|---|---|---|---|
| Coverage | Every notice still in the active file from the next import on, all industries | Every notice the frozen rule calls construction, plus customer codes | Construction, from public files, for the benchmark only | About 55% of construction notices |
| Cost | +$0.10 to $0.60 a month | +$0.02 to $0.10 a month | About $0.50 to $2 a month | $0 |
| Engineering | None (existing flag) | Small production code change, tests, deploy to main | Medium: daily snapshot job, own storage, export changes | None |
| Operational risk | Low (measured) | Low, but a production deploy | Low for production; more moving parts | None |
| Benchmark integrity | No protocol change: the export reads production's copy, as RUNBOOK says, with fuller coverage. Coverage changes on the switch date and the report says so | Same as A for construction | Protocol change (data source), applied the same way to H1 and H2 | Precision still fair; misses and supply understated |
| Historical recovery | Automatic for notices still in the active file (145 of the window's missing construction notices today, fewer each day); gone ones need the archive (3 found so far) | Same as A | Archive only | None |
| Long term | Grows about 0.6 GB a year after month six | Small | Separate system to maintain | Gaps stay |

Recovery facts (measured today): of the window's construction notices production didn't store, 145 are still in the
active file and would be picked up by the first import under A or B, with posted dates and text. Three window notices
(Dec 23) already left the active file without being stored; all three are in the archived file, 2 with text. Notices
that left both files can't be counted from any source, so the archive's completeness can't be proven. For the 137
notices production did see, the archive held 136 and the active file 1.

### Recommendation: A, now
It meets your preference (complete collection), costs cents a month, needs no code change, and its import cost was
measured. Every day it waits, more of the 145 recoverable window notices leave the active file. B is the
lowest-storage choice, but it needs a production code deploy, which is a bigger approval than a variable.
Recovering the 3 archived notices would mean writing archive rows into production (a historical backfill), which
needs the archive import code, so it is a separate decision. I'd skip it: 3 notices, reported as a gap.

### The exact approval to give

> I approve setting STORE_ALL_NOTICES=1 on the production web service (Railway project 885a9fe4, environment
> production, service web bcd683c3), once, while no import is running, with the same checks and verification as D1.
> This covers only that variable. It does not cover code changes, merges, a historical backfill from archived files,
> or a volume or plan change. If production database disk use passes 1.5 GB, stop and ask me.

## 4. D3: prepared
- `bench_supplemental/supplement.py`, `backend/scripts/bench_origin.py` (staging, BENCH_ORIGIN=1), and steps in
  `bench_supplemental/README.md`. Tested end to end on the rehearsal's synthetic data: the frozen-rule recomputation
  matched the primary score exactly (78.3% on 23 items), all 22 profiles were listed (including zero and fewer than
  five), and the synthetic notices were correctly flagged as development-encountered (leakage check).
- Amendments reconciled with synthetic examples through the actual frozen code (`bench_supplemental/amendments.py`):
  a new amendment id brings its procurement into the window (case C); a re-dated existing row is excluded by the
  database query although `select()` alone would keep it (case B). Both readiness statements were true of different
  cases. No frozen logic changed.
- The Jan 12 and Feb 2 scheduled tasks now run the supplemental steps after the primary results. No task was added.

## 5. D4: prepared
- Fixed 20% subset rule committed before any result (`bench_supplemental/d4.py`), blinded sheet builder, agreement
  report (raw agreement, by class, confusion table, Cohen's kappa, disagreements with both reasons, uncertain cases).
  Tested on synthetic data.
- The second judge is a new separate agent, run inside the scheduled task (no extra spending). It gets only the subset
  sheet and RUBRIC.md. Disagreements are shown side by side; primary results never change; any adjudication is by Mac,
  blind to which answer helps ConstructBid.

## 6. Remaining benchmark risks
1. Until A (or B) is applied, 45% of construction notices aren't stored, and window notices keep leaving the active file.
2. Notices that leave both public files can't be recovered or counted.
3. One primary AI judge, with a 20% second-judge subset from a similar model family.
4. The holiday weeks give a small H1 sample; segments under 10 recommended items can't be read.
5. Origin uses the earliest notice found, not proof; anything unclear is reported as undetermined.

## 7. No unrelated changes
Production: one variable on one service, one redeploy of the same commit. No code, merge, email, DNS, billing, price,
AI spend or database write. Staging: read-only audits and a scratch schema test (dropped); variables COLLECTION_AUDIT,
COLLECTION_AUDIT_STORAGE_ONLY and D2_PROBE are back to 0, STAGING_WALK stays 0. Both freezes verify (FROZEN-OK). The five
benchmark tasks remain enabled; two prompts gained the supplemental steps. One one-time follow-up was added for Jan 1.
