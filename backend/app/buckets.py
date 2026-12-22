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

GROUPS = {
    "actionable": "Actionable: taking bids, fits your work, no known blocker",
    "uncertain": "Uncertain: not taking bids yet, place not stated, or too little information",
    "subcontract": "Subcontract leads: better pursued under a prime",
    "blocked": "Potentially blocked: a requirement you may not meet",
    "in_progress": "In progress: pursuing or submitted",
}

def insight_group(d, today=None):
    """Which kind of open lead this is, or None if it isn't an open lead (not a fit, closed, passed, done)."""
    b = bucket(d, today)
    if b in ("pursuing", "submitted"): return "in_progress"
    if b == "sub": return "subcontract"
    if b == "checkloc": return "uncertain"
    if b != "review": return None
    rec = d.get("rec") or {}; a = rec.get("assess") or {}
    k = rec.get("key")
    if k == "blocker" or a.get("eligibility") == "blocked": return "blocked"
    accepting = (d.get("stage") or {}).get("accepting")
    if k in ("strong", "review") and accepting is not False: return "actionable"
    return "uncertain"

def needs_eligibility_check(d):
    return ((d.get("rec") or {}).get("assess") or {}).get("eligibility") == "unconfirmed"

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
    g = {k: 0 for k in GROUPS}; ac_check = 0
    for d in items:
        k = insight_group(d, today)
        if k: g[k] += 1
        if k == "actionable" and needs_eligibility_check(d): ac_check += 1
    out["open_groups"] = g
    out["actionable_needs_eligibility_check"] = ac_check
    return out
