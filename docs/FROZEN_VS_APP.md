# Frozen improved engine vs. the app today (Dec 26)

The frozen engine (63350a6, snapshot 3aedc559…5d373, 43 files) is not changed. `benchmark/verify_freeze_v2.py`
prints FROZEN-OK after every commit of this cycle. This lists where the running app now behaves differently, so the
Feb 2 results can be read correctly. Files changed since the freeze in backend/app: assess.py, database.py, main.py,
notify.py, propgen.py (new), proposal.py, routes_ops.py, routes_v3.py. Unchanged: engine.py, recommend.py, trades.py,
geo.py, ingest.py, sync.py, buckets.py, checklist.py.

| Area | Frozen engine | App now | Can it change a recommendation? |
|---|---|---|---|
| Bonding amount without "single project" or "aggregate" wording | Ignored; the bonding answer said "doesn't state a bonding requirement" | Read as a bonding requirement of unknown type; "check" when above the profile | No. It is never a blocker. It can turn eligibility from "no known barrier" to "unconfirmed" |
| Aggregate-only bonding, bid/performance/payment bond mentions with no amount | Ignored | "Check" with the notice sentence | No (never a blocker); eligibility label can become "unconfirmed" |
| Company copy of a notice with no text | Judged with no text | Judged with the stored notice's text (list, panel, checklist, proposals, notifications) | Yes. Example: NIH MACC for a $2M-bonded company went from Strong to Blocker ($3M small business minimum). The benchmark export reads the stored notices directly, so the frozen run already sees the text there |
| /analyze with no AI configured | 502 | 200 with the rule-based reading | No |
| Proposals, notifications, UI, status model | n/a | Rewritten | No: they don't feed the recommendation |
