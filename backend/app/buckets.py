"""One definition of which list each opportunity belongs to. The opportunity list, Today, Insights, the calendar,
alerts and digests all read these, so their counts agree.

base_bucket ignores the company's own status (pursuing, passed...). The browser applies the status on top, so marking
a record Pursuing moves it at once without waiting for the server."""
from datetime import datetime, timezone, timedelta

try:
    from zoneinfo import ZoneInfo
    ET = ZoneInfo("America/New_York")
except Exception:            # pragma: no cover
    ET = timezone(timedelta(hours=-5))

NOT_A_FIT = {"ineligible", "outside", "weak"}
RELEVANT = {"review", "pursuing", "submitted", "sub", "checkloc"}   # what Insights and Today describe
LABELS = {"review": "To review", "pursuing": "Pursuing", "submitted": "Submitted", "sub": "Subcontract leads",
          "checkloc": "Location not stated", "passed": "Passed", "notfit": "Not a fit", "closed": "Closed", "done": "Won or lost"}

def today_et():
    return datetime.now(ET).date().isoformat()

def is_closed(d, today=None):
    """Closed means the deadline has passed (Eastern time, where federal deadlines are usually set), the notice looks
    cancelled, or the engine marked it closed."""
    today = today or today_et()
    st = d.get("stage") or {}
    rec = d.get("rec") or {}
    due = (d.get("due_date") or "")[:10]
    return bool(rec.get("key") == "closed" or st.get("cancelled") or (st.get("open") is False and st.get("accepting"))
                or (due and due < today))

def base_bucket(d, today=None):
    if is_closed(d, today): return "closed"
    k = (d.get("rec") or {}).get("key")
    if k in NOT_A_FIT: return "notfit"
    if k == "noloc": return "checkloc"
    if k == "sub": return "sub"
    return "review"

def bucket(d, today=None):
    s = d.get("status") or "new"
    if s in ("pursuing", "submitted", "passed"): return s
    if s in ("won", "lost"): return "done"
    return base_bucket(d, today)

def summary(items, today=None):
    """Counts by list, plus the recommendation mix inside To review. Every count on every page comes from here."""
    out = {k: 0 for k in LABELS}
    mix = {"strong": 0, "review": 0, "watch": 0, "blocker": 0}
    for d in items:
        b = bucket(d, today); out[b] += 1
        if b == "review":
            k = (d.get("rec") or {}).get("key")
            if k in mix: mix[k] += 1
    out["all"] = len(items)
    out["relevant_open"] = sum(out[k] for k in RELEVANT)
    out["to_review_mix"] = mix
    return out
