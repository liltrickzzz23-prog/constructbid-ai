"""Which matches to look at first. Runs after the recommendation engine and never changes what it said: it only decides
whether a "worth reviewing" match has enough evidence behind it to go on a short starting list, or is a less certain
match the contractor can reach with a filter. General rules, not tuned on any notice."""

from app.buckets import today_et
START_MAX = 10


def focus(rec, d, cd):
    """{tier: start | less_certain | "", score, why: [...], gaps: [...]} for matches still to review."""
    k = (rec or {}).get("key")
    if k not in ("strong", "review"): return {"tier": "", "score": 0, "why": [], "gaps": []}
    a = rec.get("assess") or {}; ch = a.get("checks") or []; g = rec.get("geo") or {}; v = rec.get("value") or {}
    regions = [str(r).lower() for r in cd.get("regions") or []]; anywhere = any(r in ("nationwide", "usa", "us", "all") for r in regions)
    why, gaps, s = [], [], 0
    tl = a.get("trade_label") or ""; services = bool(cd.get("services"))
    if tl.startswith("Direct"): s += 40; why.append("Direct match with your trade")
    elif tl.startswith("Close"): s += 30; why.append("Close match with your trade")
    else: gaps.append("Only part of the work matches what you list")
    if not services: gaps.append("Matched on your NAICS code only. Add the work you do to sharpen this"); s -= 15
    cls = g.get("class")
    if anywhere and g.get("state"): s += 18; place = True
    elif not regions: place = False; gaps.append("You haven't said where you work")
    elif cls == "in_area": s += 25; place = True; why.append("In your service area")
    elif cls == "adjacent": s += 8; place = False; gaps.append("In a neighboring state, not one you listed")
    else: place = False; gaps.append("The place of performance isn't clear" if cls in (None, "unknown") else "Outside your service area")
    el = a.get("eligibility")
    if el == "unconfirmed": s += 4; gaps.append("Confirm you qualify for the set-aside")
    elif el in ("blocked", "ineligible"): gaps.append("You may not be eligible")
    else: s += 14
    amt = v.get("high") or v.get("low") or 0; hi = cd.get("pref_max_value") or 0; lo = cd.get("pref_min_value") or 0; bond = cd.get("bonding_capacity") or 0; size_ok = True
    if amt:
        if bond and amt > bond: s -= 25; size_ok = False; gaps.append("Larger than your bonding")
        elif hi and amt > hi: s -= 12; size_ok = False; gaps.append("Larger than the jobs you prefer")
        elif lo and amt < lo: s -= 12; size_ok = False; gaps.append("Smaller than the jobs you prefer")
        else: s += 8; why.append("Within your size range") if (bond or hi or lo) else None
    if any(c.get("dim") == "travel" and c.get("status") == "check" for c in ch): s -= 10; gaps.append("Likely beyond your travel radius")
    if any(c.get("status") == "blocker" for c in ch): s -= 40; size_ok = False
    st = d.get("stage") or {}; due = d.get("due_date") or ""
    if st.get("accepting"): s += 10
    else: gaps.append("Not open for bids yet") if d.get("sam_notice_id") else None
    if due:
        from datetime import date
        try:
            n = (date.fromisoformat(due[:10]) - date.fromisoformat(today_et())).days
            if n >= 10: s += 6
            elif n < 3: s -= 20; gaps.append("Very little time left to bid")
        except Exception: pass
    start = k == "strong" or (tl[:6] in ("Direct", "Close ") and services and place and size_ok and el not in ("blocked", "ineligible"))
    return {"tier": "start" if start else "less_certain", "score": s + (30 if k == "strong" else 0), "why": why, "gaps": gaps}


def mark_start(rows):
    """The short list: the best few starting matches across the company's whole inventory."""
    best = sorted((r for r in rows if (r["rec"].get("focus") or {}).get("tier") == "start" and r.get("status") in (None, "", "new", "reviewing") and not r.get("closed")),
                  key=lambda r: (-r["rec"]["focus"]["score"], r.get("due_date") or "9999"))
    for i, r in enumerate(best): r["rec"]["focus"]["pick"] = i < START_MAX
    return rows
