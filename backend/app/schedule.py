"""Schedule dependencies in the contractor's own plan. Works out what must happen by when for the plan to hold, and says
what is still unknown. It never supplies a duration, an approval date or a review time the contractor or source didn't."""
import re
from app import consistency as CK

BASIS = [("approval", r"after (?:the )?(?:government |agency |final |shop drawing |submittal |product data )*(?:approval|approved submittals?|review)|submittal approval|\bARO approval\b|once approved|from approval"),
         ("ntp", r"after (?:the )?(?:notice to proceed|NTP)|from (?:notice to proceed|NTP)"), ("award", r"after (?:contract )?award|from award"),
         ("order", r"after (?:the |our |receipt of )*(?:order|PO|purchase order)|\bARO\b|from order"), ("quote", r"after (?:quote|quotation) acceptance")]
BASIS_WORDS = {"approval": "submittal approval", "ntp": "notice to proceed", "award": "contract award", "order": "the order", "quote": "accepting the quote"}
STAGE = [("ntp", r"notice to proceed|\bNTP\b"), ("design", r"\bdesign\b|engineering|shop drawings?"), ("submittals", r"submittals?|product data"), ("review", r"(?:government|agency|owner|COR) review|approval"),
         ("procurement", r"procure\w*|order\w*|fabricat\w*|lead time"), ("delivery", r"deliver\w*|receive (?:material|equipment)"), ("access", r"site access|badg\w*|base access|mobiliz\w*"),
         ("work", r"install\w*|replac\w*|roof\w*|demoli\w*|remov\w*|construct\w*|paint\w*|pav\w*|excavat\w*|rough-?in|build"), ("inspection", r"inspect\w*|test and balance|testing"),
         ("commissioning", r"commission\w*|start-?up"), ("closeout", r"close-?out|punch ?list|demobiliz\w*|as-?built")]
RANK = {k: n for n, (k, _) in enumerate(STAGE)}
LAB = {"ntp": "Notice to proceed", "design": "Design", "submittals": "Submittals", "review": "Government review", "procurement": "Material order", "delivery": "Delivery", "access": "Site access", "work": "Installation", "inspection": "Inspection", "commissioning": "Commissioning", "closeout": "Closeout"}
STOP = {"and", "the", "for", "with", "new", "about", "weeks", "week", "days", "months", "after", "approval", "submittal", "from", "lead", "time", "units", "unit", "system", "materials", "material"}


def stage_of(nm):
    hits = [k for k, p in STAGE if re.search(r"\b(?:" + p + r")", nm, re.I)]
    # "submittals, material order and mobilization" is preparation; "roof replacement" is work
    return ("work" if "work" in hits and not re.match(r"\s*(?:submittal|design|procure|order|mobiliz)", nm, re.I) else hits[0]) if hits else ("work" if nm else "")


def items(txt):
    out = []
    for x in re.split(r"[;\n]", txt or ""):
        x = x.strip(" .-\u2022")
        if not x: continue
        d = CK._days(x); b = next((k for k, p in BASIS if re.search(p, x, re.I)), "")
        nm = re.sub(r"[,:(]?\s*(?:about |approximately |~|lead time (?:of |is )?)*(?:\d+(?:\.\d+)?|" + "|".join(CK.W) + r")(?:\s*(?:to|-)\s*\d+)?\s*(?:calendar |working |business )?(?:day|week|month)s?\b.*$", "", x, flags=re.I).strip(" ,:-") or x
        out.append({"name": nm, "days": d, "basis": b, "text": x})
    return out


def timeline(txt):
    day = 1; out = []
    for nm, d in CK.phases(txt): out.append({"name": nm, "days": d, "start": day if day else None, "stage": stage_of(nm)}); day = day + d if day and d else 0
    return out


def _num(s):
    m = re.search(r"\d+", str(s or "")); return int(m.group(0)) if m else None


def _cap(s): return s[:1].upper() + s[1:]


SOL_STAGES = [("access", r"base access|badg(?:e|ing)|security (?:escort|clearance)|visitor (?:control|pass)", "site access or badging"), ("review", r"submittals?", "submittals and their review"), ("commissioning", r"commission(?:ing|ed)|start-?up", "commissioning or start-up"),
              ("design", r"design[- ]build|shop drawings?|engineered drawings?|stamped", "design or shop drawings"), ("inspection", r"test and balance|\bTAB\b|final inspection|pre-?final", "testing or inspection"), ("closeout", r"as-?built|O&M manuals?|operation and maintenance manuals?|close-?out", "closeout documents"), ("permit", r"\bpermits?\b", "permits"), ("outage", r"(?:utility|power|water|service) (?:outage|shut-?down|interruption)", "utility outages")]


_SEASON = r"summer|winter|spring break|school (?:year|break|holiday|is out)|when school|semester|academic|heating season|cooling season|off[- ]season"
CALENDAR = re.compile(r"[^.]*\b(?:(?:during|within|over|limited to|only in) (?:the )?(?:summer|winter|spring)(?: break| recess| months| season)?|(?:while|when) (?:school|classes) (?:is|are) (?:not in session|out)|(?:outside|before|after) (?:the )?(?:school year|heating season|cooling season))\b[^.]*\.?", re.I)


