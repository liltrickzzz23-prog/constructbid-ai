"""Proposal preparation: requirement review, section plan, deterministic drafting, review checks and Word export.

Rules (Mac's Dec 24 assignment):
- Every statement about the company comes from information the contractor entered (company profile, Library
  entries, past performance records) or is left as a visible marker for them to fill in or confirm.
- Markers: [[ADD: ...]] = missing information the contractor must write. [[CONFIRM: ...]] = a statement that needs
  the contractor's approval before it can be submitted. The review lists every marker still in the text.
- Solicitation requirements are shown only with the notice's own words (quote) or as "not found in the notice text".
- Nothing here calls an AI service, signs, submits, or sends anything. Uploaded documents are never read here.
"""
import re, io
from datetime import date, datetime

MARK = re.compile(r"\[\[(ADD|CONFIRM):\s*([^\]]+?)\]\]")

# ---------------------------------------------------------------- requirement review
FORMS = [
    (r"\bSF[\s-]*1442\b", "SF 1442 (Solicitation, Offer and Award, construction)", True),
    (r"\bSF[\s-]*1449\b", "SF 1449 (Solicitation/Contract/Order for Commercial Products and Services)", True),
    (r"\bSF[\s-]*33\b", "SF 33 (Solicitation, Offer and Award)", True),
    (r"\bSF[\s-]*18\b", "SF 18 (Request for Quotations)", True),
    (r"\bSF[\s-]*24\b|\bbid bond\b|\bbid guarantee\b", "Bid guarantee (bid bond, SF 24)", True),
    (r"\bSF[\s-]*25A?\b|\bperformance and payment bonds?\b|\bpayment and performance bonds?\b", "Performance and payment bonds (SF 25 / SF 25A, after award)", False),
    (r"\bSF[\s-]*30\b|acknowledg\w* (receipt of )?(all )?amendments?", "Amendment acknowledgment (SF 30 or as the notice says)", True),
    (r"52\.204-24|52\.204-26|52\.212-3|representations and certifications|reps (and|&) certs", "Representations and certifications (FAR 52.204-24/26, 52.212-3)", False),
    (r"past performance questionnaire|\bPPQ\b", "Past performance questionnaires", False),
    (r"bid schedule|price schedule|schedule of (prices|items)|\bCLINs?\b", "Price or bid schedule (CLINs)", False),
    (r"subcontracting plan", "Subcontracting plan", False),
    (r"\bsafety plan\b|accident prevention plan|\bAPP\b", "Safety or accident prevention plan", False),
    (r"wage determination", "Wage determination (pricing must use it)", False),
]
EVAL = [
    (r"lowest price technically acceptable|\bLPTA\b", "Lowest price technically acceptable: the lowest-priced offer that meets every technical requirement wins"),
    (r"best value|trade-?off", "Best value / trade-off: technical merit and past performance can outweigh a lower price"),
    (r"lowest (responsive,? )?(and )?responsible (bidder|offeror)|sealed bid", "Sealed bid / lowest responsible bidder: price decides among responsive bids"),
    (r"past performance will be (considered|evaluated)|past performance is (a|an) (evaluation )?factor", "Past performance is evaluated"),
    (r"technical (approach|capability|acceptability) (will|shall) be", "Technical approach or capability is evaluated"),
    (r"price (will|shall) be evaluated", "Price is evaluated"),
]
VOLUMES = re.compile(r"\b(volume\s+(?:[ivx]+|\d+)\s*[-:–]?\s*[a-z][a-z ,&/]{2,40}|(?:technical|price|cost|management|past performance) (?:volume|proposal)|factor\s+\d+\s*[-:–]\s*[a-z][a-z ,&/]{2,40})", re.I)
SUBMIT = [
    (r"(submit|send|e-?mail)\w*[^.]{0,80}?\b([\w.+-]+@[\w-]+(?:\.[\w-]+)+)", "By email"),
    (r"\bPIEE\b|piee\.eb\.mil", "Through PIEE (Procurement Integrated Enterprise Environment)"),
    (r"submitted (electronically )?(through|via|in) (sam\.gov|the sam)", "Through SAM.gov"),
    (r"hand[- ]?deliver|hand[- ]?carried|sealed envelope", "Hard copy (hand delivery or mail)"),
    (r"(fedconnect|bonfire|eva\b|emma\b|jaggaer|wawf)", "Through an agency portal named in the notice"),
]
DISQ = re.compile(r"[^.]{0,160}\b(will not be (considered|accepted|evaluated)|shall be (rejected|deemed non-?responsive)|non-?responsive|late (proposals?|quotes?|offers?|bids?)|partial (proposals?|quotes?|offers?|bids?) (will|shall) not|failure to [^.]{3,80}(will|shall|may) (result|render|be))[^.]{0,160}\.", re.I)
AMEND = re.compile(r"\bamendment\s*(?:no\.?\s*)?(0*\d{1,4})\b", re.I)


def _sent(text, i, j):
    a = max(text.rfind(". ", 0, i), text.rfind("\n", 0, i)) + 1
    b = text.find(". ", j); b = len(text) if b < 0 else b + 1
    return " ".join(text[a:b].split())[:300]


def _clock(raw):
    h, mi = int(raw[11:13]), raw[14:16]; ap = "PM" if h >= 12 else "AM"; h = h % 12 or 12
    from app import events as E
    zone = E.zone_name(raw)
    return f"{h}:{mi} {ap} {zone + ' time' if zone else '(time zone as the notice states)'}"


_ACRO = {"NASA", "USACE", "NAVFAC", "NAVSEA", "FEMA", "USDA", "USAF", "NOAA", "NIST", "DISA", "DHHS", "HUD", "USCG", "NCR", "PBS", "GSA", "NIH", "FBI", "DLA", "FAA", "EPA", "US", "CEU", "VISN", "DHS", "BLM", "DCMA", "USGS", "NPS", "FDA", "CDC"}
_SMALL = {"of", "and", "the", "for", "on", "in", "to", "at"}
_SHORT = {"air", "bay", "sea", "new", "old", "law", "war", "san", "los", "las", "el", "la", "de", "st", "ft", "mt", "key", "red", "oak", "one", "two", "aid", "tax", "job", "arm", "big", "a"}
_PLAIN = {"endist": "Engineer District", "endiv": "Engineer Division", "cmd": "Command", "ctr": "Center", "div": "Division", "dist": "District", "sys": "Systems", "eng": "Engineering", "contr": "Contracting", "ofc": "Office", "off": "Office", "govt": "Government", "natl": "National", "dept": "Department", "reg": "Region", "acq": "Acquisition", "mgmt": "Management", "admin": "Administration", "svcs": "Services", "svc": "Service"}


def _part(t):
    """One level of a SAM.gov agency path in ordinary capitals, or '' when it is only codes."""
    t = re.sub(r"\s*\([^)]*\d[^)]*\)\s*$", "", (t or "").strip())                                      # (36C246), (30000)
    t = re.sub(r"^(?:[A-Z]{1,2}\d[A-Z0-9]{2,4}|\d{3,6})\s*[- ]\s*(?=\S)", "", t).strip()               # W2SD, FA4800, 246-
    m = re.match(r"(?i)^(.+), (department|dept|administration|bureau|office) of( the)?$", t)
    if m: t = f"{m.group(2)} of{m.group(3) or ''} {m.group(1)}"
    m = re.match(r"(?i)^endist\s+(.+)$", t)
    if m: return f"U.S. Army Corps of Engineers, {m.group(1).title()} District"
    if re.match(r"(?i)navfac(syscom)?\b", t): return ("Naval Facilities Engineering Systems Command " + re.sub(r"(?i)^navfac(syscom)?\s*|\bcmd\b", "", t).title().replace("Navfac", "")).strip()
    ws = t.split()
    def code(x): return x.isalpha() and x.upper() not in _ACRO and x.lower() not in _SMALL and x.lower() not in _PLAIN and ((len(x) <= 3 and x.lower() not in _SHORT) or (len(x) <= 4 and not re.search(r"[aeiouy]", x, re.I)))
    if not ws or any(code(x) for x in re.split(r"[^A-Za-z0-9]+", t)) or all(re.search(r"\d", w) for w in ws): return ""
    out = [w if w.upper() in _ACRO else _PLAIN[w.lower()] if w.lower() in _PLAIN else w.lower() if w.lower() in _SMALL and i else "-".join(x.capitalize() for x in w.split("-")) for i, w in enumerate(ws)]
    return re.sub(r"^US ", "U.S. ", " ".join(out))


