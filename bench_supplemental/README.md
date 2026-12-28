# Supplemental benchmark reporting (D3) and second judge (D4)

Approved by Mac on Dec 28, 2026. Everything here sits OUTSIDE `benchmark/` on purpose: the frozen folder, its
scripts, rules, profiles, rubric, thresholds and primary results are not touched, and `verify_freeze_v2.py` still
checks them. Every script here writes new files only and refuses to overwrite.

## Order of work at report time (Jan 12 for H1, Feb 2 for H2)

1. Run the frozen pipeline exactly as `benchmark/RUNBOOK.md` says. Its output is the PRIMARY result. Finish it,
   commit it, and only then start the steps below.
2. Origin data (D3). On staging only: set `BENCH_ORIGIN=1` with the same `BENCH_FROM`/`BENCH_TO` (it can share the
   deploy with `BENCH_EXPORT=1`), redeploy, decode the `[BENCHORIGIN i/n]` lines (gzip + base64, like `[BENCHFIX]`)
   into `origin_<window>.json`, check the printed SHA, then set `BENCH_ORIGIN=0`. Read-only against production; it also
   reads SAM.gov's public active and archived files.
3. Collection gaps. Set `COLLECTION_AUDIT=1` (and `COLLECTION_AUDIT_STORAGE_ONLY=0`) on staging for the same deploy;
   save the `[COLLECT]` lines for the window days as `collection_gaps_<window>.json` (counts by NAICS and by day,
   pruned counts). Then set `COLLECTION_AUDIT=0`.
4. Supplemental report:
   `python bench_supplemental/supplement.py --window H1 --engine original --run <run.py output> --key <sample key>
   --judgments <judgments> --export <notices_h1.json> --origin origin_h1.json --gaps collection_gaps_h1.json
   --out bench_supplemental/results/supplemental_h1_original`
   (and `--engine v2 --primary <score_v2 report>` for the improved engine). For H1 run it for both engines.
5. Second judge (D4), below.
6. Commit the new files to improve-v2. The message to Mac gives the primary result first, then the supplemental
   segments, clearly labeled.

## D3: what the supplemental report contains

- Results under the exact frozen rules (the primary report, embedded unchanged, plus the same arithmetic recomputed
  as a cross-check; if the two differ, the primary stands and the difference is reported).
- Results by procurement origin: `in_window`, `pre_window` (amendments or later notices of procurements that started
  before the window), `development_encountered` (leakage), `undetermined`. The earliest stored notice is never taken
  as proof of the original date: `in_window` requires that production's copy, the active file and the FY2026 and
  FY2027 archived files were all checked and none holds an earlier notice, and that the notice has a solicitation
  number and no amendment marker. Otherwise it is `undetermined`.
- Coverage gaps by trade, missing and pruned records, all 22 profiles (no matched notices, zero recommendations,
  fewer than five), sample sizes, uncertain judgments, and limitations.

## Amendments: the reconciliation (`python bench_supplemental/amendments.py`)

Run on synthetic notices through the actual frozen code (the export's SQL date condition, `select()`, run.py's
`group()`):

| Case | What production stores | Exported? |
|---|---|---|
| A. New amendment notice id, base notice also in the window | Two rows, each with its own posted date | Both; one procurement |
| B. Same notice id modified in place, data re-dated into the window | posted_date column keeps the old date; data carries the new one | No: the SQL condition uses the column, so the row never reaches `select()` |
| B2. Same id, column inside the window, data re-dated after it | Same as B, the other way | No: `select()` reads the data date first |
| C. Older procurement (base before the window) with a new amendment id inside it | Two rows | Only the amendment: the procurement enters the window represented by its in-window notice |

So both readiness statements were right about different things: the section 4 sentence is case C (a new amendment
id brings its procurement into the later window), and the rehearsal sentence is case B (a re-dated existing row is
excluded by the database query although `select()` alone would keep it). In production, no notice posted since Dec 8 has a
data date that differs from its column (`posted_date_column_vs_data` is empty, Dec 28 audit), and every daily import
since Dec 16 reports 0 in-place updates, so case B has not happened in the benchmark period so far. The supplemental
report re-checks this at report time. The frozen logic is unchanged.

## D4: independent blind second judge

Procedure fixed Dec 28, 2026 (see `d4.py`), before any holdout result:
- Fixed 20% subset: the top-five stratum and the miss-candidate stratum are each ordered by SHA-256 of
  `ConstructBid-D4-v1|<window>|<pid>.<n>`, and the first ceil(20%) of each is taken. No judgment, label, rank or score
  is used.
- `python bench_supplemental/d4.py select <key> <primary judging sheet> bench_supplemental/results <window>` writes the
  subset sheet (lines copied verbatim from the primary blind sheet, with profile headers) and the subset list.
- Spawn a NEW, separate agent (no extra spending: same subscription, no paid API calls). Give it ONLY
  `d4_sheet_<window>.txt` and `benchmark/RUBRIC.md`, and ask for `<ref> <mark> <reason>` lines. It must not see the
  key, run files, engine labels or ranks, the primary judgments, expected results, development notes or this README.
- `python bench_supplemental/d4.py agree bench_supplemental/results <window> <primary judgments> <second judgments>`
  reports the number judged, raw agreement, agreement by class, the confusion table, Cohen's kappa (4 classes, and
  relevant vs not), disagreements with both reasons, uncertain cases, and limitations.

Disagreements (DISAGREEMENTS): the primary judgments and primary scores are never changed. Every disagreement is
listed with both marks and both reasons. Precision is ALSO shown recomputed with the second judge's marks on the
subset, side by side, never in place of the primary. If Mac wants an adjudicated figure, Mac (a person) decides each
disagreement from the rubric without seeing which judge said what or which answer helps ConstructBid, and the
adjudicated figure is reported as a third, labeled number. Nobody picks whichever judgment improves the result.

If a separate agent can't be used without spending, prepare the sheet and the subset list, commit them, and say
that the second judgment is pending.

Limitations: about 20% of a few hundred items is a small sample, so kappa has a wide margin. Both judges are AI models
of a similar family and can share blind spots, so agreement overstates reliability.