def uncovered(A, sol_text=""):
    """Activities the solicitation names that the contractor's schedule answers never mention. No duration is suggested."""
    mine = " ".join(str(A.get(k) or "") for k in ("phases", "long_lead", "lead_plan", "before_work")); same = dict(STAGE)
    if not (A.get("phases") or "").strip(): return []
    return [lab for k, p, lab in SOL_STAGES if re.search(p, sol_text or "", re.I) and not re.search(p + ("|" + same[k] if k in same else "") + ("|submittal" if k == "review" else r"|\boutages?\b|shut-?down" if k == "outage" else ""), mine, re.I)]


def analyze(A, sol_text=""):
    """{items, rows, findings}. findings: {kind, level: open|note, text, field}."""
    A = {k: str(v or "").strip() for k, v in (A or {}).items()}; T = timeline(A.get("phases")); L = items(A.get("long_lead")); F = []; rows = []
    submit = _num(A.get("submittal_day")); review = _num(A.get("review_days"))
    m = re.search(r"(?:government|contracting officer|COR|agency)[^.]{0,80}?\b(?:review|return|respond|act)\w*[^.]{0,60}?\bwithin\s+(\d+)\s*(?:\(\d+\)\s*)?(?:calendar |working |business )?days|submittals?[^.]{0,80}?(?:review(?:ed)?|returned|approv\w+)[^.]{0,40}?\bwithin\s+(\d+)\s*(?:\(\d+\)\s*)?(?:calendar |working |business )?days", sol_text or "", re.I)
    stated = int(m.group(1) or m.group(2)) if m else None
    plan = A.get("lead_plan")
    work = [t for t in T if t["stage"] == "work" and t["start"]]
    work = [t for t in work if not re.match(r"\s*(?:demoli|remov|tear|strip|abat|dismantl|disconnect)", t["name"], re.I)] or work      # taking the old out doesn't wait for the new
    for it in L:
        words = {w for w in re.findall(r"[a-z]{4,}", it["name"].lower())} - STOP
        need = next((t for t in work if words & set(re.findall(r"[a-z]{4,}", t["name"].lower()))), None) or (work[0] if work else None)
        r = {"name": _cap(it["name"]), "lead_days": it["days"], "basis": it["basis"], "basis_label": BASIS_WORDS.get(it["basis"], ""), "needed_day": need["start"] if need else None, "needed_for": need["name"] if need else "", "approval_by": None, "status": "unknown", "note": ""}
        if not it["days"]:
            F.append({"kind": "leadq", "level": "open", "field": "long_lead", "text": f"You listed {it['name']} without saying how long it takes. Ask your supplier for the lead time and what starts the clock."}); r["note"] = "Lead time not given"; rows.append(r); continue
        wk = f"{it['days']} days"
        if not it["basis"]:
            F.append({"kind": "basis", "level": "open" if not plan else "note", "field": "long_lead", "text": f"{_cap(it['name'])} takes {wk}, but from when? Say whether that is after submittal approval, after you order, or after notice to proceed."}); r["note"] = "What starts the clock isn't given"
        if not need:
            F.append({"kind": "leadp", "level": "open" if not plan else "note", "field": "phases", "text": f"{_cap(it['name'])} takes {wk}{' after ' + BASIS_WORDS[it['basis']] if it['basis'] else ''}. Add your phases so the schedule can be checked against it."}); rows.append(r); continue
        s = need["start"]
        if it["basis"] == "approval":
            by = s - it["days"]; r["approval_by"] = by
            base = f"\u201c{need['name']}\u201d starts on day {s} and {it['name']} takes {wk} after submittal approval, so approval is needed by about day {by}."
            if by < 1:
                r["status"] = "late"; F.append({"kind": "lead", "level": "open" if not plan else "note", "field": "phases", "text": f"\u201c{need['name']}\u201d starts on day {s}, but {it['name']} takes {wk} after submittal approval. Even approval on the first day would be too late. Move that phase or find a faster supplier."})
            elif submit and (review or stated):
                rv = review or stated; ap = submit + rv; ok = ap <= by; r["status"] = "ok" if ok else "late"; r["note"] = f"Submitted day {submit}, review {rv} days, approved about day {ap}"
                if not ok: F.append({"kind": "lead", "level": "open" if not plan else "note", "field": "lead_plan", "text": base + f" You plan to submit on day {submit} and allow {rv} days for review, which gives approval about day {ap}, {ap - by} day{'s' if ap - by != 1 else ''} late. Adjust the phases or say how you will cover the gap."})
                elif review and stated and review < stated: F.append({"kind": "review", "level": "note", "field": "review_days", "text": f"You allow {review} days for government review, but the notice text says {stated}."})
            else:
                r["status"] = "unknown"; miss = [x for x, v in (("the day you will submit it", submit), ("how long the government's review takes", review or stated)) if not v]
                r["note"] = "Not yet known: " + " and ".join(miss)
                F.append({"kind": "lead", "level": "open" if not plan else "note", "field": "submittal_day" if not submit else "review_days", "text": base + " Not known yet: " + " and ".join(miss) + "." + ("" if plan else " Add them, or say how the schedule handles it.")})
        elif it["basis"] in ("ntp", "order", "award", "quote"):
            arrive = it["days"] + 1; late = arrive > s; r["status"] = "late" if late and it["basis"] == "ntp" else "unknown" if it["basis"] != "ntp" else "ok"; r["note"] = f"Arrives about day {arrive}" if it["basis"] == "ntp" else ""
            if it["basis"] == "ntp" and late: F.append({"kind": "lead", "level": "open" if not plan else "note", "field": "lead_plan", "text": f"{_cap(it['name'])} arrives about day {arrive}, but \u201c{need['name']}\u201d starts on day {s}. Say how the schedule handles that, or adjust the phases."})
            elif it["basis"] == "order": r["note"] = f"Order by about day {max(1, s - it['days'])}" if s > it["days"] else "Must be ordered before notice to proceed"; F.append({"kind": "order", "level": "note" if s > it["days"] or plan else "open", "field": "lead_plan", "text": (f"To start \u201c{need['name']}\u201d on day {s}, {it['name']} has to be ordered by about day {s - it['days']}. If you need submittal approval before ordering, approval is needed by then too." if s > it["days"] else f"{_cap(it['name'])} takes {wk} after the order, but \u201c{need['name']}\u201d starts on day {s}. It would have to be ordered before notice to proceed.")})
            elif it["basis"] == "award": F.append({"kind": "award", "level": "note", "field": "long_lead", "text": f"The {wk} for {it['name']} run from award, but your phases count from notice to proceed. The gap between the two isn't known, so don't treat it as extra time."})
        rows.append(r)
    seq = [(t["name"], RANK[t["stage"]], t["stage"]) for t in T if t["stage"]]
    for (a, ra, ka), (b, rb, kb) in zip(seq, seq[1:]):
        if ra > rb and {ka, kb} & {"commissioning", "closeout", "inspection", "design", "submittals"} and not (ka == "inspection" and kb == "work"):
            F.append({"kind": "order_" + ka + kb, "level": "open", "field": "phases", "text": f"\u201c{a}\u201d is listed before \u201c{b}\u201d. Check the order of your phases, or confirm that it's right."})
    late = [t["name"] for t in T if not t["days"]]
    if T and late and len(late) < len(T): F.append({"kind": "nodur", "level": "note", "field": "phases", "text": "No duration for " + ", ".join(f"\u201c{x}\u201d" for x in late[:3]) + ", so days after it can't be worked out."})
    cal = CALENDAR.search(" ".join((sol_text or "").split())); words = " ".join(str(A.get(k) or "") for k in ("phases", "lead_plan", "before_work", "long_lead"))
    if cal and T and not re.search(_SEASON, words, re.I):
        F.append({"kind": "calendar", "level": "open", "field": "before_work", "text": f"The solicitation limits when the work can happen: \u201c{cal.group(0).strip()[:200]}\u201d. Your schedule counts days from notice to proceed and doesn't say how they fit. Add it to what has to happen before you start, or to your phases."})
    end = T[-1]["start"] + T[-1]["days"] - 1 if T and T[-1]["start"] and T[-1]["days"] else 0; allow = re.search(r"(\d{2,4})\s*(?:\(\d+\)\s*)?calendar days", sol_text or "", re.I)
    if end and allow and end == int(allow.group(1)): F.append({"kind": "noslack", "level": "note", "field": "phases", "text": f"Your phases use all {end} days allowed. There is no room for a late delivery or bad weather."})
    un = uncovered(A, sol_text)
    if un: F.append({"kind": "uncovered", "level": "note", "field": "phases", "text": "The solicitation mentions " + (", ".join(un[:-1]) + " and " + un[-1] if len(un) > 1 else un[0]) + ", but your schedule answers don't. Say where " + ("they fit" if len(un) > 1 else "it fits") + ", or that " + ("they don't" if len(un) > 1 else "it doesn't") + " affect your days."})
    return {"items": rows, "phases": T, "findings": F, "review_stated": stated, "uncovered": un}


def prose(A, sol_text=""):
    """Sentences for the schedule section. A dependency is stated as a condition, never as a date that is settled."""
    out = []
    for r in analyze(A, sol_text)["items"]:
        if r["basis"] == "approval" and r["approval_by"] and r["approval_by"] >= 1:
            out.append(f"- {r['name']}: {r['lead_days']} days after submittal approval. Starting \u201c{r['needed_for']}\u201d on day {r['needed_day']} depends on approval by about day {r['approval_by']}.")
        elif r["lead_days"]: out.append(f"- {r['name']}: {r['lead_days']} days" + (f" after {r['basis_label']}" if r["basis_label"] else "") + ".")
        else: out.append(f"- {r['name']}: [[ADD: lead time and what starts the clock]]")
    return out