def agency_name(a):
    """Who a letter is addressed to, from a SAM.gov agency path: the buying office when its name is readable, with its agency.
    'VETERANS AFFAIRS, DEPARTMENT OF...246-NETWORK CONTRACTING OFFICE 6 (36C246)' -> 'Network Contracting Office 6, Department of Veterans Affairs'."""
    if a and re.search(r"[a-z]", a) and "." not in a.replace("U.S.", "US"): return a.strip()      # already written the way people write it
    ps = [p.strip() for p in (a or "").split(".") if p.strip()]; names = [n for n in dict.fromkeys(_part(p) for p in ps) if n]
    if not names: return ""
    top = next((n for n in names if n != "Department of Defense"), names[0]); last = names[-1]
    if last.isupper() and last == "".join(w[0] for w in top.split() if w[0].isupper()): return f"{top} ({last})"
    return last if last == top or top.lower() in last.lower() or last.startswith(("U.S. Army Corps", "Naval Facilities")) else f"{last}, {top}"


def requirement_review(o, cd, rec, pub=None, text="", today=None):
    """What the solicitation asks for, each item with its source. Only what the evidence shows."""
    today = today or date.today()
    text = text or ""
    a = (rec or {}).get("assess") or {}
    out = {"title": o.get("title") or "", "sol_number": o.get("sam_sol_number") or "", "agency": o.get("agency") or "",
           "notice_url": f"https://sam.gov/opp/{o['sam_notice_id']}/view" if o.get("sam_notice_id") else "",
           "text_available": bool(text.strip())}
    raw = o.get("response_deadline_raw") or o.get("deadline_raw") or ""
    due = (o.get("due_date") or "")[:10]
    days = (date.fromisoformat(due) - today).days if due else None
    out["deadline"] = {"date": due, "raw": raw, "days_left": days, "source": "verified" if due else "missing",
                       "text": (f"Due {date.fromisoformat(due).strftime('%a, %b %-d, %Y')}" + (f" at {_clock(raw)}" if len(raw) >= 16 and raw[10:11] == "T" else "")) if due else "No deadline is published. Check the notice."}
    ams = {}
    for m in AMEND.finditer(text):
        n = int(m.group(1))
        if 0 < n < 1000 and n not in ams: ams[n] = _sent(text, m.start(), m.end())
    out["amendments"] = [{"number": f"{n:04d}", "quote": q} for n, q in sorted(ams.items())][:12]
    subs = []
    for pat, lab in SUBMIT:
        m = re.search(pat, text, re.I)
        if m:
            extra = m.group(2) if lab == "By email" and m.lastindex and m.lastindex >= 2 else ""
            subs.append({"text": lab + (f" to {extra}" if extra else ""), "quote": _sent(text, m.start(), m.end()), "source": "notice_text"})
    for r in ((pub or {}).get("requirements") or []):
        if r.get("category") == "submission_instructions" and r.get("quote") and r["quote"][:40] in text:
            subs.append({"text": r.get("text", "")[:200], "quote": r["quote"][:300], "source": "ai"})
    out["submission"] = subs
    vols, seen = [], set()
    for m in VOLUMES.finditer(text):
        name = " ".join(m.group(1).split()).strip(" -:–").title()
        k = name.lower()[:24]
        if k in seen: continue
        seen.add(k); vols.append({"name": name, "quote": _sent(text, m.start(), m.end()), "source": "notice_text"})
    out["sections_required"] = vols[:12]
    forms = []
    for pat, name, sig in FORMS:
        m = re.search(pat, text, re.I)
        if m: forms.append({"name": name, "signature": sig, "quote": _sent(text, m.start(), m.end()), "source": "notice_text"})
    out["forms"] = forms
    ev = []
    for pat, lab in EVAL:
        m = re.search(pat, text, re.I)
        if m: ev.append({"text": lab, "quote": _sent(text, m.start(), m.end()), "source": "notice_text"})
    for r in ((pub or {}).get("requirements") or []):
        if r.get("category") == "evaluation_criteria" and r.get("quote") and r["quote"][:40] in text:
            ev.append({"text": r.get("text", "")[:200], "quote": r["quote"][:300], "source": "ai"})
    out["evaluation"] = ev
    quals = []
    for c in a.get("checks") or []:
        if c["dim"] in ("eligibility", "location", "size") and c["status"] in ("check", "blocker", "ok") and c["source"] in ("notice_text", "verified") \
           and not c["text"].startswith(("In your service area", "Next to your service area", "Outside your service area", "Place of performance")):
            quals.append({"text": c["text"], "status": c["status"], "quote": c.get("quote", ""), "source": c["source"]})
    out["qualifications"] = quals
    att = a.get("attachments") or {}
    out["attachments"] = {"listed": att.get("listed", 0), "reviewed": att.get("reviewed", 0),
                          "note": (f"{att['listed']} attachment(s) are listed on SAM.gov and have not been read here. The required sections, forms and evaluation factors are often only in them."
                                   if att.get("listed") and not att.get("reviewed") else
                                   "The notice refers to documents that are not attached here; get them before writing." if any(c["dim"] == "info" and "statement of work" in c["text"] for c in a.get("checks") or [])
                                   else "")}
    dq = []
    for m in DISQ.finditer(text):
        s = " ".join(m.group(0).split())
        if s[:60] not in {x["quote"][:60] for x in dq}: dq.append({"text": s[:260], "quote": s[:300], "source": "notice_text"})
    for c in a.get("checks") or []:
        if c["status"] == "blocker": dq.append({"text": c["text"], "quote": c.get("quote", ""), "source": c["source"]})
    out["disqualifiers"] = dq[:10]
    out["not_found"] = [k for k, lab in (("submission", "How to submit"), ("sections_required", "Required proposal sections"), ("forms", "Required forms"),
                                          ("evaluation", "Evaluation criteria")) if not out[k]]
    out["preliminary"] = bool(a.get("preliminary"))
    return out


def requirement_hash(rv):
    import hashlib, json
    keep = {k: rv.get(k) for k in ("deadline", "amendments", "forms", "sections_required", "evaluation", "submission", "qualifications")}
    return hashlib.sha256(json.dumps(keep, sort_keys=True, default=str).encode()).hexdigest()[:16]


# ---------------------------------------------------------------- section plan
STANDARD = [
    ("cover", "Cover letter"), ("overview", "Company overview"), ("understanding", "Understanding of the project"),
    ("technical", "Technical approach"), ("management", "Project management"), ("staffing", "Staffing and key personnel"),
    ("schedule", "Schedule"), ("quality", "Quality control"), ("safety", "Safety"), ("past_performance", "Relevant past performance"),
    ("subcontracting", "Subcontracting approach"), ("pricing", "Pricing information"), ("documents", "Required supporting documents"),
]


def plan_sections(rv):
    """Sections from the solicitation first; standard sections only as suggestions, never claimed as required."""
    secs = []
    for v in rv.get("sections_required") or []:
        secs.append({"key": "sol_" + re.sub(r"[^a-z0-9]+", "_", v["name"].lower()).strip("_")[:30], "title": v["name"], "origin": "solicitation",
                     "required": True, "why": v["quote"], "body": "", "status": "empty"})
    evtxt = " ".join(e["text"] for e in rv.get("evaluation") or []).lower()
    named = " ".join(s["title"].lower() for s in secs)
    for key, title in STANDARD:
        k0 = title.split()[0].lower()
        if secs and k0 in named: continue
        req, why = False, "Commonly included; the notice text doesn't name it. Keep it only if the solicitation asks for it or it helps your offer."
        if key == "pricing": req, why = True, "Every offer needs a price in the format the solicitation's bid or price schedule requires."
        if key == "past_performance" and "past performance" in evtxt: req, why = True, next(e["quote"] for e in rv["evaluation"] if "Past performance" in e["text"])
        if key == "technical" and "technical" in evtxt: req, why = True, next(e["quote"] for e in rv["evaluation"] if "Technical" in e["text"])
        if key == "documents" and rv.get("forms"): req, why = True, "The notice names forms or documents to include (see the requirement review)."
        include = req or key in ("cover", "overview", "understanding", "technical", "past_performance", "safety", "quality", "schedule")
        secs.append({"key": key, "title": title, "origin": "standard", "required": req, "why": why, "body": "", "status": "empty", "included": include})
    for s in secs: s.setdefault("included", True)
    return secs


