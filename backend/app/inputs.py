"""Which questions a contractor really has to answer for this bid, and which can wait. Classifies; it never answers for them.

place: need       shown first: the solicitation asks for it, or the proposal can't be finished without it
       extra      optional, folded away: makes the section stronger
       saved      already answered once for the company, shown as one line that can be opened and changed
       elsewhere  the same question is asked in another included section, so it is asked there only
when:  another answer that has to exist first (lead times only matter if something has a lead time)"""
import re

CLASS = {"signer": "company", "poc": "company", "uei": "company", "cage": "company", "years": "company", "employees": "company", "strengths": "company", "qc": "company", "safety_stats": "past projects and records",
         "quals": "certificates and licenses", "pm_name": "people", "super_name": "people", "super_full": "people", "staff_status": "people", "crew": "people", "qc_who": "people", "safety_lead": "people", "pm": "people",
         "duration": "schedule", "phases": "schedule", "before_work": "schedule", "long_lead": "schedule", "submittal_day": "schedule", "review_days": "schedule", "lead_plan": "schedule", "validity_days": "price", "price_basis": "price", "price_assume": "price", "wd_used": "price"}
WHEN = {"materials_status": ["materials"], "submittal_day": ["long_lead"], "review_days": ["long_lead"], "lead_plan": ["long_lead"], "super_full": ["super_name"], "staff_status": ["pm_name", "super_name"], "quals": ["pm_name", "super_name"],
        "subs_status": ["subs"], "sub_coord": ["subs"], "price_assume": ["price_basis"]}
KEEP_ASKING = {"quals", "pm_name", "super_name", "safety_stats"}                      # never folded away as "already answered": they go out of date


def _need(q, base, sec, req, ev):
    i = q["id"]
    if q["required"] or i.startswith(("plan_", "rel_")): return True
    must = bool(sec.get("required"))
    if i == "wd_used": return any("wage" in (x.get("text") or "").lower() or "davis" in (x.get("quote") or "").lower() for x in req["items"] if x["source"] != "missing")
    if i in ("pm_name", "super_name"): return must or bool(re.search(r"personnel|superintendent|project manager|resume|staff", ev))
    if i == "phases": return must or "schedule" in ev
    if i in ("qc", "qc_who"): return must and base == "quality"
    if i in ("safety_lead", "hazards"): return must and base == "safety"
    if i == "subs": return must and base == "subcontracting"
    if i == "pm": return must and base == "management"
    if i == "site_visit_done": return any(x["cat"] == "site_visit" and x["source"] != "missing" and re.search(r"mandatory|must attend|required", x.get("quote") or "", re.I) and not re.search(r"not mandatory", x.get("quote") or "", re.I) for x in req["items"])
    return False


def place(guid, sections, req, answers, saved=()):
    """Adds place, cls, when and at to every question. guid: {section key: guidance dict}, changed in place."""
    from app.propgen import base_key
    A = {k for k, v in (answers or {}).items() if str(v or "").strip()}; ev = " ".join(((x.get("text") or "") + " " + (x.get("quote") or "")).lower() for x in req["items"] if x["cat"] == "evaluation" and x["source"] != "missing")
    inc = [s for s in sections if s.get("included", True)]; own = {}
    for s in inc:
        for q in (guid.get(s["key"]) or {}).get("questions") or []: own.setdefault(q["id"], (s["key"], s.get("title") or ""))
    for s in sections:
        base = base_key(s["key"], s.get("title", ""))
        for q in (guid.get(s["key"]) or {}).get("questions") or []:
            i = q["id"]; q["cls"] = CLASS.get(i, "how you will do the work" if not i.startswith("rel_") else "past projects and records"); q["when"] = WHEN.get(i) or []
            first = own.get(i)
            if first and first[0] != s["key"] and s.get("included", True): q["place"] = "elsewhere"; q["at"] = {"key": first[0], "title": first[1]}
            elif i in A and i in saved and i not in KEEP_ASKING: q["place"] = "saved"
            else: q["place"] = "need" if _need(q, base, s, req, ev) else "extra"
        g = guid.get(s["key"]) or {}; skip = {q["q"] for q in g.get("questions") or [] if q["place"] != "need"}
        if g.get("missing"): g["missing"] = [m for m in g["missing"] if m.replace(" (needed)", "") not in skip]     # "still needed" lists only what is needed
    return guid


def counts(guid, sections, answers):
    """Boxes on the included sections: every one there is, the ones shown first, and the ones already filled from the company."""
    A = {k for k, v in (answers or {}).items() if str(v or "").strip()}; ids = {}; shown = 0; every = 0; saved = 0; extra = 0; waiting = 0
    for s in sections:
        if not s.get("included", True): continue
        for q in (guid.get(s["key"]) or {}).get("questions") or []:
            every += 1
            if q["place"] == "elsewhere": continue
            if q["place"] == "saved": saved += 1; continue
            if q["when"] and not (set(q["when"]) & A): waiting += 1; continue
            if q["place"] == "need": shown += 1
            else: extra += 1
    return {"all": every, "first": shown, "optional": extra, "saved": saved, "waiting": waiting}