# ---------------------------------------------------------------- deterministic drafting
def _money(v):
    v = float(v or 0)
    return (f"${v / 1e6:,.1f}".replace(".0", "") + " million") if v >= 1e6 else f"${v:,.0f}"


def _month(v):
    m = re.fullmatch(r"(\d{4})-(\d\d)(?:-\d\d)?", str(v or "").strip())
    return date(int(m[1]), int(m[2]), 1).strftime("%B %Y") if m and 1 <= int(m[2]) <= 12 else str(v or "")


def company_facts(cd):
    """Confirmed facts the contractor entered, with where each came from."""
    f = []
    if cd.get("name"): f.append(("Company name", cd["name"], "Company profile"))
    if cd.get("uei"): f.append(("UEI", cd["uei"], "Company profile"))
    if cd.get("cage_code"): f.append(("CAGE code", cd["cage_code"], "Company profile"))
    if cd.get("website"): f.append(("Website", cd["website"], "Company profile"))
    if cd.get("naics"): f.append(("NAICS codes", ", ".join(cd["naics"]), "Company profile"))
    if cd.get("services"): f.append(("Services", ", ".join(cd["services"]), "Company profile"))
    if cd.get("regions"): f.append(("Service area", ", ".join(cd["regions"]), "Company profile"))
    if cd.get("certifications"): f.append(("Certifications listed", ", ".join(cd["certifications"]), "Company profile"))
    if cd.get("bonding_capacity"): f.append(("Single-project bonding capacity", _money(cd["bonding_capacity"]), "Company profile"))
    if cd.get("aggregate_bonding"): f.append(("Aggregate bonding capacity", _money(cd["aggregate_bonding"]), "Company profile"))
    if cd.get("small_business") is True: f.append(("Size", "Says it is small under its NAICS size standards", "Company profile (self-reported)"))
    return f


def pp_block(p):
    lines = [f"## {p.get('project_name') or '[[ADD: project name]]'}"]
    def row(lab, v, add):
        lines.append(f"- {lab}: {v}" if v else f"- {lab}: [[ADD: {add}]]")
    row("Customer", p.get("customer"), "customer or agency")
    row("Location", p.get("location"), "project location")
    if p.get("contract_number"): lines.append(f"- Contract number: {p['contract_number']}")
    lines.append(f"- Contract value: ${float(p['contract_value']):,.0f}" if p.get("contract_value") else "- Contract value: [[ADD: value, or remove this line]]")
    per = " to ".join(_month(x) for x in (p.get("start_date"), p.get("end_date")) if x)
    row("Performance period", per, "start and end dates")
    row("Scope of work", p.get("scope"), "scope of the contract")
    row("Work we performed", p.get("work_performed"), "what your company did on this project")
    row("Outcome", p.get("outcome"), "result: on time, on budget, ratings received (only if true)")
    if p.get("reference_name"):
        lines.append(f"- Reference: {p['reference_name']}" + (f", {p['reference_contact']}" if p.get("reference_contact") else ""))
    else:
        lines.append("- Reference: [[ADD: reference name and contact, if the solicitation asks for one]]")
    return "\n".join(lines)


def draft_section(key, title, rv, cd, picks=None):
    """Suggested wording built only from confirmed facts and the notice. Everything else is a marker."""
    picks = picks or {}
    name = cd.get("name") or "[[ADD: company name]]"
    sol = rv.get("sol_number") or "[[ADD: solicitation number]]"
    t = rv.get("title") or "[[ADD: project title]]"
    certs = cd.get("certifications") or []
    snips = [s for s in picks.get("snippets") or []]
    pps = picks.get("past_performance") or []
    def lib(cats):
        got = [s for s in snips if s.get("category") in cats]
        return "\n\n".join(f"{s.get('title')}\n{s.get('content')}" for s in got)
    if key == "cover":
        ack = rv.get("amendments") or []
        return "\n".join([
            "[[ADD: date]]", "", "Contracting Officer", (agency_name(rv.get("agency")) or "[[ADD: agency]]"), "",
            f"Subject: {sol}, {t}", "",
            f"{name} submits this offer in response to solicitation {sol}.",
            (f"We acknowledge amendment(s) {', '.join(a['number'] for a in ack)}. [[CONFIRM: you have read and acknowledged every amendment as the solicitation requires]]" if ack
             else "[[CONFIRM: list any amendments you acknowledge, or remove this line]]"),
            f"Our offer remains valid for [[ADD: number of days the solicitation requires]] days.",
            "", "Point of contact: [[ADD: name, title, phone and email]]",
            "", "Sincerely,", "", "[[ADD: name and title of the person authorized to sign]]", name,
            *( [f"UEI {cd['uei']}" + (f", CAGE {cd['cage_code']}" if cd.get('cage_code') else "")] if cd.get("uei") else ["[[ADD: UEI and CAGE code]]"] ),
        ])
    if key == "overview":
        parts = [f"{name} performs {', '.join(cd.get('services') or []) or '[[ADD: the work you perform]]'}" + (f" in {', '.join(cd.get('regions'))}." if cd.get("regions") else ".")]
        if certs: parts.append(f"Our company profile lists these certifications: {', '.join(certs)}. [[CONFIRM: each is current and shows in SAM.gov]]")
        else: parts.append("[[ADD: certifications or socioeconomic status, only if you hold them; otherwise leave this out]]")
        if cd.get("small_business") is True: parts.append(f"[[CONFIRM: {name} is small under the size standard for this solicitation's NAICS code]]")
        if cd.get("bonding_capacity"): parts.append(f"Single-project bonding capacity: {_money(cd['bonding_capacity'])}. [[CONFIRM: your surety will issue a letter for this amount]]")
        else: parts.append("[[ADD: bonding capacity, with a surety letter if the solicitation asks]]")
        parts.append("[[ADD: years in business, size of your crew, and recent comparable work, only what is accurate]]")
        o = lib(("capability",))
        if o: parts.append("From your Library:\n" + o)
        return "\n\n".join(parts)
    if key == "understanding":
        reqs = [f"- {q['text']}" for q in (rv.get("qualifications") or [])[:5]] or ["- [[ADD: the requirements that drive your approach]]"]
        return "\n".join(["[[ADD: in your own words, what the agency needs and the conditions that matter (site access, occupied building, phasing, schedule limits). Don't copy the scope back; show you understand the risks.]]",
                          "", "Key requirements from the solicitation:"] + reqs)
    if key == "technical":
        return "\n".join(["Approach", "- [[ADD: how you will perform the work, step by step, and why each choice reduces risk for the agency]]",
                          "", "Methods and materials", "- [[ADD: methods, materials and equipment, only what you will actually use]]",
                          "", "Coordination", "- [[ADD: how you coordinate with the facility, inspections and other trades]]"])
    if key == "management":
        out = ["[[ADD: who manages the project, how decisions and changes are handled, and how you report progress]]"]
        o = lib(("management",)); out += ["", "From your Library:", o] if o else []
        return "\n".join(out)
    if key == "staffing":
        out = ["[[ADD: key roles (project manager, superintendent, safety, quality) with the people you will actually assign]]"]
        o = lib(("personnel",)); out += ["", "From your Library:", o] if o else ["", "[[ADD: short bios for key personnel, with their consent]]"]
        return "\n".join(out)
    if key == "schedule":
        lines = [f"Due date for offers: {rv['deadline']['date']}." if rv.get("deadline", {}).get("date") else "[[ADD: offer due date]]",
                 "[[ADD: your proposed schedule: mobilization, major phases and completion, within the period of performance the solicitation sets]]"]
        return "\n".join(lines)
    if key == "quality":
        o = lib(("quality",))
        return "\n".join(["[[ADD: how you check work: inspections, testing, submittals and punch lists]]"] + (["", "From your Library:", o] if o else []))
    if key == "safety":
        o = lib(("safety",))
        return "\n".join(["[[ADD: your site safety approach for this job. Include EMR or OSHA records only if accurate and requested.]]"] + (["", "From your Library:", o] if o else []))
    if key == "past_performance":
        if pps: return "\n\n".join(f"{i + 1}. " + pp_block(p) for i, p in enumerate(pps))
        return "[[ADD: select past performance records from your Library, or describe comparable projects. Only real projects.]]"
    if key == "subcontracting":
        return "[[ADD: which work you self-perform and which you subcontract, and how you manage subcontractors. Name subcontractors only with their agreement.]]"
    if key == "pricing":
        return "\n".join(["Price is entered in the solicitation's own bid or price schedule.", "[[ADD: your price, by line item (CLIN) as the schedule requires]]",
                          "[[CONFIRM: your price uses the wage determination attached to the solicitation, if any]]"])
    if key == "documents":
        lines = (["Documents to include:"] + [f"- {f['name']}" for f in rv.get("forms") or []]) if rv.get("forms") else ["[[ADD: forms and documents the solicitation requires]]"]
        return "\n".join(lines + ["", "[[CONFIRM: every required form is completed and signed by an authorized person]]"])
    return f"[[ADD: content for {title}, following the solicitation's instructions for this section]]"


# ---------------------------------------------------------------- review
CLAIMS = [
    (r"\b8\(a\)", "8(a)"), (r"\bhubzone\b", "HUBZone"), (r"\bsdvosb\b|service[- ]disabled", "SDVOSB"), (r"\bvosb\b|veteran[- ]owned", "VOSB"),
    (r"\bedwosb\b", "EDWOSB"), (r"\bwosb\b|women[- ]owned", "WOSB"),
]
RISKY = [
    (r"\bcertified\b", "a certification"), (r"\b\d+\+?\s+years? (of )?(experience|in business)\b|\bsince (19|20)\d\d\b", "years of experience"),
    (r"\blicensed\b", "a license"), (r"\b(fully )?insured\b", "insurance coverage"), (r"\bbonded\b", "bonding"),
    (r"\b(zero|no) (lost[- ]time|recordable|incidents?|accidents?)\b|\bEMR\b|experience modification", "a safety record"),
    (r"\bOSHA\b", "OSHA training or records"), (r"\b(we|our company) owns?\b[^.]{0,40}\b(equipment|fleet|crane|lift)", "equipment ownership"),
    (r"\bguarantee(d|s)?\b", "a guarantee"), (r"\bon time and (on|under) budget\b", "schedule and budget performance"),
]


def review(prop, rv, cd, facts_text="", today=None):
    """Common gaps. Not a compliance check, and it says so."""
    today = today or date.today()
    issues = []
    def add(sev, text, section=None): issues.append({"severity": sev, "text": text, **({"section": section} if section else {})})
    secs = [s for s in prop.get("sections") or [] if s.get("included", True)]
    certs = {c.lower() for c in cd.get("certifications") or []}
    support = (facts_text or "").lower()
    for s in secs:
        body = s.get("body") or ""
        if s.get("required") and not body.strip(): add("blocker", f"\"{s['title']}\" is required and empty.", s["key"])
        elif not body.strip(): add("info", f"\"{s['title']}\" is empty. Remove it if the solicitation doesn't ask for it.", s["key"])
        m = MARK.findall(body)
        adds = sum(1 for k, _ in m if k == "ADD"); confs = sum(1 for k, _ in m if k == "CONFIRM")
        if adds: add("blocker" if s.get("required") else "warn", f"\"{s['title']}\": {adds} item{'s' if adds != 1 else ''} still to write ([[ADD: ...]]).", s["key"])
        if confs: add("warn", f"\"{s['title']}\": {confs} statement{'s' if confs != 1 else ''} to confirm ([[CONFIRM: ...]]).", s["key"])
        if body.strip() and s.get("status") == "suggested": add("warn", f"\"{s['title']}\" is still the suggested wording. Read and edit it before submitting.", s["key"])
        clean = MARK.sub("", body)
        for pat, lab in CLAIMS:
            if re.search(pat, clean, re.I) and lab.lower() not in certs:
                add("blocker", f"\"{s['title']}\" mentions {lab}, but your company profile doesn't list it. Remove it unless you hold it.", s["key"])
        if re.search(r"\bsmall business\b", clean, re.I) and cd.get("small_business") is not True and s["key"] not in ("documents",):
            add("warn", f"\"{s['title']}\" mentions small business status, which your profile doesn't confirm.", s["key"])
        for pat, lab in RISKY:
            for mm in re.finditer(pat, clean, re.I):
                frag = clean[max(0, mm.start() - 40): mm.end() + 40].lower()
                if mm.group(0).lower() in support: continue
                if lab == "a certification" and any(c in frag for c in certs): continue
                if lab == "bonding" and cd.get("bonding_capacity"): continue
                add("warn", f"\"{s['title']}\" claims {lab} (\"{' '.join(clean[max(0, mm.start() - 30): mm.end() + 30].split())}\"). Nothing you entered supports it; keep it only if it's true and you can prove it.", s["key"])
                break
        for lab, val in (("UEI", cd.get("uei")), ("CAGE", cd.get("cage_code"))):
            for mm in re.finditer(rf"\b{lab}\b[^A-Z0-9]{{0,12}}([A-Z0-9]{{5,12}})", clean):
                if val and mm.group(1) != val: add("blocker", f"\"{s['title']}\" shows {lab} {mm.group(1)}, but your profile says {val}.", s["key"])
    have = {f.get("name") for f in prop.get("forms") or [] if f.get("have")}
    for f in rv.get("forms") or []:
        if f["name"] not in have: add("warn", f"Form not marked ready: {f['name']}.")
        if f.get("signature"): add("info", f"{f['name']} needs a signature from a person authorized to bind your company. ConstructBid never signs anything.")
    ack = set((prop.get("acks") or {}).get("amendments") or [])
    for a in rv.get("amendments") or []:
        if a["number"] not in ack: add("warn", f"Amendment {a['number']} isn't marked as reviewed and acknowledged.")
    att = rv.get("attachments") or {}
    if att.get("listed") and not (prop.get("acks") or {}).get("attachments_read"):
        add("warn", f"{att['listed']} solicitation attachment(s) aren't marked as read. Required sections and forms are often only in them.")
    if rv.get("not_found"):
        add("info", "Not found in the notice text: " + ", ".join({"submission": "how to submit", "sections_required": "required proposal sections", "forms": "required forms", "evaluation": "evaluation criteria"}[k] for k in rv["not_found"]) + ". Check the full solicitation.")
    d = (rv.get("deadline") or {}).get("days_left")
    if d is not None and d < 0: add("blocker", "The deadline has passed.")
    elif d is not None and d <= 2: add("warn", f"Due in {d} day{'s' if d != 1 else ''}. Leave time for portal registration and uploads.")
    elif d is None: add("warn", "No deadline is published. Confirm it with the contracting officer.")
    n_b = sum(1 for i in issues if i["severity"] == "blocker"); n_w = sum(1 for i in issues if i["severity"] == "warn")
    return {"issues": issues, "blockers": n_b, "warnings": n_w,
            "disclaimer": "This review looks for common gaps in what you wrote. It does not check compliance with the solicitation and does not guarantee your offer is complete or responsive."}


def section_progress(prop):
    secs = [s for s in prop.get("sections") or [] if s.get("included", True)]
    done = sum(1 for s in secs if (s.get("body") or "").strip() and not MARK.search(s.get("body") or "") and s.get("status") != "suggested")
    return {"done": done, "total": len(secs), "markers": sum(len(MARK.findall(s.get("body") or "")) for s in secs)}


# ---------------------------------------------------------------- Word export
def _fmt(req):
    """(font, size, source) the solicitation asks for. app/docfmt.py reads the full specification."""
    from app import docfmt
    sp = docfmt.spec(req); return sp["font"], sp["size"], sp["source"]


def _money2(v):
    return f"${float(v):,.2f}"


def doc_state(prop, readiness):
    """'final' only when the readiness list is clear and no marker remains anywhere."""
    secs = [s for s in prop.get("sections") or [] if s.get("included", True)]
    markers = sum(len(MARK.findall(s.get("body") or "")) for s in secs)
    return "final" if readiness and readiness.get("ready") and not markers else "draft"


_REQ = re.compile(r"^\s*[-*\u2022]\s+(.+): (see \u201c.*|see the table .*|instruction for .*|applies after award.*|the offeror('s)? .*|The offeror('s)? .*|Open to any .*|\[\[.*)$")
def req_rows(body):
    """(text outside the list, [[requirement, where]]) when every line of the requirements list can be read as a row; else None."""
    rest, rows = [], []
    for ln in (body or "").split("\n"):
        if not re.match(r"^\s*[-*\u2022]\s+", ln): rest.append(ln); continue
        m = _REQ.match(ln)
        if not m: return None
        w = m.group(2).strip(); rows.append([m.group(1).strip(), w[:1].upper() + w[1:].rstrip(".")])
    return ("\n".join(rest), rows) if len(rows) >= 2 else None


def docs_home(prop):
    """The one section that carries the table of forms and documents: the forms section, else the requirements list that points to it."""
    from app.propgen import base_key
    secs = [s for s in prop.get("sections") or [] if s.get("included", True)]
    for want in (("acknowledgments", "documents"), ("compliance",)):
        s = next((s for s in secs if base_key(s["key"], s.get("title", "")) in want), None)
        if s: return s["key"]


def to_docx(prop, rv, cd, final=False, readiness=None, only=None, docs=None):
    """Editable Word document. A working draft says so on every page, lists what remains and highlights markers.
    A final export is allowed only when the readiness list is clear; it contains no markers or software guidance.
    Quotes and sealed bids get a letter-style document without a cover page; proposals get a cover page.
    The solicitation's font, size and margins apply to everything, tables, headers and footers included, unless it says
    otherwise. only = section keys to export one volume. docs = rows from app/package.py for the forms table."""
    from app import docfmt
    from docx.enum.text import WD_LINE_SPACING
    from docx import Document
    from docx.shared import Pt, RGBColor, Inches
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX, WD_BREAK, WD_TAB_ALIGNMENT
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
    req = rv.get("req") or {}
    kind = prop.get("kind") or (req.get("kind") or {}).get("kind") or "proposal"
    if final and (doc_state(prop, readiness) != "final" or any("[[" in __import__("app.package", fromlist=["x"]).provided_as(d) for d in docs or [])): raise ValueError("not ready")
    sp = docfmt.spec(req); font, size, HS, TS = sp["font"], sp["size"], sp["header_size"], sp["table_size"]
    small = size if sp["stated"]["size"] else 9
    NAVY = RGBColor(0x1F, 0x3A, 0x5F); GREY = RGBColor(0x55, 0x5F, 0x6B); RED = RGBColor(0xB0, 0x24, 0x18)
    doc = Document()
    st = doc.styles["Normal"]; st.font.name = font; st.font.size = Pt(size)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), font)
    st.paragraph_format.space_after = Pt(6); st.paragraph_format.line_spacing = sp["spacing"]; st.paragraph_format.widow_control = True
    for nm, sz, col in (("Heading 1", size + 4, NAVY), ("Heading 2", size + 1, NAVY), ("Heading 3", size, NAVY)):
        h = doc.styles[nm]; h.font.name = font; h.font.size = Pt(sz); h.font.bold = True; h.font.color.rgb = col
        rf = h.element.rPr.find(qn("w:rFonts"))
        if rf is not None:
            for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"): rf.attrib.pop(qn(a), None)
            rf.set(qn("w:ascii"), font); rf.set(qn("w:hAnsi"), font)
        h.paragraph_format.space_before = Pt(14 if nm == "Heading 1" else 10); h.paragraph_format.space_after = Pt(4); h.paragraph_format.keep_with_next = True
    for lst in ("List Bullet", "List Number"):
        ls = doc.styles[lst]; ls.font.name = font; ls.font.size = Pt(size); ls.paragraph_format.space_after = Pt(3); ls.paragraph_format.keep_together = True
    from docx.enum.style import WD_STYLE_TYPE
    if not final:                                   # everything that is ConstructBid talking, not the proposal, uses this style
        ns = doc.styles.add_style(docfmt.NOTE_STYLE, WD_STYLE_TYPE.PARAGRAPH); ns.base_style = doc.styles["Normal"]; ns.font.name = "Calibri"; ns.font.size = Pt(9); ns.paragraph_format.space_after = Pt(1); ns.paragraph_format.line_spacing = 1.0
    def field(run, code):
        for kind_, txt in (("begin", None), ("instr", code), ("end", None)):
            if kind_ == "instr":
                it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = txt; run._r.append(it)
            else:
                fc = OxmlElement("w:fldChar"); fc.set(qn("w:fldCharType"), kind_); run._r.append(fc)
    sol = rv.get("sol_number") or ""; name = cd.get("name") or ""
    for sec in doc.sections:
        sec.page_width, sec.page_height = Inches(8.5), Inches(11)
        sec.left_margin = sec.right_margin = sec.top_margin = sec.bottom_margin = Inches(sp["margin"])
        sec.header_distance = sec.footer_distance = Inches(min(.5, sp["margin"] / 2))
        sec.different_first_page_header_footer = kind == "proposal"
        hp = sec.header.paragraphs[0]; hp.text = ""
        wide = 8.5 - 2 * sp["margin"]
        for sn in ("Header", "Footer"):
            z = doc.styles[sn]; z.font.name = font; z.font.size = Pt(HS)
            for t_ in list(z.element.iter(qn("w:tabs"))): t_.getparent().remove(t_)
        hp.paragraph_format.tab_stops.add_tab_stop(Inches(wide), WD_TAB_ALIGNMENT.RIGHT); hp.paragraph_format.line_spacing = 1.0
        r = hp.add_run(name if len(name) <= 48 else name[:47].rsplit(" ", 1)[0]); r.font.size = Pt(HS); r.font.color.rgb = GREY
        r = hp.add_run("\t" + (f"Solicitation {sol}" if sol else "")); r.font.size = Pt(HS); r.font.color.rgb = GREY
        fp = sec.footer.paragraphs[0]; fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        if not final:
            r = fp.add_run("WORKING DRAFT, NOT FOR SUBMISSION   "); r.font.size = Pt(HS); r.bold = True; r.font.color.rgb = RED
        r = fp.add_run("Page "); r.font.size = Pt(HS)
        r = fp.add_run(); r.font.size = Pt(HS); field(r, "PAGE")
        r = fp.add_run(" of "); r.font.size = Pt(HS)
        r = fp.add_run(); r.font.size = Pt(HS); field(r, "NUMPAGES")
        if kind == "proposal" and not final:
            fpf = sec.first_page_footer.paragraphs[0]; fpf.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = fpf.add_run("WORKING DRAFT, NOT FOR SUBMISSION"); r.font.size = Pt(HS); r.bold = True; r.font.color.rgb = RED
    secs = [x for x in prop.get("sections") or [] if x.get("included", True)]
    agency = agency_name(rv.get("agency"))
    if only is not None: secs = [x for x in secs if x["key"] in only]
    A = prop.get("answers") or {}
    brk = {"on": False}                              # the next heading or paragraph starts a new page (no blank paragraphs)
    def fresh(p_):
        if brk["on"]: p_.paragraph_format.page_break_before = True; brk["on"] = False
        return p_
    from app.propgen import base_key
    letter_only = kind == "proposal" and only is not None and secs and secs[0]["key"] == "cover" and not any(x.get("origin") == "solicitation" for x in secs)      # a two-page letter needs no title page
    if letter_only:
        for sec in doc.sections: sec.different_first_page_header_footer = False
    elif kind == "proposal":
        only_t = secs[0]["title"] if only is not None and secs else ""
        t = doc.add_paragraph(); t.alignment = WD_ALIGN_PARAGRAPH.CENTER; t.paragraph_format.space_before = Pt(110)
        r = t.add_run(rv.get("title") or prop.get("title") or "Proposal"); r.bold = True; r.font.size = Pt(22); r.font.color.rgb = NAVY
        for line, sz, bold in ((f"Solicitation {sol}" if sol else "", 13, False), (agency, 13, False), ("", 6, False),
                               (only_t or "Technical and price proposal", max(12, size), False), ("", 6, False), (f"Submitted by {name}" if name else "", 13, True),
                               (" \u00b7 ".join(x for x in (f"UEI {cd['uei']}" if cd.get("uei") else "", f"CAGE {cd['cage_code']}" if cd.get("cage_code") else "") if x), size, False),
                               (A.get("poc") or "", size, False)):
            p_ = doc.add_paragraph(); p_.alignment = WD_ALIGN_PARAGRAPH.CENTER; p_.paragraph_format.space_after = Pt(2)
            if line: rr = p_.add_run(line); rr.font.size = Pt(sz); rr.bold = bold; rr.font.color.rgb = NAVY if bold else GREY
        if not final:
            p_ = doc.add_paragraph(style=docfmt.NOTE_STYLE); p_.alignment = WD_ALIGN_PARAGRAPH.CENTER; p_.paragraph_format.space_before = Pt(40)
            rr = p_.add_run("WORKING DRAFT. Not ready for submission."); rr.bold = True; rr.font.color.rgb = RED; rr.font.size = Pt(12)
        brk["on"] = True
    else:
        lh = doc.add_paragraph(); r = lh.add_run(name or "[[ADD: company name]]"); r.bold = True; r.font.size = Pt(16); r.font.color.rgb = NAVY
        ids = " \u00b7 ".join(x for x in (f"UEI {cd['uei']}" if cd.get("uei") else "", f"CAGE {cd['cage_code']}" if cd.get("cage_code") else "", cd.get("website") or "") if x)
        if ids or A.get("poc"):
            p_ = doc.add_paragraph(); rr = p_.add_run(" \u00b7 ".join(x for x in (ids, A.get("poc") or "") if x)); rr.font.size = Pt(small); rr.font.color.rgb = GREY
        _rule(doc)
        if not final:
            p_ = doc.add_paragraph(style=docfmt.NOTE_STYLE); rr = p_.add_run("WORKING DRAFT. Not ready for submission."); rr.bold = True; rr.font.color.rgb = RED
    if not final and readiness:
        open_items = [it for g in readiness.get("groups") or [] if g["mandatory"] for it in g["items"]]
        if open_items:
            fresh(doc.add_paragraph()).paragraph_format.space_after = Pt(0)
            box = doc.add_table(rows=1, cols=1); box.style = "Table Grid"; c = box.rows[0].cells[0]
            _shade(c, "FFF4E5")
            c.paragraphs[0].style = docfmt.NOTE_STYLE; rr = c.paragraphs[0].add_run(f"ConstructBid draft note, removed from the final file. Still to do ({len(open_items)}):"); rr.bold = True
            for it in open_items[:12]:
                c.add_paragraph("\u2022 " + docfmt.clip(it["text"], 200), style=docfmt.NOTE_STYLE)
            if len(open_items) > 12: c.add_paragraph(f"and {len(open_items) - 12} more on the readiness list in ConstructBid.", style=docfmt.NOTE_STYLE)
            doc.add_paragraph().paragraph_format.space_after = Pt(0)
    prev = None
    for x in secs:
        letter = x["key"] in ("quote_letter", "cover")
        if kind == "proposal" and prev is not None and (x.get("origin") == "solicitation" or letter or prev["key"] == "cover"): brk["on"] = True
        if kind != "proposal" and prev is not None and prev["key"] == "quote_letter" and len((prev.get("body") or "")) > 700: brk["on"] = True
        prev = x; base = base_key(x["key"], x.get("title", "")); block = base == "past_performance"
        if not letter: fresh(doc.add_heading(x["title"], level=2 if x.get("parent") else 1))
        body = x.get("body") or ""
        if not body.strip(): body = "[[ADD: this section has not been written yet]]"
        if base == "pricing" and prop.get("price_lines"): _price_table(doc, prop["price_lines"], font, TS, NAVY, wide)
        rq = req_rows(body) if base == "compliance" else None
        if rq: body = rq[0]
        L_ = [z.rstrip() for z in body.split("\n")]; nn = [z for z in L_ if z.strip()]; idx = -1
        for raw in L_:
            line = raw.rstrip()
            if not line.strip(): continue
            idx += 1; nxt = nn[idx + 1].strip() if idx + 1 < len(nn) else ""
            m_num = re.match(r"^\s*(\d+)[.)]\s+(.*)", line); m_b = re.match(r"^\s*[-*\u2022]\s+(.*)", line)
            m_h = re.match(r"^\s*#{2,3}\s+(.*)", line)
            if m_h and not MARK.search(m_h.group(1)): doc.add_heading(m_h.group(1).strip(), level=3 if x.get("parent") else 2); continue
            if m_h: line = m_h.group(1)
            if m_b: p_ = doc.add_paragraph(style="List Bullet"); content = m_b.group(1)
            elif m_num: p_ = doc.add_paragraph(style="List Number"); content = m_num.group(2)
            elif len(line) < 60 and not line.endswith((".", ":", ",", ")", "?")) and line == line.strip() and not MARK.search(line) and line[0].isupper() and len(line.split()) <= 6 and not letter and not re.search(r"\d", line):
                doc.add_heading(line, level=3 if x.get("parent") else 2); continue
            else: p_ = fresh(doc.add_paragraph()); content = line
            isli = bool(m_b or m_num); nli = bool(re.match(r"([-*\u2022]|\d+[.)])\s", nxt))
            if m_num and (idx == 0 or not re.match(r"\s*\d+[.)]\s", nn[idx - 1])): _restart_numbers(doc, p_)
            elif m_num: _same_numbers(doc, p_)
            if isli and nxt and not nli: p_.paragraph_format.space_after = Pt(8)
            if (line.endswith(":") and nli) or (isli and nli and (block or idx == 1 or not re.match(r"([-*\u2022]|\d+[.)])\s", nn[idx - 1].strip()))): p_.paragraph_format.keep_with_next = True
            if letter and nxt and not re.match(r"(Subject:|Sincerely)", nxt) and len(line) < 90 and not line.endswith((".", ",", ":")) and not line.startswith("Subject:") and not re.match(r"[A-Z][a-z]+ \d{1,2}, \d{4}$", line): p_.paragraph_format.space_after = Pt(0)
            if letter and line.startswith("Sincerely"): p_.paragraph_format.space_after = Pt(26)
            if letter and (line.startswith("Sincerely") or (idx >= 1 and nn[idx - 1].startswith("Sincerely"))) and nxt: p_.paragraph_format.keep_with_next = True
            pos = 0
            for mm in MARK.finditer(content):
                if mm.start() > pos: p_.add_run(content[pos:mm.start()])
                rr = p_.add_run(mm.group(0)); rr.font.highlight_color = WD_COLOR_INDEX.YELLOW; rr.bold = True
                pos = mm.end()
            if pos < len(content): p_.add_run(content[pos:])
        if rq and rq[1]: _grid(doc, ["Requirement", "Where it is addressed"], rq[1], [wide * .6, wide * .4], TS, NAVY)
        if docs and x["key"] == docs_home(prop): _docs_table(doc, docs, font, TS, NAVY, wide)
    if not final:
        p_ = doc.add_paragraph(style=docfmt.NOTE_STYLE); p_.paragraph_format.space_before = Pt(18)
        rr = p_.add_run("ConstructBid draft note, removed from the final file. Working draft generated by ConstructBid from the contractor's own information. Highlighted [[ADD]] and [[CONFIRM]] items need the contractor. "
                        "ConstructBid does not check compliance with the solicitation and never signs or submits anything."); rr.italic = True; rr.font.color.rgb = GREY
    b = io.BytesIO(); doc.save(b); return b.getvalue()


def _rule(doc):
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
    p_ = doc.add_paragraph(); pPr = p_._p.get_or_add_pPr(); bd = OxmlElement("w:pBdr"); b = OxmlElement("w:bottom")
    for k, v in (("w:val", "single"), ("w:sz", "8"), ("w:space", "1"), ("w:color", "1F3A5F")): b.set(qn(k), v)
    bd.append(b); pPr.append(bd)


def _shade(cell, hexcolor):
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
    tcPr = cell._tc.get_or_add_tcPr(); sh = OxmlElement("w:shd"); sh.set(qn("w:val"), "clear"); sh.set(qn("w:color"), "auto"); sh.set(qn("w:fill"), hexcolor); tcPr.append(sh)


def _restart_numbers(doc, p_):
    """A new numbered list starts at 1 (Word otherwise continues the previous one)."""
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
    num = doc.part.numbering_part.element; st = doc.styles["List Number"].element
    ref = st.find(".//" + qn("w:numId")); src = next((n for n in num.findall(qn("w:num")) if ref is not None and n.get(qn("w:numId")) == ref.get(qn("w:val"))), None)
    if src is None: return
    n = num.add_num(int(src.find(qn("w:abstractNumId")).get(qn("w:val")))); ov = n.add_lvlOverride(0); ov.add_startOverride(1)
    doc._cb_num = n.numId; _same_numbers(doc, p_)


def _same_numbers(doc, p_):
    n = getattr(doc, "_cb_num", None)
    if n: pr = p_._p.get_or_add_pPr().get_or_add_numPr(); pr.get_or_add_ilvl().val = 0; pr.get_or_add_numId().val = n


def _grid(doc, heads, rows, widths, size, NAVY, right_from=99, bold_last=False):
    """A table that keeps its rows whole and repeats its header on a new page."""
    from docx.shared import Pt, Inches, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
    t = doc.add_table(rows=1, cols=len(heads)); t.style = "Table Grid"; t.autofit = False
    ind = OxmlElement("w:tblInd"); ind.set(qn("w:w"), "108"); ind.set(qn("w:type"), "dxa"); t._tbl.tblPr.append(ind); widths = list(widths); widths[widths.index(max(widths))] -= .08
    for col, w in zip(t.columns, widths): col.width = Inches(w)
    def put(cell, text, i, bold=False, color=None, keep=True):
        cell.width = Inches(widths[i]); pr = cell.paragraphs[0]; pr.paragraph_format.space_after = Pt(2); pr.paragraph_format.space_before = Pt(2); pr.paragraph_format.line_spacing = 1.0
        pr.paragraph_format.keep_with_next = keep
        r = pr.add_run(str(text)); r.font.size = Pt(size); r.bold = bold
        if color: r.font.color.rgb = color
        if "[[" in str(text): r.font.highlight_color = WD_COLOR_INDEX.YELLOW; r.bold = True
        if i >= right_from: pr.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    def flag(row, *tags):
        for tag in tags: row._tr.get_or_add_trPr().append(OxmlElement(tag))
    for i, h in enumerate(heads): _shade(t.rows[0].cells[i], "1F3A5F"); put(t.rows[0].cells[i], h, i, True, RGBColor(255, 255, 255))
    flag(t.rows[0], "w:cantSplit", "w:tblHeader")
    for n, vals in enumerate(rows):
        row = t.add_row(); flag(row, "w:cantSplit"); last = n == len(rows) - 1
        for i, v in enumerate(vals): put(row.cells[i], v, i, keep=n >= len(rows) - 2 and not last)
    return t, put, flag


def _price_table(doc, lines, font, size, NAVY, wide=6.5):
    rows, tot = [], 0.0
    for l in lines:
        q = l.get("qty"); up = l.get("unit_price"); amt = (float(q if q is not None else 1) * float(up)) if up is not None else None
        tot += amt or 0
        rows.append([l.get("clin") or "", l.get("description") or "", (f"{q:,g}" if isinstance(q, (int, float)) else ""), l.get("unit") or "", _money2(up) if up is not None else "[[ADD: price]]", _money2(amt) if amt is not None else ""])
    w = [.62, 0, .68, .55, 1.22, 1.3]; w[1] = wide - sum(w)
    rows.append(["", "", "", "", "Total", _money2(tot)])
    t, put, flag = _grid(doc, ["Item", "Description", "Qty", "Unit", "Unit price", "Amount"], rows, w, size, NAVY, right_from=2)
    last = t.rows[-1].cells
    for c in (last[4], last[5]):
        for r in c.paragraphs[0].runs: r.bold = True
    m = last[0].merge(last[4])
    for p_ in m.paragraphs[:-1]: p_._p.getparent().remove(p_._p)
    from docx.shared import Pt
    sp = doc.add_paragraph(); sp.paragraph_format.space_after = Pt(0); sp.paragraph_format.line_spacing = .6


def _docs_table(doc, docs, font, size, NAVY, wide=6.5):
    from app import package as PK
    from docx.shared import Pt
    sp = doc.add_paragraph(); sp.paragraph_format.space_after = Pt(0); sp.paragraph_format.line_spacing = .4; sp.paragraph_format.keep_with_next = True
    _grid(doc, ["Document", "How it is provided"], [[d["name"], PK.provided_as(d)] for d in docs], [wide * .56, wide * .44], size, NAVY)


def to_print_html(prop, rv, cd, final=False, readiness=None, docs=None):
    import html as H
    from app import docfmt, package as PK
    req = rv.get("req") or {}
    kind = prop.get("kind") or "proposal"
    sp = docfmt.spec(req); font, size, TS, HS = sp["font"], sp["size"], sp["table_size"], sp["header_size"]
    secs = [s for s in prop.get("sections") or [] if s.get("included", True)]
    def body(txt, letter=False):
        out, lst = [], None
        for raw in (txt or "").split("\n"):
            line = raw.rstrip()
            mh = re.match(r"^\s*#{2,3}\s+(.*)", line)
            if mh and not MARK.search(mh.group(1)):
                if lst: out.append(f"</{lst}>"); lst = None
                out.append(f"<h3>{H.escape(mh.group(1))}</h3>"); continue
            if mh: line = mh.group(1)
            mb = re.match(r"^\s*[-*\u2022]\s+(.*)", line); mn = re.match(r"^\s*(\d+)[.)]\s+(.*)", line)
            want = "ul" if mb else "ol" if mn else None
            if lst and want != lst: out.append(f"</{lst}>"); lst = None
            if want and not lst: out.append(f"<{want}>"); lst = want
            content = (mb or mn).group(1 if mb else 2) if want else line
            esc = MARK.sub(lambda m: f"<mark>{H.escape(m.group(0))}</mark>", H.escape(content))
            if want: out.append(f"<li>{esc}</li>")
            elif line.strip() and len(line) < 60 and not line.endswith((".", ":", ",", ")", "?")) and line[0].isupper() and len(line.split()) <= 6 and not MARK.search(line) and not letter and not re.search(r"\d", line): out.append(f"<h3>{esc}</h3>")
            elif line.strip(): out.append(f"<p{' class=lead' if line.endswith(':') else ''}>{esc}</p>")
        if lst: out.append(f"</{lst}>")
        return "".join(out)
    def secbody(x, letter):
        from app.propgen import base_key
        b = x.get("body") or "[[ADD: this section has not been written yet]]"; rq = req_rows(b) if base_key(x["key"], x.get("title", "")) == "compliance" else None
        if not rq: return body(b, letter)
        mk = lambda t: MARK.sub(lambda m: "<mark>" + H.escape(m.group(0)) + "</mark>", H.escape(t))
        return body(rq[0], letter) + "<table class=pt><thead><tr><th>Requirement</th><th>Where it is addressed</th></tr></thead><tbody>" + "".join(f"<tr><td>{mk(a)}</td><td>{mk(w)}</td></tr>" for a, w in rq[1]) + "</tbody></table>"
    def ptable():
        lines = prop.get("price_lines") or []
        if not lines: return ""
        rows, tot = [], 0.0
        for l in lines:
            q = l.get("qty"); up = l.get("unit_price"); amt = (float(q if q is not None else 1) * float(up)) if up is not None else None
            tot += amt or 0
            rows.append(f"<tr><td>{H.escape(l.get('clin') or '')}</td><td>{H.escape(l.get('description') or '')}</td><td class=n>{'' if q is None else f'{q:,g}'}</td><td>{H.escape(l.get('unit') or '')}</td><td class=n>{_money2(up) if up is not None else '<mark>[[ADD: price]]</mark>'}</td><td class=n>{_money2(amt) if amt is not None else ''}</td></tr>")
        return f"<table class=pt><thead><tr><th>Item</th><th>Description</th><th>Qty</th><th>Unit</th><th>Unit price</th><th>Amount</th></tr></thead><tbody>{''.join(rows)}</tbody><tfoot><tr><td colspan=5 class=n><b>Total</b></td><td class=n><b>{_money2(tot)}</b></td></tr></tfoot></table>"
    def dtable():
        return "<table class=pt><thead><tr><th>Document</th><th>How it is provided</th></tr></thead><tbody>" + "".join(f"<tr><td>{H.escape(d['name'])}</td><td>{MARK.sub(lambda m: '<mark>' + H.escape(m.group(0)) + '</mark>', H.escape(PK.provided_as(d)))}</td></tr>" for d in docs) + "</tbody></table>"
    parts = []
    for i, x in enumerate(secs):
        letter = x["key"] in ("quote_letter", "cover")
        brk = " class=brk" if kind == "proposal" and (x.get("origin") == "solicitation" or letter or (i and secs[i - 1]["key"] == "cover")) and i else ""
        hd = "" if letter else (f"<h3 class=h3s>{H.escape(x['title'])}</h3>" if x.get("parent") else f"<h2>{H.escape(x['title'])}</h2>")
        parts.append(f"<section{brk}>{hd}{ptable() if __import__('app.propgen', fromlist=['x']).base_key(x['key'], x.get('title', '')) == 'pricing' else ''}{secbody(x, letter)}{dtable() if docs and x['key'] == docs_home(prop) else ''}</section>")
    open_items = [it for g in (readiness or {}).get("groups") or [] if g["mandatory"] for it in g["items"]]
    draft_box = "" if final else (f"<div class=todo><b>Working draft: {len(open_items)} item(s) still to do before submission.</b><ul>{''.join('<li>' + H.escape(it['text'][:180]) + '</li>' for it in open_items[:12])}</ul></div>" if open_items else "<div class=todo><b>Working draft.</b></div>")
    name = H.escape(cd.get("name") or ""); sol = H.escape(rv.get("sol_number") or "")
    ids = " · ".join(x for x in (f"UEI {cd['uei']}" if cd.get("uei") else "", f"CAGE {cd['cage_code']}" if cd.get("cage_code") else "") if x)
    cover = (f"<div class=cover><h1>{H.escape(rv.get('title') or prop.get('title') or 'Proposal')}</h1><div class=sub>{('Solicitation ' + sol) if sol else ''}</div><div class=sub>{H.escape(agency_name(rv.get('agency')))}</div>"
             f"<div class=sub style='margin-top:40px'><b>Submitted by {name}</b></div><div class=sub>{H.escape(ids)}</div><div class=sub>{H.escape((prop.get('answers') or {}).get('poc', ''))}</div></div>") if kind == "proposal" else \
            f"<div class=lh><div class=co>{name}</div><div class=ids>{H.escape(ids)}{(' · ' + H.escape((prop.get('answers') or {}).get('poc', ''))) if (prop.get('answers') or {}).get('poc') else ''}</div></div>"
    wm = "" if final else "<div class='wm noprint2'>WORKING DRAFT, NOT FOR SUBMISSION</div>"
    css = lambda t: re.sub(r"[^A-Za-z0-9 .,()&/_-]", " ", t or "")[:60]
    stack = {"Times New Roman": "'Times New Roman',Tinos,'Liberation Serif',serif", "Arial": "Arial,Arimo,'Liberation Sans',sans-serif", "Calibri": "Calibri,Carlito,Arial,sans-serif"}.get(font, f"'{font}',serif")
    tip = (f" The solicitation asks for {font}. A browser swaps in a lookalike when that font isn't on this device, and we can't tell from here. For a PDF you will submit, open the Word file in Microsoft Word and save it as PDF, then check it under Export, Check a finished file." if sp["stated"]["font"] else "")
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{H.escape(prop.get('title') or 'Proposal')}</title>
<style>@page{{size:letter;margin:{sp['margin']:g}in;@top-left{{content:"{css(cd.get('name') or '')}";font:{HS}pt {stack};color:#555}}@top-right{{content:"{css(('Solicitation ' + (rv.get('sol_number') or '')) if rv.get('sol_number') else '')}";font:{HS}pt {stack};color:#555}}
@bottom-center{{content:"{'' if final else 'WORKING DRAFT, NOT FOR SUBMISSION   '}Page " counter(page) " of " counter(pages);font:{HS}pt {stack}}}}}
{'@page:first{@top-left{content:none}@top-right{content:none}@bottom-center{content:' + ('none' if final else chr(34) + 'WORKING DRAFT, NOT FOR SUBMISSION' + chr(34)) + '}}' if kind == 'proposal' else ''}
body{{font:{size}pt/1.35 {stack};color:#111;max-width:{8.5 - 2 * sp['margin']:g}in;margin:0 auto;padding:.4in 16px}}
h1{{font-size:22pt;color:#1f3a5f;text-align:center;margin:1.6in 0 10px}}.cover{{page-break-after:always;text-align:center}}.sub{{font-size:{max(12, size)}pt;color:#555;margin:4px 0}}
h2{{font-size:{size + 4}pt;color:#1f3a5f;margin:18px 0 6px;page-break-after:avoid}}h3{{font-size:{size + 1}pt;color:#1f3a5f;margin:12px 0 4px;page-break-after:avoid}}p.lead{{break-after:avoid;margin-bottom:3px}}ul,ol{{margin:0 0 8px;padding-left:22px}}section>p.ad{{margin:0}}h3+ul{{break-inside:avoid}}li{{break-inside:avoid}}tr{{break-inside:avoid}}tfoot{{display:table-row-group}}
section.brk{{page-break-before:always}}p{{margin:0 0 6px}}li{{margin:0 0 3px}}mark{{background:#ff0;font-weight:700}}
.lh{{border-bottom:2px solid #1f3a5f;padding-bottom:6px;margin-bottom:14px}}.co{{font-size:16pt;font-weight:700;color:#1f3a5f}}.ids{{font-size:{size if sp['stated']['size'] else 9}pt;color:#555}}
.todo{{border:1px solid #e0a000;background:#fff4e5;padding:8px 12px;font-size:9.5pt;margin:0 0 14px}}.todo ul{{margin:4px 0 0 18px;padding:0}}
.wm{{text-align:center;color:#b02418;font:700 9pt Arial;margin:0 0 8px}}
table.pt{{border-collapse:collapse;width:100%;margin:6px 0 12px;font-size:{TS}pt}}.pt th{{background:#1f3a5f;color:#fff;text-align:left;padding:4px 6px}}.pt td{{border:1px solid #999;padding:4px 6px}}.n{{text-align:right;white-space:nowrap}}
.noprint{{background:#eef4fb;border:1px solid #9bb7d6;padding:8px 12px;font-size:10pt;margin-bottom:12px}}@media print{{.noprint,.noprint2{{display:none}}body{{padding:0;max-width:none}}}}</style></head><body>
<div class="noprint">Use your browser's Print command and choose "Save as PDF".{H.escape(tip)}{'' if final else ' This is a working draft: highlighted [[...]] items still need you.'}</div>{wm}
{cover}{draft_box}{''.join(parts)}</body></html>"""
