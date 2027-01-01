"""Proposal preparation, second generation (Dec 26 assignment, Phase 2).

What this adds on top of app/proposal.py:
- requirement_items(): every requirement the notice supports, each with a category, a level (explicitly required,
  recommended, unknown, needs confirmation, needs attachment review), the notice's own words and where they came from.
- response_kind(): quote, sealed bid or proposal, so a simple request for quotes gets a short response and not a
  twelve-section technical proposal.
- plan(): sections for that kind of response, each with guidance (what belongs, why, what is known, what is missing,
  what can be reused, what to verify) and project-specific questions in plain English.
- notes_to_prose() and draft(): turn the contractor's own answers and notes, the company profile, selected records and
  the solicitation's documented scope into working proposal language. Nothing is invented: anything a section needs
  that the contractor hasn't supplied stays a visible [[ADD: ...]] marker.
- claim_check(): finds statements that need proof (certifications, licenses, past performance, references, years,
  employee counts, safety statistics, equipment ownership, bonding, insurance, schedules, materials, pricing,
  capabilities, technical commitments, site visits, acknowledgments) and says whether anything the contractor entered
  supports them. Used on AI output, suggested text and the contractor's own text alike.
- readiness(): what is left, grouped the way a contractor works through it, each item linked to where it is fixed.
  Progress counts only what this solicitation requires.

Nothing here calls an AI service, signs, submits or sends anything.
"""
import re
from datetime import date

MARK = re.compile(r"\[\[(ADD|CONFIRM):\s*([^\]]+?)\]\]")

# ================================================================== requirements
LEVELS = {
    "required": "Explicitly required",
    "recommended": "Recommended",
    "optional": "Optional: the notice says you may include it",
    "unknown": "Unknown: not in the notice text",
    "confirm": "Requires confirmation",
    "attachment": "Requires attachment review",
}
CATS = [
    ("format", "Response format"), ("submission", "How and where to submit"), ("deadline", "Deadline"),
    ("questions", "Questions deadline"), ("site_visit", "Site visit"), ("amendments", "Amendments and acknowledgments"),
    ("forms", "Required forms"), ("signatures", "Signatures"), ("pricing", "Pricing"), ("technical", "Scope and technical requirements"),
    ("evaluation", "How offers are evaluated"), ("past_performance", "Past performance"), ("experience", "Experience and licensing"),
    ("bonding", "Bonding and insurance"), ("eligibility", "Set-aside and eligibility"), ("page_limits", "Page limits"),
    ("formatting", "Formatting"), ("attachments", "Attachments"), ("disqualifiers", "Could disqualify an offer"),
]
CAT_LABEL = dict(CATS)

MAY = re.compile(r"\b(may (?:also )?(?:submit|include|provide|propose|offer)|optional(?:ly)?|at the (?:offeror|contractor|vendor)'s (?:option|discretion)|not required)\b", re.I)
MUST = re.compile(r"\b(shall|must|is required|are required|required to|mandatory|will not be (considered|accepted|evaluated)|failure to)\b", re.I)
SHOULD = re.compile(r"\b(should|encouraged|recommended|strongly suggest|may wish)\b", re.I)


def _sentences(text):
    t = " ".join((text or "").replace("\u2019", "'").split())
    parts = re.split(r"(?<=[.;!?])\s+(?=[A-Z0-9(\"'*])", t)
    return [p.strip() for p in parts if len(p.strip()) > 3]


def _find(sents, pat, limit=3):
    rx = re.compile(pat, re.I); out = []
    for s in sents:
        if rx.search(s) and s not in out:
            out.append(s[:320])
            if len(out) >= limit: break
    return out


def _level(s, default="required"):
    if MUST.search(s) and not re.search(r"\bnot (?:a )?(?:required|mandatory)\b", s, re.I): return "required"
    if SHOULD.search(s): return "recommended"
    if MAY.search(s) and not re.search(r"option (?:period|year|item)", s, re.I): return "optional"
    return default


def response_kind(o, text):
    """'quote', 'sealed_bid' or 'proposal', with the words that decided it. 'proposal' when nothing says otherwise."""
    t = text or ""; typ = (o.get("sam_type") or o.get("type") or "").lower()
    tests = [
        ("sealed_bid", r"\binvitation for bids?\b|\bIFB\b|\bsealed bids?\b|\bbid opening\b|publicly opened"),
        ("quote", r"\brequest for quot\w+\b|\bRFQ\b|\bquot(e|es|ation|ations)\b[^.]{0,30}\b(must|shall|will|are|is)\b[^.]{0,12}\b(submitted|received|requested|due|accepted|evaluated|emailed)\b|\bsubmit (a |your )?quot\w+|\bSF[\s-]*18\b|simplified acquisition|\bFAR (part )?13\b"),
        ("proposal", r"\brequest for proposals?\b|\bRFP\b|\bproposals? (are|is|will be|shall be) (due|evaluated|submitted)|\bvolume\s+(?:[ivx]+|\d)\b|best value|trade-?off"),
    ]
    found = {}
    for k, pat in tests:
        m = re.search(pat, t, re.I)
        if m: found[k] = " ".join(t[max(0, m.start() - 80): m.end() + 120].split())
    if "sealed_bid" in found: return {"kind": "sealed_bid", "label": "Sealed bid", "quote": found["sealed_bid"]}
    if "quote" in found and "proposal" not in found: return {"kind": "quote", "label": "Request for quotes", "quote": found["quote"]}
    if "combined synopsis" in typ and "proposal" not in found:
        return {"kind": "quote", "label": "Request for quotes", "quote": f"Notice type: {o.get('sam_type') or o.get('type')}"}
    if "proposal" in found: return {"kind": "proposal", "label": "Proposal", "quote": found["proposal"]}
    if "quote" in found: return {"kind": "quote", "label": "Request for quotes", "quote": found["quote"]}
    return {"kind": "proposal", "label": "Proposal (assumed: the notice text doesn't say)", "quote": ""}


WORK_VERBS = r"(remov\w*|replac\w*|install\w*|repair\w*|renovat\w*|construct\w*|demolish\w*|demolition|furnish\w*|provid\w* (all )?(labor|material)|upgrad\w*|abat\w*|pav\w*|re-?roof\w*|paint\w*|excavat\w*|modif\w*|refurbish\w*|retrofit\w*)"


def scope_points(text, limit=6):
    """Sentences that describe the physical work, in the notice's words."""
    out = []
    for s in _sentences(text):
        if any(re.search(p, s, re.I) for p, _ in CONSTRAINTS): continue
        if re.search(WORK_VERBS, s, re.I) and not re.search(r"\b(this is a|request for (proposals?|quot\w+)|set-?aside|combined synopsis|amendment|questions?|e-?mail|submit|due date|offeror|quot(e|er)s? (must|shall)|sam\.gov|registration|clause|FAR \d|DFARS)\b", s, re.I) and 25 < len(s) < 420:
            out.append(s)
            if len(out) >= limit: break
    return out


DUTY = re.compile(r"\b(?:contractor|subcontractor|offerors?|bidders?|quoters?|vendor|proposals?|quotes?|bids?)\b[^.]{0,60}?\b(?:shall|must|(?:is|are) required to)\b|^\W*(?:all|each|every|any)\b[^.]{0,60}\b(?:requires?|shall|must)\b", re.I)
def other_duties(text, items, limit=40):
    """Every remaining sentence that puts a duty on the contractor or on the offer, so nothing stated is silently dropped."""
    have = [" ".join((i.get("quote") or "").split()).lower() for i in items]; out = []
    for s in _sentences(text):
        if not DUTY.search(s) or not 25 < len(s) < 700: continue
        k = " ".join(s.split()).lower()
        if any(k[:300] in h or (h and h[:300] in k and len(h) > .8 * len(k)) for h in have): continue
        if s not in out: out.append(s[:500])
    return out[:limit]


CONSTRAINTS = [
    (r"\boccupied\b|remain(s)? (?:in (operation|use|service)|open)|during normal (business|working) hours|occupants?", "Work in an occupied or operating facility"),
    (r"working hours|work hours|hours of (work|operation)|between \d{1,2}(:\d\d)?\s*(a\.?m\.?|p\.?m\.?)|weekends?|after[- ]hours", "Limits on working hours"),
    (r"base access|installation access|security (clearance|escort|badge)|background check|DBIDS|escort(ed)? at all times|REAL ID", "Site access and security requirements"),
    (r"\bphas(e|es|ed|ing)\b|sequenc(e|ing)", "Phasing or sequencing"),
    (r"period of performance|within \d+ (calendar |working )?days|completion (date|time)|days after (notice to proceed|award|receipt)", "Period of performance"),
    (r"asbestos|lead[- ]based paint|hazardous (material|waste)|\bmold\b|PCBs?", "Hazardous materials"),
    (r"warrant(y|ies)", "Warranty requirements"),
    (r"submittals?|shop drawings|product data", "Submittals"),
    (r"EM[- ]?385|accident prevention plan|activity hazard analys|site safety", "Safety plan requirements (EM 385-1-1 or similar)"),
    (r"davis[- ]bacon|wage determination|prevailing wage", "Prevailing wage (wage determination)"),
]


COND = {"Work in an occupied or operating facility": "Occupied building", "Limits on working hours": "Working hours", "Site access and security requirements": "Site access",
        "Phasing or sequencing": "Phasing", "Safety plan requirements (EM 385-1-1 or similar)": "Safety plan", "Prevailing wage (wage determination)": "Prevailing wage"}
COND_IN_NOTES = {"Work in an occupied or operating facility": r"occup|egress|tenant|open|quiet|dust", "Limits on working hours": r"hours|night|weekend|a\.?m|p\.?m", "Site access and security requirements": r"badge|access|escort|gate|DBIDS|security",
                 "Phasing or sequencing": r"phase|sequence|section|wing", "Hazardous materials": r"asbestos|lead|abat|hazard|mold", "Submittals": r"submittal|shop drawing"}


def requirement_items(o, cd, rec, text, today=None, attachments=None):
    """Every requirement the evidence supports. Each item: cat, label, text, level, quote, source."""
    today = today or date.today(); text = text or ""
    S = _sentences(text); items = []
    def add(cat, txt, level, quote="", source="notice_text", key=None):
        items.append({"id": key or f"{cat}_{len([i for i in items if i['cat'] == cat]) + 1}", "cat": cat, "cat_label": CAT_LABEL[cat],
                      "text": txt, "level": level, "level_label": LEVELS[level], "quote": quote, "source": source})
    rk = response_kind(o, text)
    add("format", f"Response type: {rk['label']}.", "required" if rk["quote"] else "unknown", rk["quote"], "notice_text" if rk["quote"] else "missing", "format_kind")
    # submission
    subs = 0
    for pat, lab in (
        (r"(submit|send|e-?mail)\w*[^.]{0,80}?\b([\w.+-]+@[\w-]+(?:\.[\w-]+)+)", "By email"),
        (r"\bPIEE\b|piee\.eb\.mil", "Through PIEE"), (r"(through|via|in) (sam\.gov|the sam)", "Through SAM.gov"),
        (r"hand[- ]?deliver|hand[- ]?carried|sealed envelope|(?<!e-)(?<!e)\bmail(ed)? to\b|by (u\.?s\.? )?mail\b", "Hard copy (hand delivery or mail)"),
        (r"(fedconnect|bonfire|\beva\b|\bemma\b|jaggaer)", "Through an agency portal")):
        m = re.search(pat, text, re.I)
        if m:
            s = next((x for x in S if m.group(0)[:30] in x), m.group(0))
            extra = f" to {m.group(2)}" if lab == "By email" and m.lastindex and m.lastindex >= 2 else ""
            add("submission", lab + extra + ".", "required", s[:320]); subs += 1
    if not subs: add("submission", "How and where to submit isn't in the notice text.", "unknown", "", "missing")
    # deadline
    raw = o.get("response_deadline_raw") or ""; due = (o.get("due_date") or "")[:10]
    if due:
        from app import events as EV
        zone = EV.zone_name(raw)
        when = date.fromisoformat(due).strftime("%A, %B %-d, %Y")
        if len(raw) >= 16 and raw[10:11] == "T":
            h, mi = int(raw[11:13]), raw[14:16]; ap = "PM" if h >= 12 else "AM"; h = h % 12 or 12
            when += f" at {h}:{mi} {ap}" + (f" {zone} time" if zone else "")
        add("deadline", f"Offers due {when}.", "required" if zone or len(raw) < 16 else "confirm", f"SAM.gov response date: {raw or due}", "notice_field", "deadline")
        if len(raw) >= 16 and not zone: add("deadline", "The deadline's time zone isn't stated in a way we can read. Confirm it in the solicitation.", "confirm", raw, "notice_field", "deadline_tz")
    else:
        add("deadline", "No response deadline is published.", "confirm", "", "missing", "deadline")
    for s in _find(S, r"(questions|inquiries|RFIs?|requests for information)[^.]{0,140}(no later than|by|due|before|deadline)", 2):
        add("questions", "Questions must be sent by the date the notice gives.", "required" if MUST.search(s) or "no later than" in s.lower() else "recommended", s)
    for s in _find(S, r"site visit|pre-?bid (conference|meeting|walk)|pre-?proposal (conference|meeting)|site walk|organized site", 2):
        mand = re.search(r"mandatory|required|must attend|shall attend", s, re.I) and not re.search(r"not (mandatory|required)", s, re.I)
        add("site_visit", "Site visit: " + ("attendance is mandatory." if mand else "offered; attending is strongly advised."), "required" if mand else "recommended", s)
    ams = {}
    for m in re.finditer(r"\bamendment\s*(?:no\.?\s*)?(0*\d{1,4})\b", text, re.I):
        n = int(m.group(1))
        if 0 < n < 1000 and n not in ams: ams[n] = next((x for x in S if m.group(0) in x), m.group(0))[:320]
    for n, q in sorted(ams.items()):
        add("amendments", f"Amendment {n:04d} must be acknowledged with your offer.", "required", q, key=f"amend_{n:04d}")
    for s in _find(S, r"acknowledg\w* (receipt of )?(all )?amendments?", 1):
        if not ams: add("amendments", "Acknowledge every amendment as the solicitation instructs.", "required", s)
    FORMS = [
        (r"\bSF[\s-]*1442\b", "SF 1442 (Solicitation, Offer and Award, construction)", True),
        (r"\bSF[\s-]*1449\b", "SF 1449 (Solicitation/Contract/Order for Commercial Products and Services)", True),
        (r"\bSF[\s-]*33\b", "SF 33 (Solicitation, Offer and Award)", True), (r"\bSF[\s-]*18\b", "SF 18 (Request for Quotations)", True),
        (r"\bSF[\s-]*24\b|\bbid bond\b|\bbid guarantee\b", "Bid guarantee (bid bond, SF 24)", True),
        (r"\bSF[\s-]*30\b", "SF 30 (amendment acknowledgment)", True),
        (r"52\.204-24|52\.204-26|52\.212-3|representations and certifications|reps (and|&) certs", "Representations and certifications (FAR 52.204-24/26, 52.212-3)", False),
        (r"past performance questionnaire|\bPPQ\b", "Past performance questionnaires", False),
        (r"subcontracting plan", "Subcontracting plan", False),
        (r"certificates? of insurance|proof of insurance", "Certificate of insurance", False),
        (r"cop(?:y|ies) of [^.]{0,40}licen[cs]e|licen[cs]e cop(?:y|ies)", "Copy of your license", False),
    ]
    AFTER = re.compile(r"after (?:contract )?award|upon award|successful (?:offeror|bidder)|awardee|within \d+ (?:calendar |working )?days (?:of|after) (?:award|notice)|before (?:starting|commencing|beginning) work|prior to (?:the )?(?:start|commencement)", re.I)
    for pat, name, sig in FORMS:
        m = re.search(pat, text, re.I)
        if m and name in ("Certificate of insurance", "Copy of your license") and all(AFTER.search(x) for x in S if re.search(pat, x, re.I)): continue      # asked for after award, not with the offer
        if m:
            s = next((x for x in S if re.search(pat, x, re.I)), m.group(0))
            add("forms", name, "required" if MUST.search(s) or sig else _level(s, "recommended"), s[:320], key="form_" + re.sub(r"[^a-z0-9]+", "_", name.lower())[:24])
            if sig: add("signatures", f"{name.split(' (')[0]} must be signed by a person authorized to bind your company. ConstructBid never signs anything.", "required", s[:320], key="sig_" + re.sub(r"[^a-z0-9]+", "_", name.lower())[:24])
    for s in _find(S, r"(signed|signature)[^.]{0,40}(authorized|official|binding)", 1):
        add("signatures", "An authorized person must sign the offer.", "required", s)
    PRICE = [(r"firm[- ]fixed[- ]price|\bFFP\b", "Firm-fixed price."), (r"lump[- ]sum", "Lump-sum price."), (r"unit price", "Unit prices are required for some items."),
             (r"bid schedule|price schedule|schedule of (prices|items)|\bCLINs?\b|line items?", "Price every line item (CLIN) in the solicitation's schedule."),
             (r"davis[- ]bacon|wage determination|prevailing wage", "Pricing must use the attached wage determination."),
             (r"\boptions?\b[^.]{0,40}(priced|evaluated|years?)", "Option periods or option items must be priced.")]
    for pat, lab in PRICE:
        s = _find(S, pat, 1)
        if s: add("pricing", lab, _level(s[0]), s[0])
    if not any(i["cat"] == "pricing" for i in items): add("pricing", "Pricing format isn't in the notice text. Every offer needs a price; use the solicitation's schedule.", "unknown", "", "missing")
    for s in scope_points(text, 6): add("technical", s, _level(s, "required"), s)
    for lab, s in [(lab, _find(S, pat, 1)) for pat, lab in CONSTRAINTS]:
        if s: s = [next((x for x in _find(S, dict((b, a) for a, b in CONSTRAINTS)[lab], 6) if MUST.search(x)), s[0])]      # the sentence that sets the rule, over one that only mentions it
        if s: add("technical", lab + ".", _level(s[0], "required"), s[0], key="constraint_" + re.sub(r"[^a-z]+", "_", lab.lower())[:24])
    EVAL = [(r"lowest price technically acceptable|\bLPTA\b", "Lowest price technically acceptable: the lowest-priced offer that meets every technical requirement wins."),
            (r"best value|trade-?off", "Best value: technical merit and past performance can outweigh a lower price."),
            (r"lowest (responsive,? )?(and )?responsible (bidder|offeror)|sealed bid", "Sealed bid: price decides among responsive bids."),
            (r"technically acceptable|technical acceptability|acceptable/unacceptable", "Technical acceptability is judged pass or fail."),
            (r"(?:acceptab\w+|evaluat\w+|award|offers?|proposals?)\b[^.]{0,60}\b(?:based on|consider(?:s|ing)?)\b|evaluation (?:factors|criteria)", "What is judged, in the solicitation's words."),
            (r"price (will|shall) be evaluated|price evaluation", "Price is evaluated.")]
    for pat, lab in EVAL:
        s = _find(S, pat, 3); used = {i["quote"] for i in items if i["cat"] == "evaluation"}
        if s and lab.startswith("What is judged"): s = [x for x in s if x not in used][:1]
        if s: add("evaluation", lab, "required", s[0])
    if not any(i["cat"] == "evaluation" for i in items): add("evaluation", "How offers are evaluated isn't in the notice text.", "unknown", "", "missing")
    pps = _find(S, r"past performance|\b(?:similar|comparable|relevant) (?:projects|contracts)\b", 5)
    specific = [x for x in pps if re.search(r"\b(one|two|three|four|five|\d+)\s*(\(\d+\)\s*)?(similar|comparable|relevant|recent)?\s*(projects|contracts|references)\b|(within|in) the (last|past)", x, re.I)]
    for s in (specific or pps[:1]):
        n = re.search(r"\b(one|two|three|four|five|\d+)\s*(\(\d+\)\s*)?(similar|comparable|relevant|recent)?\s*(projects|contracts|references)\b", s, re.I)
        yrs = re.search(r"(within|in) the (last|past) (\w+|\d+)\s*(\(\d+\)\s*)?years", s, re.I)
        lab = "Past performance is part of the evaluation" + (f": {n.group(0)}" if n else "") + (f", {yrs.group(0)}" if yrs else "") + "."
        add("past_performance", lab, _level(s), s)
    for s in _find(S, r"(minimum of|at least|no less than)\s+(\w+|\d+)\s*(\(\d+\)\s*)?years?|licensed (in|by) the (state|commonwealth)|contractor'?s licen[cs]e|state licen[cs]e|certified (installer|applicator)|manufacturer[- ]certified", 3):
        add("experience", "Experience or licensing requirement.", _level(s), s)
    BOND = [(r"bid (bond|guarantee)[^.]{0,80}(\d+\s*(%|percent))", "Bid guarantee required (amount as stated)."), (r"bid (bond|guarantee)", "Bid guarantee required."),
            (r"performance (and|&) payment bonds?|payment (and|&) performance bonds?|miller act", "Performance and payment bonds after award."),
            (r"insurance|certificate of insurance|general liability|workers'? compensation", "Insurance requirements.")]
    seen_b = set()
    for pat, lab in BOND:
        s = _find(S, pat, 1)
        if s and s[0] not in seen_b: seen_b.add(s[0]); add("bonding", lab, _level(s[0]), s[0])
    sa = (o.get("set_aside") or "").strip()
    if sa and sa.lower() not in ("none", "n/a", "full & open", "no set aside used"):
        add("eligibility", f"Set-aside: {sa}. Only eligible firms may submit.", "required", f"SAM.gov set-aside field: {sa}", "notice_field", "setaside")
    elif sa: add("eligibility", f"Set-aside: {sa} (open to any responsible firm).", "required", f"SAM.gov set-aside field: {sa}", "notice_field", "setaside")
    for s in _find(S, r"(active|current) (registration )?in (sam|the system for award management)|registered in sam", 1):
        add("eligibility", "Active SAM.gov registration is required.", "required", s)
    for c in ((rec or {}).get("assess") or {}).get("checks") or []:
        if c.get("dim") == "eligibility" and c.get("source") in ("notice_text",) and c.get("quote"):
            add("eligibility", c["text"], "required" if c.get("status") == "blocker" else "confirm", c["quote"][:320])
    for s in _find(S, r"(not (to )?exceed|no more than|maximum of|limited to|shall not exceed)\s+(\w+|\d+)\s*(\(\d+\)\s*)?(single[- ]sided )?pages?|page limit", 3):
        add("page_limits", "Page limit.", "required", s)
    for s in _find(S, r"\b(1[0-2])[- ]?(point|pt)\b|times new roman|\barial\b|single[- ]spaced|double[- ]spaced|8\.5\s*(x|by|×)\s*11|(one|1)[- ]inch margins|searchable pdf|pdf format|file size|\.pdf\b", 3):
        add("formatting", "Formatting instruction.", _level(s, "required"), s)
    att = attachments or {}
    if att.get("listed") and not att.get("reviewed"):
        add("attachments", f"{att['listed']} attachment(s) are listed on SAM.gov and haven't been read here. Required forms, sections, pricing schedules and page limits are often only in them.", "attachment", "", "notice_field", "attachments")
    elif re.search(r"statement of work|\bSOW\b|scope of work|drawings|specifications|see attach", text, re.I):
        add("attachments", "The notice refers to documents (statement of work, drawings or specifications) that aren't part of the text here. Read them before pricing.", "attachment",
            _find(S, r"statement of work|\bSOW\b|scope of work|drawings|specifications|see attach", 1)[0] if _find(S, r"statement of work|\bSOW\b|scope of work|drawings|specifications|see attach", 1) else "", key="attachments")
    for s in _find(S, r"will not be (considered|accepted|evaluated)|shall be (rejected|deemed non-?responsive)|non-?responsive|late (proposals?|quotes?|offers?|bids?)|failure to [^.]{3,80}(will|shall|may) (result|render|be)", 4):
        add("disqualifiers", "Could make an offer ineligible.", "required", s)
    for s in other_duties(text, items):
        offer = re.search(r"^\W*(?:all |each |the )?(?:technical |price )?(?:offerors?|bidders?|quoters?|vendors?|proposals?|quotes?|bids?)\b", s, re.I)
        add("format" if offer else "technical", s if len(s) < 260 else _shorten(s, 260), "required", s, key=("duty_" + __import__("hashlib").sha256(s.lower().encode()).hexdigest()[:8]))
    for s in _find(S, r"\b(?:offerors?|bidders?|quoters?|contractors?|proposals?|quotes?)\b[^.]{0,30}\bmay (?:also )?(?:submit|include|provide|propose|offer)\b", 3):
        add("format", _shorten(s, 260), "optional", s)
    for cat in ("page_limits", "formatting", "site_visit", "questions"):
        if not any(i["cat"] == cat for i in items):
            add(cat, {"page_limits": "No page limit in the notice text.", "formatting": "No formatting instructions in the notice text.",
                      "site_visit": "No site visit mentioned in the notice text.", "questions": "No questions deadline in the notice text."}[cat],
                "attachment" if att.get("listed") else "unknown", "", "missing")
    return {"kind": rk, "items": items, "categories": [{"cat": c, "label": l, "n": sum(1 for i in items if i["cat"] == c)} for c, l in CATS],
            "levels": LEVELS}


# ================================================================== plan and guidance
Q = lambda qid, text, required=False, scope="proposal", help="", kind="text": {"id": qid, "q": text, "required": required, "scope": scope, "help": help, "kind": kind}

QUESTIONS = {
    "cover": [Q("signer", "Who signs offers for your company? Name and title.", True, "company", "Only a person authorized to bind the company."),
              Q("poc", "Point of contact for this offer: name, phone and email.", True, "company"),
              Q("uei", "Your UEI, 12 characters, from your SAM.gov registration.", False, "company", "Federal offers need it. Saved to your company profile."), Q("cage", "Your CAGE code, 5 characters.", False, "company", "Also on your SAM.gov registration. Leave blank if it isn't assigned yet."),
              Q("validity_days", "How many days will your offer stay valid?", False, "proposal", "Use what the solicitation requires (often 60 or 90 days).", "number")],
    "overview": [Q("years", "How many years has the company been in business?", False, "company", "Leave blank rather than guess. It will only appear if you fill it in.", "number"),
                 Q("employees", "How many people do you employ (or typical crew size)?", False, "company", "Only an accurate number.", "number"),
                 Q("strengths", "What should a contracting officer know about your company? Rough notes are fine.", False, "company")],
    "understanding": [Q("site_known", "Anything you know about this site or building that affects the work? (access, occupancy, condition)", False),
                      Q("site_visit_done", "Did you attend the site visit?", False, "proposal", "Only answer yes if you actually attended.", "yesno")],
    "technical": [Q("approach", "How will you do the work, step by step? Rough notes are fine.", True, "proposal", "Example: tear off existing roof to deck; replace wet insulation; install 60-mil TPO; flash curbs; final inspection with the COR."),
                  Q("materials", "Which materials or products will you use?", False, "proposal", "Only what you will actually use or what the specification names."),
                  Q("materials_status", "Where do those materials stand today?", False, "proposal", "The proposal says exactly this and nothing stronger.", "status"),
                  Q("equipment", "What equipment will you use? Say whether you own or rent it.", False, "proposal", "Example: own two roof hoists; rent a 40-ton crane."),
                  Q("protection", "How will you protect occupants, the building and the work area?", False),
                  Q("inspections", "Which inspections or tests will you do?", False)],
    "management": [Q("pm", "Who manages the project and how do you report progress?", False),
                   Q("reporting", "How often do you update the government, and in what form?", False, "proposal", "Example: weekly email with a three-week look-ahead; daily reports to the COR."),
                   Q("changes", "How do you handle questions, changes and problems found on site?", False, "proposal", "Example: written RFI the same day; no extra work until the contracting officer approves it.")],
    "staffing": [Q("pm_name", "Project manager: name and relevant experience.", False, "proposal", "Name a real person. Include years, similar jobs and role on them."),
                 Q("super_name", "Site superintendent: name and relevant experience.", False, "proposal"),
                 Q("super_full", "Will the superintendent be on site full time while work is in progress?", False, "proposal", "Many solicitations require it. Only say yes if you have priced it that way.", "yesno"),
                 Q("quals", "Licenses, training or certificates these people actually hold.", False, "proposal", "Example: superintendent holds OSHA 30, card dated 2025. Leave blank if you can't show the card."),
                 Q("staff_status", "Are these people already on your payroll?", False, "proposal", "Evaluators may ask. A person who hasn't agreed yet must be shown as proposed.", "staffstatus"),
                 Q("crew", "Crew size at peak.", False, "proposal", "", "number"),
                 Q("subs", "Which work will you subcontract, if any?", False)],
    "schedule": [Q("duration", "How long will the work take after notice to proceed? (calendar days)", True, "proposal", "Must fit the period of performance in the solicitation.", "number"),
                 Q("phases", "Main phases and rough durations.", False, "proposal", "In order. Example: submittals and mobilization, 35 days; roof installation, 50 days; closeout, 10 days."),
                 Q("before_work", "What has to happen before you can start on site?", False, "proposal", "Example: base access for the crew, hot work permit, submittal approval, power outage approved."),
                 Q("long_lead", "Any long-lead materials or equipment? Include how long they take.", False, "proposal", "Example: rooftop unit, 8 weeks after submittal approval."),
                 Q("submittal_day", "On which day after notice to proceed will you submit product data for approval?", False, "proposal", "Needed when material can only be ordered after approval.", "number"),
                 Q("review_days", "How many days does the government's submittal review take?", False, "proposal", "Use the solicitation's number. Leave it blank if you don't know; the schedule will say approval timing is open.", "number"),
                 Q("lead_plan", "How does the schedule allow for those lead times?", False, "proposal", "Example: submit product data the day we get notice to proceed; start on work that doesn't need the material.")],
    "quality": [Q("qc", "How do you check work before the government inspects it?", False, "company"),
                Q("qc_who", "Who does the quality control on this job, and can they stop the work?", False),
                Q("qc_points", "At which points on this job do you stop and check before going on?", False, "proposal", "Example: deck before insulation; seams before flashing; equipment start-up before turnover.")],
    "safety": [Q("safety_lead", "Who is responsible for safety on site?", False),
               Q("hazards", "Hazards on this job and how you'll control them.", False),
               Q("safety_docs", "Which safety plans or meetings will you use on this job?", False, "proposal", "Example: site-specific safety plan before mobilizing; daily huddle; hot work permits."),
               Q("safety_stats", "EMR or other safety statistics to include. Only accurate, documented numbers.", False, "company")],
    "subcontracting": [Q("subs", "Which work will you subcontract, if any?", False),
                       Q("subs_status", "Where do you stand with those subcontractors?", False, "proposal", "The proposal says exactly this and nothing stronger.", "status"),
                       Q("self_perform", "Which work do your own crews do?", False, "proposal", "Some set-asides limit how much you may subcontract. Check the clause in the solicitation."),
                       Q("sub_coord", "How do you coordinate and check subcontractors on site?", False)],
    "pricing": [Q("price_basis", "What does your price include?", False, "proposal", "Only useful if the solicitation allows a price narrative. Example: includes disposal, permits, crane and freight."),
                Q("price_assume", "What did you assume when pricing?", False, "proposal", "Careful: an assumption that limits your offer can make it non-responsive. Asking a question before the deadline is safer."),
                Q("wd_used", "Does your price use the wage determination rates in the solicitation?", False, "proposal", "", "yesno")],
    "capability": [Q("approach", "In a few lines, what will you provide and how?", True, "proposal", "A short description is enough for most quotes.")],
    "quote_letter": [Q("signer", "Who signs quotes for your company? Name and title.", True, "company", "Only a person authorized to bind the company."),
                     Q("poc", "Point of contact for this quote: name, phone and email.", True, "company"),
                     Q("uei", "Your UEI, 12 characters, from your SAM.gov registration.", False, "company", "Federal offers need it. Saved to your company profile."), Q("cage", "Your CAGE code, 5 characters.", False, "company", "Also on your SAM.gov registration. Leave blank if it isn't assigned yet."),
                     Q("validity_days", "How many days will your quote stay valid?", True, "proposal", "Use what the solicitation requires (often 30 to 90 days).", "number")],
    "past_performance": [],
    "compliance": [],
    "acknowledgments": [],
    "documents": [],
}

GUIDE = {
    "cover": ("A short letter that identifies the offer, the solicitation, any amendments you acknowledge, how long the offer stays valid and who to contact.",
              "Contracting officers use it to log your offer and find your contact details.",
              ["Who signs offers for your company", "Point of contact", "Offer validity"]),
    "quote_letter": ("A one-page quotation letter: what you are quoting, the total price, amendments acknowledged, how long the quote is valid and who to contact.",
                     "Small purchases are often awarded from a short quote; a full proposal is not expected.", ["Who signs", "Point of contact", "Total price"]),
    "overview": ("Who you are, what you do, where, and the facts an evaluator needs: certifications, size status and bonding, only those you hold.",
                 "It establishes you as a capable, eligible firm before the evaluator reads the details.", ["Years in business, only if accurate", "Employees, only if accurate"]),
    "understanding": ("The agency's need in your words, the conditions that shape the work, and the risks you see.",
                      "Evaluators look for proof you read the scope and understand the site, not a copy of it.", ["What you know about the site"]),
    "technical": ("How you will perform the work, in order, with the materials, equipment, protection and inspections you will use.",
                  "This is usually the main technical evaluation factor.", ["Your approach", "Materials", "Equipment", "Protection", "Inspections"]),
    "management": ("Who runs the job, how decisions and changes are handled and how you report progress.", "Shows the agency who is accountable.", ["Project management approach"]),
    "staffing": ("Key people you will actually assign and their relevant experience.", "Key personnel are often evaluated and may need to be named.", ["Project manager", "Superintendent", "Crew size"]),
    "schedule": ("Duration after notice to proceed, major phases and long-lead items, within the required period of performance.", "Agencies check that your plan fits their timeline.", ["Duration", "Phases", "Long-lead items"]),
    "quality": ("How you check your own work: inspections, testing, submittals and punch lists.", "Construction contracts usually require a contractor quality control program.", ["Your QC process"]),
    "safety": ("Site safety for this job: who is responsible, hazards and controls. Safety statistics only if accurate and requested.", "Safety is often a pass/fail requirement on federal sites.", ["Safety lead", "Job hazards"]),
    "past_performance": ("Comparable projects you completed, with customer, value, dates, scope and outcome.", "Past performance shows you have done this before; agencies may call your references.", ["Records from your Library"]),
    "subcontracting": ("What you self-perform and what you subcontract.", "Agencies want to know who does the work.", ["Subcontracted work"]),
    "pricing": ("Your price in the solicitation's format: lump sum, line items (CLINs) or unit prices.", "Every offer needs a price; most small awards are decided on it.", ["Your price lines"]),
    "capability": ("A short statement of what you will provide and how.", "For quotes, a short technical description is usually enough to show your offer meets the requirement.", ["What you will provide"]),
    "acknowledgments": ("Required forms, representations and certifications, and amendment acknowledgments.", "Missing forms or acknowledgments can make an offer ineligible.", ["Forms marked ready", "Amendments acknowledged"]),
    "compliance": ("A list of what the solicitation requires and where your offer answers it.", "It lets an evaluator find every answer, and shows you what is still unanswered.", ["Sections written"]),
    "documents": ("Forms and supporting documents the solicitation requires.", "A missing form can make an offer non-responsive.", ["Forms marked ready"]),
}

STANDARD_TITLES = {
    "cover": "Cover letter", "quote_letter": "Quotation letter", "overview": "Company overview", "understanding": "Understanding of the project",
    "technical": "Technical approach", "management": "Project management", "staffing": "Staffing and key personnel", "schedule": "Schedule",
    "quality": "Quality control", "safety": "Safety", "past_performance": "Relevant past performance", "subcontracting": "Subcontracting approach",
    "pricing": "Price", "capability": "Technical capability", "acknowledgments": "Forms, representations and acknowledgments",
    "documents": "Required supporting documents", "compliance": "Compliance matrix",
}


def plan(req, rv_old=None):
    """Sections for this kind of response. 'required' only with evidence. 'included' = shown by default."""
    kind = req["kind"]["kind"]; items = req["items"]
    has = lambda cat, lvl=None: any(i["cat"] == cat and i["source"] != "missing" and (lvl is None or i["level"] == lvl) for i in items)
    ev = " ".join(i["text"].lower() + " " + i["quote"].lower() for i in items if i["cat"] == "evaluation")
    def sec(key, required, why, included=True, origin="standard", title=None):
        return {"key": key, "title": title or STANDARD_TITLES[key], "origin": origin, "required": required, "why": why, "body": "", "status": "empty",
                "included": included or required, "reviewed": False}
    out = []
    if kind == "quote":
        out.append(sec("quote_letter", True, "A quote must identify your firm, the solicitation, your price and how long it is valid."))
        out.append(sec("pricing", True, "Every quote needs a price in the format the solicitation asks for."))
        tech = has("evaluation") and re.search(r"technical|acceptab|capabilit", ev)
        out.append(sec("capability", bool(tech), "The notice evaluates technical acceptability." if tech else "Short description of what you will provide. Include it if the solicitation asks for one.", bool(tech)))
        pp = has("past_performance")
        out.append(sec("past_performance", pp, "The notice evaluates past performance." if pp else "Include only if the solicitation asks for it.", pp))
        out.append(sec("acknowledgments", has("forms") or has("amendments"), "The notice names forms or amendments to return with the quote." if (has("forms") or has("amendments")) else "Forms and acknowledgments, if any. The notice names none.", has("forms") or has("amendments")))
        return out
    if kind == "sealed_bid":
        out.append(sec("pricing", True, "A sealed bid is the completed bid form and price schedule. Price decides among responsive bids."))
        out.append(sec("acknowledgments", True, "Bid forms, bid guarantee, representations and amendment acknowledgments make the bid responsive."))
        out.append(sec("cover", False, "Optional for sealed bids; some contractors include a short transmittal letter.", False))
        return out
    # proposal: solicitation volumes first (from the old review), then evidenced sections, then optional ones left out
    vols = (rv_old or {}).get("sections_required") or []
    if any(re.match(r"volume\s+([ivx]+|\d)", v["name"], re.I) for v in vols):
        vols = [v for v in vols if re.match(r"volume\s+([ivx]+|\d)", v["name"], re.I)]      # named volumes win over passing mentions
    for v in vols:
        nm = re.sub(r"\b([ivx]+)\b", lambda m_: m_.group(1).upper(), v["name"], flags=re.I)
        out.append({"key": "sol_" + re.sub(r"[^a-z0-9]+", "_", v["name"].lower()).strip("_")[:30], "title": nm, "origin": "solicitation", "required": True,
                    "why": v["quote"], "body": "", "status": "empty", "included": True, "reviewed": False})
    named = " ".join(s["title"].lower() for s in out)
    WORD = {"past_performance": "past performance", "pricing": "price", "technical": "technical", "staffing": "staff", "management": "management",
            "schedule": "schedule", "quality": "quality", "safety": "safety", "understanding": "understanding", "overview": "overview",
            "cover": "cover", "subcontracting": "subcontract", "acknowledgments": "acknowledg", "compliance": "compliance matrix"}
    def want(key, required, why, included):
        if out and WORD.get(key, key) in named: return
        out.append(sec(key, required, why, included))
    want("cover", False, "Commonly included with a proposal; the notice text doesn't require it.", True)
    want("overview", False, "Commonly included; the notice text doesn't require it.", True)
    tech_req = bool(re.search(r"technical", ev))
    want("understanding", False, "Shows you read the scope. Included because a technical approach is expected." if tech_req else "Optional; helps a best-value evaluation.", tech_req or kind == "proposal")
    want("technical", tech_req, next((i["quote"] for i in items if i["cat"] == "evaluation" and "technical" in (i["text"] + i["quote"]).lower()), "Most construction proposals describe the approach. Not named in the notice text."), True)
    pp = has("past_performance")
    want("past_performance", pp, next((i["quote"] for i in items if i["cat"] == "past_performance"), "Include only if the solicitation asks for it."), pp)
    evq = lambda pat: next((i["quote"] for i in items if i["cat"] == "evaluation" and i["source"] != "missing" and re.search(pat, i["quote"], re.I)), None)
    for key, pat, else_why, dflt in (("schedule", r"schedule", "Usually expected for construction; not named in the notice text.", has("technical")), ("staffing", r"personnel|superintendent|qualifications|staffing", "Include if the solicitation asks for key personnel.", False),
                                     ("management", r"management", "Include if the solicitation asks for a management approach.", False), ("quality", r"quality control|quality plan", "Often required for construction contracts (contractor quality control).", False)):
        q_ = evq(pat); want(key, bool(q_), q_ or else_why, bool(q_) or dflt)
    want("safety", False, "Often required on federal sites; include if the solicitation asks.", bool(any(i["cat"] == "technical" and "Safety plan" in i["text"] for i in items)))
    want("subcontracting", False, "Include if the solicitation asks.", False)
    want("pricing", True, "Every offer needs a price in the format the solicitation requires.", True)
    want("acknowledgments", has("forms") or has("amendments"), "Forms, representations and amendment acknowledgments named in the notice." if has("forms") or has("amendments") else "The notice text names no forms. Turn this on if the full solicitation does.", has("forms") or has("amendments"))
    want("compliance", False, "Helps an evaluator find each answer. Not asked for in the notice text, and it may count toward a page limit.", False)
    if any(x["origin"] == "solicitation" for x in out):
        # the solicitation's volumes keep their order; the cover letter goes first and narrative sections sit inside the technical volume
        vol = [x for x in out if x["origin"] == "solicitation"]; std = [x for x in out if x["origin"] != "solicitation"]
        tech = next((v for v in vol if base_key(v["key"], v["title"]) == "technical"), None)
        cover = [x for x in std if x["key"] == "cover"]; NARR = ("understanding", "schedule", "staffing", "management", "quality", "safety", "subcontracting", "overview"); inner = sorted([x for x in std if x["key"] in NARR], key=lambda x: NARR.index(x["key"]))
        rest = [x for x in std if x not in cover and x not in inner]
        for x in inner:
            if tech: x["parent"] = tech["key"]
        order = cover[:]; proof = [x for x in rest if x["key"] == "past_performance"]
        for v in vol:
            if proof and base_key(v["key"], v["title"]) == "pricing": order += proof; rest = [x for x in rest if x not in proof]; proof = []      # what we have done is read before what it costs
            order.append(v)
            if v is tech: order += inner
        if not tech: order += inner
        out = order + rest
    return out


def base_key(key, title=""):
    """The standard kind of section a solicitation-named section is: 'Volume III - Price' -> pricing."""
    if not key.startswith("sol_"): return key
    t = (title or key).lower()
    for pat, b in ((r"price|cost|pricing", "pricing"), (r"past performance|experience|references", "past_performance"), (r"staff|personnel", "staffing"),
                   (r"management", "management"), (r"schedule", "schedule"), (r"safety", "safety"), (r"quality", "quality"), (r"small business|subcontract", "subcontracting")):
        if re.search(pat, t): return b
    return "technical"


PLAN_COND = {"Work in an occupied or operating facility": ("occupied", "How will you keep the building working and its people safe while you're there?"), "Limits on working hours": ("hours", "How will you work within these hours?"),
             "Site access and security requirements": ("access", "How will you get your crew and deliveries through?"), "Phasing or sequencing": ("phasing", "How will you sequence the work to meet this?"),
             "Hazardous materials": ("hazmat", "Who handles it, and what happens before other work starts?"), "Submittals": ("submittals", "How will you keep submittals from holding up the job?"),
             "Warranty requirements": ("warranty", "Who answers a warranty call, and how fast?"), "Safety plan requirements (EM 385-1-1 or similar)": ("safetyplan", "Who writes the plan, and when will it be ready?")}


PLAN_VERBS = r"(agree|answer|arrange|ask|badge|bring|build|check|clean|close|coordinate|cover|deliver|do|escort|feed|fence|finish|give|hand|hold|isolate|keep|limit|load|meet|move|notify|order|park|plan|post|protect|put|register|replace|run|schedule|send|sequence|set|shut|start|stop|submit|survey|sweep|tell|test|train|use|visit|walk|work)"


def plan_text(notes):
    """A contractor's plan for one condition, as sentences. A note that starts with an action says who does it."""
    return " ".join(_cap(("We will " + t[0].lower() + t[1:]) if k == "verb" or re.match(PLAN_VERBS + r"\b(?! is\b| are\b)", t, re.I) and k != "own" else t) + "." for k, t in _kinds(notes))


def conditions(req):
    """The solicitation's own conditions that a contractor can answer with a plan: [(answer id, label, quote, question)]. One per quote."""
    out, seen = [], set()
    for i in req["items"]:
        c = PLAN_COND.get(i["text"].rstrip("."))
        if not (i["id"].startswith("constraint_") and c) or i["quote"] in seen: continue
        seen.add(i["quote"]); out.append(("plan_" + c[0], COND.get(i["text"].rstrip("."), i["text"].rstrip(".")), " ".join(i["quote"].split()), c[1]))
    return out


def job_questions(base, req, picks=None):
    """Questions written from this solicitation and the records chosen for it."""
    if base in ("cover", "quote_letter"):
        ev = next((" ".join(i["quote"].split()) for i in req["items"] if i["cat"] == "evaluation" and i["source"] != "missing" and i["quote"]), "")
        return [Q("why_us", "Why should they choose you for this job? Up to three reasons, one per line.", False, "proposal", "Give the fact that proves each one. Example: we replaced two switchgears in occupied buildings in the last three years." + (f" The solicitation says: \u201c{_shorten(ev, 160)}\u201d" if ev else ""))]
    if base == "understanding":
        return [Q(a, f"{lab}. The solicitation says: \u201c{_shorten(q, 170)}\u201d {ask}", False, "proposal", "Your answer goes next to this condition in the proposal.") for a, lab, q, ask in conditions(req)] + \
               [Q("risks", "What could go wrong on this job, and what will you do about it? One per line.", False, "proposal", "Example: hidden wet insulation: infrared scan in week one, and a unit price for replacing it.")]
    if base == "past_performance":
        scope = _stems(" ".join(i["quote"] or "" for i in req["items"] if i["cat"] == "technical")); out = []
        for r in (picks or {}).get("past_performance") or []:
            both = sorted({w.lower() for w in re.findall(r"[A-Za-z]{4,}", f"{r.get('scope') or ''} {r.get('work_performed') or ''}") if w.lower()[:6] in scope and w.lower() not in _COMMON})[:8]
            out.append(Q(rel_id(r), f"How is \u201c{r.get('project_name') or 'this project'}\u201d like this job?", False, "proposal", ("Words in both: " + ", ".join(both) + "." if both else "Its record and this scope share almost no words. Is it the best one to use?") + " Say what is the same: the work, the size, the occupied building."))
        return out
    return []


def rel_id(r): return "rel_" + re.sub(r"[^a-z0-9]", "", str(r.get("id") or r.get("project_name") or "").lower())[:30]


def stronger(base, req, answers, picks=None):
    """What would make this section more convincing. Each line names a gap in what the contractor wrote; nothing is written for them."""
    A = {k: str(v or "").strip() for k, v in (answers or {}).items()}; out = []
    if base in ("cover", "quote_letter") and not A.get("why_us"): out.append("Say why they should choose you. The letter gives no reason yet.")
    if A.get("why_us") and base in ("cover", "quote_letter"):
        for x in [x.strip() for x in re.split(r"[\n;]", A["why_us"]) if x.strip()]:
            if not re.search(r"\d|[A-Z][a-z]+ [A-Z]|\b(two|three|four|five|six|seven|eight|nine|ten|dozen|no change orders|every|never)\b", x[1:]): out.append(f"Add the fact that proves \u201c{_shorten(x, 70)}\u201d: a number, a project or a name.")
    if base == "understanding":
        no = [lab.lower() for a, lab, _, _ in conditions(req) if not A.get(a)]
        if no: out.append(f"Say what you'll do about {_and(no)}. Right now the proposal only repeats what the solicitation says.")
        if not A.get("risks"): out.append("Name one or two real risks and your answer to each. Evaluators look for it.")
    if base in ("technical", "capability") and A.get("approach"):
        st = [t for _, t in _kinds(A["approach"])]; bare = [t for t in st if len(t.split()) <= 4]
        if len(st) < 5 and base == "technical": out.append(f"You gave {len(st)} step{'s' if len(st) != 1 else ''}. Add what happens before, between and after them.")
        if bare: out.append(f"Say how, with what or how you'll know it's right for: {'; '.join(_shorten(t, 50) for t in bare[:4])}.")
        qty = [q for q in re.findall(r"\b\d[\d,]*(?:\.\d+)?[ -](?:square feet|square foot|SF|linear feet|LF|tons?|ton|units?|amps?|volts?|each|EA|doors?|windows?|fixtures?|squares)\b", " ".join(i["quote"] or "" for i in req["items"] if i["cat"] == "technical"), re.I)]
        miss = [q for q in dict.fromkeys(qty) if re.sub(r"\D", "", q) not in re.sub(r"[^\d ]", "", " ".join(A.values()))]
        if miss: out.append(f"The scope gives sizes you don't mention: {', '.join(miss[:4])}. Using them shows you read it.")
    if base == "past_performance":
        for r in (picks or {}).get("past_performance") or []:
            nm = r.get("project_name") or "This project"
            if not A.get(rel_id(r)): out.append(f"{nm}: say how it's like this job.")
            if r.get("outcome") and not re.search(r"\d|no |zero|none|early|ahead|on (?:time|schedule|budget)|within", r["outcome"], re.I): out.append(f"{nm}: give a result someone could check, such as days early or change orders.")
    if base == "staffing" and (A.get("pm_name") or A.get("super_name")):
        for q, w in (("pm_name", "project manager"), ("super_name", "superintendent")):
            if A.get(q) and not re.search(r"\d", A[q]): out.append(f"Give the {w}'s years and similar jobs.")
    if base == "safety" and A.get("hazards"):
        bare = [t for _, t in _kinds(A["hazards"]) if not re.search(r"control|with|by|under|before|plan|guard|lock|permit|train|using", t, re.I)]
        if bare: out.append(f"Say how you control: {'; '.join(_shorten(t, 50) for t in bare[:3])}.")
    if base == "quality" and A.get("qc") and not A.get("qc_points"): out.append("Name the points where work stops until someone checks it.")
    if base == "schedule" and A.get("duration") and not A.get("phases"): out.append("Break the schedule into phases. One total number doesn't show a plan.")
    return out


def guidance(key, req, cd, answers, picks, lib, title="", sections=None):
    """What belongs, why, what's known, what's missing, what can be reused, what to verify."""
    base = base_key(key, title)
    base = base if base in GUIDE else "documents"
    what, why, _ = GUIDE.get(base, GUIDE["documents"])
    jq = job_questions(base, req, picks); qs = QUESTIONS.get(base, []) + jq
    have, missing, reuse, verify = [], [], [], []
    for q in qs:
        v = (answers or {}).get(q["id"])
        if q in jq and v in (None, "", []): continue                  # listed under "make this stronger"
        (have if (v not in (None, "", [])) else missing).append(q["q"] + (" (needed)" if q["required"] else ""))
    if base in ("overview", "cover", "quote_letter"):
        for lab, v in (("Company name", cd.get("name")), ("UEI", cd.get("uei")), ("CAGE", cd.get("cage_code")), ("Services", ", ".join(cd.get("services") or [])),
                       ("Service area", ", ".join(cd.get("regions") or [])), ("Certifications", ", ".join(cd.get("certifications") or [])), ("Bonding", cd.get("bonding_capacity"))):
            if v: have.append(f"{lab} (from your company profile)")
        if not cd.get("uei"): missing.append("UEI (add it in Settings so every proposal can use it)")
    if base == "past_performance":
        n = len((picks or {}).get("past_performance") or [])
        (have if n else missing).append(f"{n} past performance record(s) selected" if n else "Select comparable projects from your Library")
        reuse += [p.get("project_name") for p in (lib or {}).get("past_performance") or []][:6]
    if base == "understanding":
        sp = [i for i in req["items"] if i["cat"] == "technical"]
        if sp: have.append(f"{len(sp)} scope statement(s) and conditions from the solicitation")
        else: missing.append("The scope of work isn't in the notice text; read the statement of work")
    if base == "pricing": verify += ["Every line item in the solicitation's schedule is priced", "Wage determination rates are used where required", "Totals add up"]
    if base == "acknowledgments": verify += ["Every required form is complete and signed by an authorized person", "Every amendment is acknowledged the way the solicitation says"]
    if base in ("technical", "capability", "understanding"): verify += ["Methods and materials match the specifications", "Nothing promises more than you will do"]
    if base in ("technical", "capability"):
        note = " ".join(str(v or "") for v in (answers or {}).values())
        gap = [COND.get(i["text"].rstrip("."), i["text"].rstrip(".")).lower() for i in req["items"] if i["id"].startswith("constraint_") and COND_IN_NOTES.get(i["text"].rstrip(".")) and not re.search(COND_IN_NOTES[i["text"].rstrip(".")], note, re.I)]
        if gap and note.strip(): missing.append("Your notes don't mention these conditions in the solicitation: " + ", ".join(gap))
    if base == "overview": verify += ["Certifications listed are current in SAM.gov", "Size status is right for this NAICS code"]
    if base == "safety": verify += ["Safety statistics are accurate and documented"]
    if base == "schedule": verify += ["Duration fits the period of performance"]
    for s in (lib or {}).get("snippets") or []:
        if s.get("category") in {"overview": ("capability",), "safety": ("safety",), "quality": ("quality",), "staffing": ("personnel",), "management": ("management",)}.get(base, ()):
            reuse.append(s.get("title"))
    if base == "compliance":
        rows = matrix(req, sections or []); op = [x for x in rows if x[3] in ("open", "check", "look")]
        have.append(f"{len(rows) - len(op)} of {len(rows)} stated requirements have an answer or a form to go with them")
        missing += [_shorten(x[0], 110) for x in op][:8]; verify.append("Requirements that are only in the attachments are added by you")
    answers_for = [{"text": i["text"], "quote": i["quote"], "level": i["level"], "id": i["id"]} for i in req["items"] if i["source"] != "missing" and (target(i, sections or []) or {}).get("section") == key]
    return {"answers_for": answers_for, "what": what, "why": why, "have": have, "missing": missing, "reuse": [r for r in reuse if r], "verify": verify, "questions": qs, "stronger": stronger(base, req, answers, picks)}


# ================================================================== notes to prose
ABBR = [(r"\bw/o\b", "without"), (r"\bw/(?=\s|\w)", "with "), (r"\binsul\.?(?=\s|$|,|;)", "insulation"), (r"\bBUR\b", "built-up roof"),
        (r"\bmfr\.?\b", "manufacturer"), (r"\bequip\.?(?=\s|$)", "equipment"), (r"\bapprox\.?\b", "approximately"), (r"\bmin\.?\b(?=\s*\d)", "minimum"),
        (r"\bea\.?\b", "each"), (r"\bqty\b", "quantity"), (r"\bincl\.?\b", "including"), (r"\bthru\b", "through"), (r"\s&\s", " and "),
        (r"\bb/c\b", "because"), (r"\bbldg\.?\b", "building"), (r"\bsq\.? ?ft\.?\b", "square feet"), (r"\bLF\b", "linear feet"),
        (r"\bpm\b(?![:\d])", "project manager"), (r"\bsupt\.?\b", "superintendent"), (r"\bmgr\b", "manager"), (r"\bdept\.?\b", "department"),
        (r"\bgovt\b", "government"), (r"\bntp\b", "notice to proceed"), (r"\bqc\b", "quality control"), (r"\bppe\b", "PPE")]
VERBS = ("probe", "walk", "send", "agree", "survey", "tell", "keep", "remove", "install", "replace", "provide", "protect", "coordinate", "demolish", "dispose", "haul", "inspect", "test", "repair", "flash", "seal",
         "prime", "paint", "patch", "clean", "set", "furnish", "mobilize", "demobilize", "submit", "schedule", "verify", "survey", "tear", "strip",
         "pour", "form", "excavate", "backfill", "compact", "frame", "hang", "tape", "finish", "wire", "pull", "terminate", "commission", "balance",
         "start", "train", "document", "photograph", "restore", "patch", "erect", "maintain", "monitor", "stage", "secure", "fence", "cover",
         "notify", "meet", "review", "obtain", "apply", "lay", "cut", "weld", "anchor", "fasten", "insulate", "caulk", "grind", "sand", "shore",
         "rent", "use", "hoist", "load", "lift", "deliver", "dry-in", "assign", "perform", "complete", "conduct", "hold", "keep", "work",
         "barricade", "order", "procure", "purchase", "buy", "select", "sequence", "store", "close", "limit", "connect", "route", "align", "level", "grade", "place", "pump", "sweep", "label", "mark", "isolate", "shut", "drain", "flush", "vacuum", "wrap", "tarp", "brace", "repaint", "re-roof", "reroof")


def _clean_line(s):
    s = s.strip().strip("-•*").strip()
    s = re.sub(r"^\d+[.)]\s*", "", s)
    for pat, rep in ABBR: s = re.sub(pat, rep, s, flags=re.I)
    s = re.sub(r"\s+", " ", s).strip(" ;,")
    return s


def notes_to_prose(notes, subject="we"):
    """Contractor's rough notes -> proposal sentences. Keeps every fact as written; adds no new ones."""
    pre = notes or ""
    for pat, rep in ABBR: pre = re.sub(pat, rep, pre, flags=re.I)
    raw = [x for x in re.split(r"\n|;|(?<=[a-z]{3}\.)\s+(?=[A-Z])", pre) if x.strip()]
    lines = []
    for r in raw:
        s = _clean_line(r)
        if not s: continue
        first = s.split()[0].lower()
        if first.startswith("re") and first[2:].lstrip("-") in VERBS: first = first[2:].lstrip("-")
        if first in ("own", "owns"):
            s = f"{subject.capitalize()} own {' '.join(s.split()[1:])}"
        elif first in VERBS or (first.endswith("e") and first[:-1] in VERBS):
            s = f"{subject.capitalize()} will {s[0].lower() + s[1:]}"
        elif re.match(r"^(i|we)\b", s, re.I):
            s = re.sub(r"^i\b", "We", s, flags=re.I); s = s[0].upper() + s[1:]
        else:
            s = s[0].upper() + s[1:]
        if not s.endswith((".", "!", "?", ":")): s += "."
        lines.append(s)
    return lines


DEFN = r"(building|deck|site|roof|work area|COR|contracting officer|(?:north|south|east|west)(?:ern)? (?:parking )?(?:lot|wing|side|elevation|entrance))"
AFTER = r"(?=\s+(?:and|or|down|in|with|every|to|only|before|after|each|at|for|from|by|as|while|watertight|dry|clean|open|occupied|identified|during)\b|\s*[,.;:]|\s*$)"
VERB_1 = r"(tear off|remove|replace|demolish|protect|survey|keep|restore|clean|inspect|cover|secure|repair|strip|sweep|notify|meet)"


def _articles(s):
    """'remove existing roof down to deck' -> 'remove the existing roof down to the deck'. Only a few safe patterns."""
    s = re.sub(rf"\b{VERB_1}\s+existing\b", r"\1 the existing", s, flags=re.I)
    s = re.sub(rf"\b{VERB_1}\s+{DEFN}\b{AFTER}", r"\1 the \2", s, flags=re.I)
    return re.sub(rf"\b(to|in|at|on|over|with|by|from|of|inside|around|across)\s+{DEFN}\b{AFTER}", r"\1 the \2", s)


def _kinds(notes):
    """Rough notes -> [(kind, text)] where kind is verb, noun, own or sentence. Every fact stays as written."""
    pre = notes or ""
    for pat, rep in ABBR: pre = re.sub(pat, rep, pre, flags=re.I)
    out = []
    for x in re.split(r"\n|;|(?<=[a-z]{3}\.)\s+(?=[A-Z])", pre):
        t = _clean_line(x).rstrip(".")
        if not t: continue
        t = _articles(t); w = t.split()[0].lower(); w2 = w[2:].lstrip("-") if w.startswith("re") else w
        if w in ("own", "owns"): out.append(("own", "We own " + " ".join(t.split()[1:])))
        elif re.match(r"^i\b", t, re.I): out.append(("sentence", re.sub(r"^i\b", "We", t, flags=re.I)))
        elif re.match(r"^(we|our)\b", t, re.I): out.append(("sentence", t[0].upper() + t[1:]))
        elif w in VERBS or w2 in VERBS: out.append(("verb", t))
        elif re.match(r"^[\w' -]{3,40}? to be \w+", t): out.append(("sentence", "The " + re.sub(r" to be (\w+)", r" will be \1", t[0].lower() + t[1:], count=1)))
        elif re.search(r"\b(is|are|was|were|will|must|can|has|have|does|do)\b", t): out.append(("sentence", t[0].upper() + t[1:]))
        elif re.match(r"^[\w' -]*\b(manager|foreman|superintendent|supervisor|team|crew|engineer|owner)\s+(?!hours|sets|members|meetings)\w+[^s\W]s\s+\w", t): out.append(("sentence", ("" if re.match(r"(the|a|an|our)\b", t, re.I) else "The ") + t))
        else: out.append(("noun", t))
    return out


_cap = lambda t: t[0].upper() + t[1:] if t else t


def compose(notes, lead):
    """Notes as readable proposal text: a lead and a list when there are several points, plain sentences otherwise."""
    ks = _kinds(notes); pts = [t for k, t in ks if k in ("verb", "noun")]; sents = [t for k, t in ks if k in ("own", "sentence")]
    out = []
    if len(pts) == 1: out.append(f"We will {pts[0][0].lower() + pts[0][1:]}." if any(k == "verb" for k, _ in ks) else f"{lead}: {pts[0]}.")
    elif pts: out += [lead + ":"] + ["- " + _cap(t) + "." for t in pts]
    if sents: out.append(" ".join(_cap(t) + "." for t in sents))
    return out


def steps(notes):
    """The work in order, as numbered steps."""
    out = []
    for k, t in _kinds(notes):
        if k == "noun":
            if re.match(r"(final inspection|punch ?list|punch-?out)", t, re.I): t = "complete the " + t[0].lower() + t[1:]
            elif re.match(r"(close-?out|clean-?up|start-?up|testing|demobilization|submittals|commissioning)", t, re.I): t = "complete " + t[0].lower() + t[1:]
        out.append(_cap(t) + ".")
    return [f"{i}. {t}" for i, t in enumerate(out, 1)]


def _and(xs):
    xs = [str(x) for x in xs if x]
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1] if xs else ""


STATE = dict(zip("AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY PR".split(),
    "Alabama,Alaska,Arizona,Arkansas,California,Colorado,Connecticut,Delaware,the District of Columbia,Florida,Georgia,Hawaii,Idaho,Illinois,Indiana,Iowa,Kansas,Kentucky,Louisiana,Maine,Maryland,Massachusetts,Michigan,Minnesota,Mississippi,Missouri,Montana,Nebraska,Nevada,New Hampshire,New Jersey,New Mexico,New York,North Carolina,North Dakota,Ohio,Oklahoma,Oregon,Pennsylvania,Rhode Island,South Carolina,South Dakota,Tennessee,Texas,Utah,Vermont,Virginia,Washington,West Virginia,Wisconsin,Wyoming,Puerto Rico".split(",")))


def _scope_line(q):
    """'The Contractor shall remove the existing roof ...' -> 'Remove the existing roof ...', in the solicitation's own words."""
    t = " ".join((q or "").split())
    t = re.sub(r"^(the|a) (contractor|offeror|vendor|work|project)\b[^.]{0,30}?\b(shall|must|will|is to|includes?|consists? of)\s+", "", t, flags=re.I)
    return _cap(_clause(t, 230))


def _clause(t, n):
    """Cut at a clause boundary, never mid-phrase."""
    t = t.strip().rstrip(".")
    if len(t) <= n: return t + "."
    cut = t[:n]
    for sep in ("; ", ", and ", ", "):
        k = cut.rfind(sep)
        if k > n * .45: return cut[:k] + "."
    return cut.rsplit(" ", 1)[0] + "\u2026"


def _para(lines, bullets_from=3):
    if not lines: return ""
    return "\n".join("- " + l for l in lines) if len(lines) >= bullets_from else " ".join(lines)


# ================================================================== drafting
def _money(v):
    v = float(v or 0)
    return (f"${v / 1e6:,.1f}".replace(".0", "") + " million") if v >= 1e6 else f"${v:,.0f}"


def price_str(v): return f"${float(v):,.2f}"


def price_total(lines):
    tot = 0.0; ok = True
    for l in lines or []:
        try: tot += float(l.get("qty") or 1) * float(l.get("unit_price") or 0)
        except (TypeError, ValueError): ok = False
    return round(tot, 2), ok


# Where a commitment stands, in the contractor's own choice. The proposal never says more than the choice made.
STANDING = {"planned": "Planned, nothing requested yet", "requested": "Quotes requested", "quoted": "Quotes received", "approved": "Chosen, not yet under agreement", "confirmed": "Confirmed in writing"}
STAFF_STANDING = {"employed": "Yes, they work for us now", "agreed": "No, but they agreed in writing to work on this", "proposed": "No, not agreed yet"}
def standing_line(status, what):
    w = {"materials": ("these materials", "supplier"), "subs": ("this work", "subcontractor")}[what]
    return {"planned": f"We have not yet requested quotes for {w[0]}.", "requested": f"We have requested {w[1]} quotes for {w[0]}.", "quoted": f"We have received {w[1]} quotes for {w[0]}. No order or agreement has been placed.",
            "approved": f"We have chosen a {w[1]} for {w[0]}. The {'order' if what == 'materials' else 'agreement'} has not been placed.",
            "confirmed": f"We hold written confirmation from the {w[1]} for {w[0]}. [[CONFIRM: you have it in writing and it covers this project]]"}.get(status, "")

MATRIX_CATS = ("format", "technical", "pricing", "past_performance", "experience", "bonding", "eligibility", "forms", "amendments", "submission", "page_limits", "formatting")
TARGET = {"technical": ("technical", "capability"), "past_performance": ("past_performance",), "experience": ("staffing", "past_performance", "technical", "overview"), "pricing": ("pricing",), "evaluation": ("technical", "capability"),
          "bonding": ("acknowledgments", "documents", "overview"), "eligibility": ("overview", "cover", "quote_letter")}
KEYWORDS = [("pricing", r"wage determination|davis[- ]bacon|prevailing wage|price proposal|firm[- ]fixed"), ("schedule", r"period of performance|calendar days|completion|notice to proceed|schedule"), ("safety", r"safety|EM 385|accident prevention|hot work"), ("quality", r"quality control|\bQC\b|testing|inspection"), ("staffing", r"superintendent|key personnel|project manager|on site at all times"),
            ("subcontracting", r"subcontract"), ("understanding", r"occupied|working hours|site access|badg|escort|noise|phas")]
def target(i, sections):
    """Where in this proposal a requirement is handled: a section, the package, or the requirement itself."""
    cat = i["cat"]; secs = [s for s in sections or [] if s.get("included", True)]
    def at(bases):
        for b in bases:
            s = next((x for x in secs if base_key(x["key"], x.get("title", "")) == b), None)
            if s: return {"tab": "work", "section": s["key"], "title": s["title"]}
    if cat == "forms" or i["id"].startswith("amend_"): return {"tab": "pack", "field": i["id"], "title": "Package"}
    if cat == "signatures": return {"tab": "pack", "field": "form_" + i["id"][4:], "title": "Package"} if i["id"].startswith("sig_") else None
    if cat in ("page_limits", "formatting"): return {"tab": "export", "title": "Export"} if i["source"] != "missing" else None
    if cat == "format" and i["id"].startswith("duty_"): cat = "technical"
    if cat in ("technical", "experience") or cat == "evaluation":
        words = i["text"] + " " + (i["quote"] or "")
        k = next((b for b, p in KEYWORDS if re.search(p, words, re.I)), None)
        hit = at((k,)) if k and (i["id"].startswith(("constraint_", "duty_")) or cat == "experience") else None
        return hit or at(TARGET[cat])
    return at(TARGET.get(cat, ()))

def crosscheck_due(v):
    """The day in a chosen deadline such as "Wed, Feb 10, 2027 at 2:00 p.m. Eastern", as YYYY-MM-DD."""
    from datetime import datetime as _dt
    m = re.search(r"([A-Z][a-z]{2}) (\d{1,2}), (\d{4})", v or "")
    return _dt.strptime(m.group(0), "%b %d, %Y").date().isoformat() if m else ""


def set_aside_text(t): return re.sub(r"\s*\((?:FAR|DFARS)[^)]*\)|\. Only eligible firms may submit\.?", "", t).rstrip(".")


def _whole(s, n=260):
    """A requirement in its own words, ended at a sentence or a clause. Never cut in the middle with dots."""
    s = " ".join((s or "").split())
    if len(s) <= n: return s
    c = s[:n]; k = max(c.rfind(". "), c.rfind("; ")); k = k if k > 40 else c.rfind(", ")
    return c[:k] if k > 40 else c.rsplit(" ", 1)[0]


PACK_REF = "see the table of forms and documents"
_COMMON = {"shall", "must", "will", "contractor", "offeror", "offerors", "government", "provide", "include", "required", "require", "requires", "requirement", "proposal", "proposals", "quote", "quotes", "submit", "submitted", "accordance", "statement",
           "solicitation", "contract", "their", "these", "those", "which", "with", "from", "that", "this", "have", "been", "each", "other", "under", "within", "before", "after", "than", "into", "work", "project", "projects", "minimum", "least", "days", "calendar", "ensure", "services", "necessary", "section"}
def _stems(t): return {w[:6] for w in re.findall(r"[a-z]{4,}", (t or "").lower()) if w not in _COMMON}
def addresses(quote, body):
    """Whether a section uses any of the requirement's own subject words. It can't tell whether the answer is good enough."""
    q = _stems(quote); return not q or len(q & _stems(body)) >= (1 if len(q) < 6 else 2)


def matrix(req, sections, elig=None):
    """[(requirement, quote, where, state)]. state: answered | open | look | separate | check. Says where a requirement is
    handled, never that it is met. Forms point to the table of documents, which the export fills in from their live status;
    eligibility lines say who stated what (app/eligibility.py)."""
    out, seen = [], set(); el = {e["id"]: e for e in elig or []}; said = set()
    def eligible(eid, label, quote):
        for k in ([eid, "size"] if eid == "setaside" else [eid]):
            e = el.get(k)
            if e and k not in said: said.add(k); out.append((label if k == eid else e["label"], e["quote"] or quote, e["proposal"], "separate"))
    for i in req["items"]:
        if i["cat"] == "format" and not i["id"].startswith("duty_"): continue
        if i["cat"] not in MATRIX_CATS or i["level"] not in ("required", "confirm") or i["source"] == "missing": continue
        if i["cat"] == "submission": out.append((i["text"].rstrip("."), i["quote"], "instruction for sending the offer", "separate")); continue
        if i["cat"] == "bonding" and re.search("bid guarantee", i["text"], re.I) and any(x["cat"] == "forms" and "guarantee" in x["text"].lower() for x in req["items"]): continue
        if i["id"] == "setaside":
            if el: eligible("setaside", set_aside_text(i["text"]), i["quote"])
            else: out.append((set_aside_text(i["text"]), i["quote"], "[[CONFIRM: your firm is eligible under this set-aside]]", "separate"))
            continue
        if i["cat"] == "eligibility" and "SAM.gov registration" in i["text"]:
            if "sam" in el: eligible("sam", i["text"].rstrip("."), i["quote"])
            else: out.append((i["text"].rstrip("."), i["quote"], "[[CONFIRM: your SAM.gov registration is active]]", "separate"))
            continue
        t = target(i, sections); label = _scope_line(i["quote"]) if i["cat"] == "technical" and not i["id"].startswith("constraint_") else i["text"].rstrip(".")
        if i["cat"] in ("formatting", "page_limits", "experience", "bonding"): label = _whole(i["quote"])
        if i["id"].startswith("constraint_"): label = f"{COND.get(i['text'].rstrip('.'), i['text'].rstrip('.'))}: {_whole(i['quote'])}"
        label = label.rstrip(". "); same = re.sub(r"\W+", " ", (i["quote"] if i["id"].startswith("constraint_") else label).lower()).strip()
        if same in seen: continue
        seen.add(same)
        if i["cat"] == "bonding" and re.search(r"after award|upon award|following award|before (?:the )?notice to proceed", i["quote"] or "", re.I):
            ov = next((s for s in sections or [] if s.get("included", True) and base_key(s["key"], s.get("title", "")) == "overview" and "bonding capacity" in (s.get("body") or "")), None)
            out.append((label, i["quote"], "applies after award" + (f". Our bonding capacity is stated in \u201c{ov['title']}\u201d" if ov else ""), "separate")); continue
        if not t: out.append((label, i["quote"], "", "check")); continue
        if t["tab"] == "work" and (i["id"].startswith("duty_") or i["cat"] == "technical") and not i["id"].startswith("constraint_"):
            # the section that says the most about it, so the reader is sent to the answer and not to a likely heading
            q = _stems(i["quote"]); cand = [s for s in sections if s.get("included", True) and base_key(s["key"], s.get("title", "")) not in ("compliance", "understanding", "cover", "quote_letter", "pricing", "acknowledgments", "documents", "overview") and (base_key(s["key"], s.get("title", "")) != "past_performance" or re.search(r"experience|reference|past performance|similar", i["quote"] or "", re.I))]      # work to be done is never answered by work already done
            hit = lambda s: len(q & _stems(MARK.sub(" ", s.get("body") or ""))); cur = next((s for s in sections if s["key"] == t["section"]), None); best = max(cand, key=hit, default=None)
            if best and hit(best) > (hit(cur) if cur else 0): t = {"tab": "work", "section": best["key"], "title": best["title"]}
        if t["tab"] == "work":
            b = next((s.get("body") or "" for s in sections if s["key"] == t["section"]), "")
            st = "open" if not b.strip() or re.search(r"\[\[ADD: (?!optional)", b) else "answered" if i["cat"] == "past_performance" or i["cat"] == "pricing" or addresses(i["quote"], MARK.sub(" ", b)) else "look"
            out.append((label, i["quote"], t["title"], st))
        else: out.append((label, i["quote"], PACK_REF if t["tab"] == "pack" else "instruction for the whole document", "separate"))
    return out


def draft(key, title, req, cd, answers, picks, rv_old=None, price_lines=None, agency=""):
    """Working proposal text from the contractor's answers, profile and records plus the solicitation's own scope.
    Returns (text, sources) where sources lists what each part came from."""
    A = {k: (str(v).strip() if v is not None else "") for k, v in (answers or {}).items()}
    name = cd.get("name") or "[[ADD: company name]]"
    sol = (rv_old or {}).get("sol_number") or "[[ADD: solicitation number]]"
    title_n = (rv_old or {}).get("title") or "[[ADD: project title]]"
    src = []
    items = req["items"]
    amend = [i for i in items if i["cat"] == "amendments" and i["id"].startswith("amend_")]
    base = base_key(key, title)
    def need(qid, label): return A.get(qid) or f"[[ADD: {label}]]"
    if base in ("cover", "quote_letter"):
        src += ["company profile", "your answers", "solicitation (number, title, amendments)"]
        tot, _ = price_total(price_lines)
        body = [f"{name} submits this {'quotation' if base == 'quote_letter' else 'offer'} for the solicitation named above."]
        why = [t for _, t in _kinds(A.get("why_us", ""))][:3]
        if why: body.append(("Our reason for this offer:\n" if len(why) == 1 else "Why this offer fits the project:\n") + "\n".join("- " + _cap(t) + "." for t in why))
        if base == "quote_letter":
            body.append(f"Our total quoted price is {price_str(tot)}." if tot else "Our quoted price is itemized in the price schedule. [[ADD: total price]]")
        if amend: body.append(f"We acknowledge amendment{'s' if len(amend) > 1 else ''} {_and([i['id'][6:] for i in amend])}." + ("" if (rv_old or {}).get("_acked") else " [[CONFIRM: every amendment is acknowledged the way the solicitation requires]]"))
        body.append(f"This {'quotation' if base == 'quote_letter' else 'offer'} remains valid for {A['validity_days']} calendar days from the due date." if A.get("validity_days")
                    else "This offer remains valid for [[ADD: number of days the solicitation requires]] calendar days from the due date.")
        body.append(f"Please direct questions about this {'quotation' if base == 'quote_letter' else 'offer'} to {need('poc', 'point of contact: name, phone and email')}.")
        uei, cage = cd.get("uei") or A.get("uei"), cd.get("cage_code") or A.get("cage"); ids = ", ".join(x for x in (f"UEI {uei}" if uei else "", f"CAGE {cage}" if cage else "") if x)
        federal = (rv_old or {}).get("_federal", True)
        sig = A.get("signer") or "[[ADD: name and title of the person authorized to sign]]"
        from datetime import datetime, timezone, timedelta as _td
        today_et = (datetime.now(timezone.utc) - _td(hours=5)).date()
        return "\n\n".join([today_et.strftime("%B %-d, %Y"), "Contracting Officer\n" + (agency or "[[ADD: agency]]"), f"Subject: Solicitation {sol}, {title_n}"] + body
                           + ["Sincerely,", f"{sig}\n{name}" + (f"\n{ids}" if ids else "\n[[ADD: UEI and CAGE code]]" if federal else "")]), src
    if base == "overview":
        src += ["company profile", "your answers"]
        svc = _and([x if re.search(r"[A-Z]{2}", x) else x[0].lower() + x[1:] for x in cd.get("services") or [] if x]) or "[[ADD: the work you perform]]"
        p1 = f"{name} performs {svc} work" + (f" in {_and([STATE.get(x, x) for x in cd.get('regions')])}." if cd.get("regions") else ".")
        facts = []
        if A.get("years") and A.get("employees"): facts.append(f"The company has been in business for {A['years']} years and employs {A['employees']} people.")
        elif A.get("years"): facts.append(f"The company has been in business for {A['years']} years.")
        elif A.get("employees"): facts.append(f"We employ {A['employees']} people.")
        if cd.get("bonding_capacity"): facts.append(f"Our single-project bonding capacity is {_money(cd['bonding_capacity'])}" + (f" and our aggregate capacity is {_money(cd['aggregate_bonding'])}." if cd.get("aggregate_bonding") else ".") + " [[CONFIRM: your surety will support this amount for this project]]")
        if cd.get("certifications"): facts.append(f"{name} holds the following certifications: {', '.join(cd['certifications'])}. [[CONFIRM: each is current in SAM.gov]]")
        if cd.get("small_business") is True: facts.append(f"{name} is a small business. [[CONFIRM: small under the size standard for this solicitation's NAICS code]]")
        ids = ", ".join(x for x in (f"UEI {cd['uei']}" if cd.get("uei") else "", f"CAGE code {cd['cage_code']}" if cd.get("cage_code") else "") if x)
        if ids: facts.append(f"Registration: {ids}.")
        strengths = "\n".join(compose(A.get("strengths", ""), "What the company brings to this project"))
        parts = [p1, " ".join(facts)] + ([strengths] if strengths else [])
        if not A.get("years") and not A.get("employees") and not strengths:
            parts.append("[[ADD: optional: years in business, employees and recent comparable work, only what is accurate]]")
        return "\n\n".join(p for p in parts if p), src
    if base == "understanding":
        scope = [i for i in items if i["cat"] == "technical" and not i["id"].startswith("constraint_")]
        cons = [i for i in items if i["id"].startswith("constraint_")]
        src += ["solicitation scope (quoted)", "your answers"]
        ag = agency or "The agency"
        if re.match(r"U\.S\.|Department|National|Naval|Defense", ag): ag = "The " + ag
        lines = [f"{ag} needs a contractor to:"] + (["- " + _scope_line(i["quote"]) for i in scope[:6]] if scope else ["- [[ADD: the work described in the statement of work]]"])
        if cons:
            seen, cl = set(), []; plans = {q: (lab, A.get(a, "")) for a, lab, q, _ in conditions(req)}; done = sum(bool(v) for _, v in plans.values())
            for i in cons[:8]:
                if i["quote"] in seen: continue
                seen.add(i["quote"]); mine = plans.get(" ".join(i["quote"].split()), ("", ""))[1]
                ans = plan_text(mine)
                cl.append(f"- {COND.get(i['text'].rstrip('.'), i['text'].rstrip('.'))}: {_clause(_cap(re.sub(r'^the period of performance (is|shall be) ', '', ' '.join(i['quote'].split()), flags=re.I)), 150).rstrip('.')}." + (f" Our plan: {ans}" if ans else ""))
            lines += ["", "These conditions shape the work, and this is how we will meet them:" if done else "These conditions shape how we plan the work:"] + cl
        site = _kinds(A.get("site_known", ""))
        if site: lines += ["", "What we know about the site:"] + ["- " + _cap(t) + "." for _, t in site]
        if A.get("site_visit_done", "").lower() in ("yes", "y", "true"): lines += ["", "Our team attended the site visit. [[CONFIRM: who attended and when]]"]
        rk = [t for _, t in _kinds(A.get("risks", ""))]
        lines += [""] + (["The risks we see, and our answer to each:"] + ["- " + _cap(t) + "." for t in rk] if rk else ["[[ADD: optional: in two or three sentences, the risks you see on this job and how your approach addresses them]]"])
        return "\n".join(lines), src
    if base in ("technical", "capability"):
        src += ["your answers"]
        out = []
        ap = steps(A.get("approach", ""))
        out += (["## Approach"] + (["We will carry out the work in this order:"] + ap if len(ap) > 2 else [x.split(". ", 1)[1] if re.match(r"\d+\. ", x) else x for x in ap])) if ap else ["## Approach", "[[ADD: how you will do the work, step by step]]"]
        if len(ap) in (1, 2): out = ["## Approach"] + compose(A.get("approach", ""), "Work included")
        for qid, head, lead in (("materials", "Materials", "Materials for this project"), ("equipment", "Equipment", "Equipment for this project"),
                                ("protection", "Protection of the building, occupants and work area", "How we will protect them"), ("inspections", "Inspections and testing", "Inspections and tests we will carry out")):
            ln = compose(A.get(qid, ""), lead)
            if ln: out += ["", "## " + head] + ln
            if ln and qid == "materials" and standing_line(A.get("materials_status"), "materials"): out.append(standing_line(A["materials_status"], "materials"))
        if base == "technical" and not any(A.get(q) for q in ("materials", "equipment", "protection", "inspections")):
            out += ["", "[[ADD: optional: materials, equipment, protection and inspections, only what you will actually do]]"]
        return "\n".join(out), src
    if base == "staffing":
        src += ["your answers"]
        out = []
        if A.get("pm_name"): out.append(f"Project manager: {_clean_line(A['pm_name'])}.")
        if A.get("super_name"): out.append(f"Site superintendent: {_clean_line(A['super_name'])}.")
        need_full = any(re.search(r"full[- ]?time[^.]{0,40}superintendent|superintendent[^.]{0,80}(?:full[- ]?time|at all times)", i["quote"] or "", re.I) for i in items)
        full = ("A" if re.search(r"\bshifts?\b", A.get("super_name") or "", re.I) else "The") + " superintendent will be on site at all times while work is in progress." if A.get("super_full", "").lower() in ("yes", "y", "true") else "[[CONFIRM: a superintendent will be on site full time, as the solicitation requires. Answer the question above]]" if need_full and out else ""
        st = A.get("staff_status")
        if out and st == "proposed": out = [re.sub(r"^(Project manager|Site superintendent):", r"Proposed \1:", x).replace("Proposed Project", "Proposed project").replace("Proposed Site", "Proposed site") for x in out] + ["These people are proposed. They have not yet agreed to the assignment."]
        elif out and st == "agreed": out.append("They do not work for the company today. They have agreed in writing to work on this project. [[CONFIRM: you hold their signed commitment]]")
        elif out and st == "employed": out.append("They are current employees." if len(out) > 1 else "This person is a current employee.")
        if full: out.append(full)
        ql = compose(A.get("quals", ""), "Licenses and training they hold")
        if ql: out += [""] + ql + ["[[CONFIRM: each license or certificate is current and you can provide a copy]]"]
        if A.get("crew"): out.append(f"Peak crew size: {A['crew']} workers.")
        sub = [] if any(base_key(x["key"], x.get("title", "")) == "subcontracting" and x.get("included", True) for x in (rv_old or {}).get("_sections") or []) else compose(A.get("subs", ""), "Work we will subcontract")
        if sub: out += [""] + sub
        return "\n".join(out) if out else "[[ADD: key people you will assign, with their relevant experience]]", src
    if base == "schedule":
        src += ["your answers", "solicitation"]
        from app import consistency as CK
        pop = next((i for i in items if i["id"].startswith("constraint_period_of_performance")), None); lim = CK._days(pop["quote"]) if pop else None
        dur = int(A["duration"]) if A.get("duration", "").isdigit() else None
        out = [f"We will complete the work within {A['duration']} calendar days after notice to proceed." if A.get("duration") else "[[ADD: duration in calendar days after notice to proceed]]"]
        if dur and lim and dur < lim: out[0] += f" The solicitation allows {lim} days, {lim - dur} more than we plan to use."
        elif dur and lim and dur == lim: out[0] += " That matches the period of performance in the solicitation."
        elif dur and lim: out[0] += f" [[CONFIRM: the solicitation allows {lim} days and your answer is {dur}]]"
        elif pop: out.append(f"The solicitation states: \u201c{_shorten(pop['quote'], 200)}\u201d" + (" [[CONFIRM: your duration fits this]]" if A.get("duration") else ""))
        ph = CK.phases(A.get("phases", ""))
        if ph:
            seq = all(d for _, d in ph) and dur and sum(d for _, d in ph) == dur; day = 1; out += ["", f"The work runs in {len(ph)} phases:" if len(ph) > 1 else "Phase:"]
            for nm, d in ph:
                out.append(f"- Days {day} to {day + d - 1}: {_cap(nm)} ({d} days)." if seq else f"- {_cap(nm)}" + (f": {d} days." if d else ".")); day += d or 0
        bw = compose(A.get("before_work", ""), "Before work can start on site, these must be in place")
        if bw: out += [""] + (bw if len(bw) > 1 else ["Before work can start on site, this must be in place: " + re.sub(r"^We will |^Before work can start on site, these must be in place: ", "", bw[0])])
        if A.get("long_lead"):
            from app import schedule as SC
            out += ["", "Long-lead materials and what they depend on:"] + SC.prose(A, " ".join(i["quote"] for i in items if i.get("quote")))
        if A.get("lead_plan"): out.append(plan_text(A["lead_plan"]))
        return "\n".join(out), src
    if base == "quality":
        src += ["your answers"]
        q = compose(A.get("qc", ""), "Quality control on this project")
        for qid, lead in (("qc_who", "Who is responsible"), ("qc_points", "We stop and check the work at these points before going on")):
            ln = compose(A.get(qid, ""), lead)
            if qid == "qc_who" and ln: w_ = _clean_line(A[qid]).rstrip("."); ln = [f"{w_}{',' if ',' in w_ else ''} is responsible for quality control on this project."] if not re.search(r"\b(is|are|will)\b", w_) else [_cap(w_) + "."]
            if ln: q += ([""] if q else []) + ln
        return ("\n".join(q) if q else "[[ADD: how you check work: inspections, testing, submittals and punch lists]]"), src
    if base == "safety":
        src += ["your answers"]
        out = []
        if A.get("safety_lead"): out.append(f"{_clean_line(A['safety_lead'])}{',' if ',' in A['safety_lead'] else ''} is responsible for safety on site.")
        hz = compose(A.get("hazards", ""), "The main hazards on this job and how we will control them")
        if hz: out += [""] + hz
        dc = compose(A.get("safety_docs", ""), "Safety planning on this job")
        if dc: out += [""] + dc
        if A.get("safety_stats"): out += ["", f"Safety record: {_clean_line(A['safety_stats'])}. [[CONFIRM: documented and current]]"]
        if any(i["id"].startswith("constraint_safety") for i in items): out += ["", "[[CONFIRM: you will submit the safety plan the solicitation requires (for example an EM 385-1-1 accident prevention plan)]]"]
        return ("\n".join(out) if out else "[[ADD: who is responsible for safety and how you will control this job's hazards]]"), src
    if base == "management":
        src += ["your answers"]
        m = compose(A.get("pm", ""), "How we will manage the project")
        for qid, lead in (("reporting", "Reporting"), ("changes", "Questions, changes and problems on site")):
            ln = compose(A.get(qid, ""), lead)
            if ln: m += ([""] if m else []) + ln
        return ("\n".join(m) if m else "[[ADD: who manages the project and how you report progress]]"), src
    if base == "subcontracting":
        src += ["your answers"]
        s_ = compose(A.get("self_perform", ""), "Work our own crews will do"); sb = compose(A.get("subs", ""), "Work we will subcontract")
        if sb: s_ += ([""] if s_ else []) + sb + ([standing_line(A.get("subs_status"), "subs")] if standing_line(A.get("subs_status"), "subs") else [])
        ln = compose(A.get("sub_coord", ""), "How we coordinate subcontractors")
        if ln: s_ += [""] + ln
        return ("\n".join(s_) if s_ else "[[ADD: which work you self-perform and which you subcontract]]"), src
    if base == "past_performance":
        pps = (picks or {}).get("past_performance") or []
        src += ["Library past performance records"]
        if not pps: return "[[ADD: select comparable projects from your Library. Only real projects.]]", src
        from app.proposal import pp_block
        def rel(r):
            ks = _kinds(A.get(rel_id(r), "")); return "- How it compares with this project: " + " ".join(_cap(t) + "." for _, t in ks) if ks else ""
        return "\n\n".join((lambda b, x: b.split("\n", 1)[0] + ("\n" + x if x else "") + "\n" + b.split("\n", 1)[1])(pp_block(p), rel(p)) for p in pps), src
    if base == "pricing":
        src += ["your price lines"]
        tot, ok = price_total(price_lines)
        out = []
        if price_lines:
            quote = any(s.get("key") == "quote_letter" and s.get("included", True) for s in (rv_old or {}).get("_sections") or [])
            if not (quote and ok): out.append(f"Our total price is {price_str(tot)}, itemized in the schedule above." if ok else "Our price is itemized in the schedule above.")
        else:
            out.append("[[ADD: your price lines (enter them in the price schedule below)]]")
        if any(i["cat"] == "pricing" and "wage determination" in i["text"] for i in items):
            out.append("Our price uses the wage determination that applies to this solicitation. [[CONFIRM: you used the current rates for the right county and construction type]]" if A.get("wd_used", "").lower() in ("yes", "y", "true")
                       else "[[CONFIRM: your price uses the wage determination included in the solicitation]]")
        for qid, lead in (("price_basis", "Our price includes"), ("price_assume", "Our price is based on these assumptions")):
            ln = compose(A.get(qid, ""), lead)
            if ln: out.append("\n".join(ln) + (" [[CONFIRM: the solicitation allows assumptions with the price]]" if qid == "price_assume" else ""))
        return "\n\n".join(out or [f"Our total price is {price_str(price_total(price_lines)[0])}, itemized in the schedule above."]), src
    if base == "compliance":
        src += ["solicitation requirements", "your sections"]
        rows = matrix(req, (rv_old or {}).get("_sections") or [], (rv_old or {}).get("_elig"))
        if not rows: return "[[ADD: the notice text states no requirements to list; build this from the full solicitation]]", src
        out = ["This table lists the requirements found in the solicitation notice and where this offer addresses each one.", ""]
        for lab, q, where, st in rows:
            out.append(f"- {lab}: " + (f"see \u201c{where}\u201d." if st == "answered" else f"see \u201c{where}\u201d. [[CONFIRM: that section covers this. It doesn't use the same words]]" if st == "look" else re.sub(r"(?<![.\]])$", ".", where) if st == "separate" else f"[[ADD: answer this in \u201c{where}\u201d first]]" if where else "[[ADD: where your offer answers this]]"))
        return "\n".join(out + ["", "[[CONFIRM: you added the requirements that are only in the solicitation's attachments]]"]), src
    if base in ("acknowledgments", "documents"):
        src += ["solicitation (forms and amendments)"]
        forms = [i for i in items if i["cat"] == "forms"]
        if not (forms or amend): return "[[ADD: forms and documents the solicitation requires]]", src
        # The export adds a table of the actual documents and how each is provided, from the Package tab. Nothing is called included here.
        out = ["These are the forms and documents for this offer and how each one reaches the agency."]
        if amend: out.append(f"We acknowledge {'Amendments' if len(amend) > 1 else 'Amendment'} {_and([i['id'][6:] for i in amend])}." + ("" if (rv_old or {}).get("_acked") else " [[CONFIRM: you have read every amendment and acknowledged each one the way the solicitation requires]]"))
        return "\n\n".join(out), src
    return f"[[ADD: content for {title}, following the solicitation's instructions for this section]]", src


def _shorten(s, n=240):
    s = " ".join((s or "").split())
    return s if len(s) <= n else s[: n - 1].rsplit(" ", 1)[0] + "\u2026"


# ================================================================== claim check
BRANDS = r"\b(GAF|Carlisle|Firestone|Johns Manville|Sika|Sarnafil|Duro-?Last|Versico|Tremco|Trane|Carrier|Lennox|York|Daikin|Mitsubishi|Liebert|Siemens|Honeywell|Johnson Controls|Schneider|Kohler|Sherwin[- ]Williams|Benjamin Moore|PPG|Owens Corning)\b"
CLAIM_RULES = [
    ("certification", r"\b(8\(a\)|hubzone|sdvosb|service[- ]disabled|vosb|veteran[- ]owned|edwosb|wosb|women[- ]owned|minority[- ]owned|\bDBE\b|\bMBE\b|\bISO\s?9001\b|certified)\b"),
    ("license", r"\b(licensed|license (no|number|#)|licen[cs]e holder|class a contractor)\b"),
    ("past_performance", r"\b([Ww]e|[Oo]ur (company|team|firm)|[A-Z][a-z]+ (Construction|Mechanical|Roofing|Contracting))\b\s+(have |has |previously |recently |successfully |already )+(completed|delivered|performed|done|built|renovated|replaced|installed)\b[^.]{0,120}\b(projects?|contracts?|buildings?|facilit\w+|roofs?|systems?|for (the )?[A-Z])|\b([Ww]e|[Oo]ur (company|team|firm))\s+(completed|delivered|performed)\b[^.]{0,120}\b(projects?|contracts?|for (the )?[A-Z])"),
    ("references", r"\b(references? (available|include|from)|reference:|point of contact at|POC at)\b"),
    ("years", r"\b(\d+|one|two|three|five|ten|fifteen|twenty|thirty)\+?\s+years?\b[^.]{0,30}\b(experience|in business|serving|of service)\b|\bsince (19|20)\d\d\b|\bdecades? of\b"),
    ("employees", r"\b(\d{1,4}|dozens of|hundreds of)\s+(full[- ]time\s+)?(employees|staff|workers|craftsmen|tradesmen|professionals|technicians)\b"),
    ("safety_stats", r"\b(EMR|experience modification|TRIR|DART|lost[- ]time|recordable|zero (incidents|accidents|injuries)|no (lost[- ]time )?(incidents|accidents|injuries)|accident[- ]free|perfect safety record|OSHA 30)\b"),
    ("equipment", r"\b(we|our company|our firm)\s+(own|owns|operate|maintain)s?\b[^.]{0,60}\b(equipment|fleet|crane|lift|trucks?|excavators?|machinery)\b|\bcompany[- ]owned (equipment|fleet)\b"),
    ("bonding", r"\b(bonded|bonding (is )?(approved|secured|in place|confirmed)|surety (has )?(approved|committed|confirmed))\b"),
    ("insurance", r"\b(fully insured|insured (up )?to|insurance (coverage )?of \$|general liability (of|coverage)|\$\d[\d,.]*\s*(million )?(in )?(general liability|coverage))\b"),
    ("commitment", r"\b(supplier|manufacturer|distributor|vendor|subcontractor|surety)s?\b[^.]{0,40}\b(has|have) (committed|confirmed|agreed|guaranteed|reserved|approved)\b|\b(materials?|equipment|units?|membrane|submittals?|product data)\b[^.]{0,30}\b(is|are|has been|have been) (already )?(ordered|secured|reserved|procured|on order|in stock|approved|delivered)\b|\bwe (have )?(already )?(secured|reserved|ordered|locked in|procured)\b"),
    ("schedule", r"\b(complete|completion|finish|deliver)\w*\b[^.]{0,40}\b(within|in)\s+\d+\s+(calendar |working )?(days|weeks|months)\b|\bahead of schedule\b|\bon time\b"),
    ("material", BRANDS + r"|\b\d{2,3}[- ]mil\b"),
    ("pricing", r"\$\s?\d[\d,]*(\.\d\d)?\b(?![^.]{0,40}(bonding|aggregate|capacity))|\b(lowest price|discount|no additional cost|at no cost)\b"),
    ("capability", r"\b(industry[- ]leading|best[- ]in[- ]class|unmatched|unparalleled|leading provider|premier|world[- ]class|proven track record)\b"),
    ("technical_commitment", r"\b((?<!bid )guarantee[ds]?|warrant(y|ies) of \d+|\d+[- ]year warranty|24/7|around[- ]the[- ]clock|within \d+ hours|same[- ]day response|we will exceed)\b"),
    ("site_visit", r"\b(we|our team|our (project )?manager|our superintendent)\b[^.]{0,30}\b(visited|attended the site visit|walked the site|toured the site|inspected the site)\b"),
    ("acknowledgment", r"\b(we|this offer)\b[^.]{0,20}\backnowledges?\b[^.]{0,40}\bamendments?\b"),
]
CLAIM_LABEL = {"certification": "certification or socioeconomic status", "license": "license", "past_performance": "past performance",
               "references": "references", "years": "years of experience", "employees": "employee count", "safety_stats": "safety statistics",
               "equipment": "equipment ownership", "bonding": "bonding approval", "insurance": "insurance coverage", "schedule": "schedule commitment",
               "material": "material or product", "commitment": "supplier, subcontractor or approval commitment", "pricing": "price", "capability": "capability claim", "technical_commitment": "technical commitment",
               "site_visit": "completed site visit", "acknowledgment": "amendment acknowledgment"}


def _num_tokens(s):
    out = set()
    for t in re.findall(r"\d[\d,]*(?:\.\d+)?", s or ""):
        t = t.replace(",", "")
        if "." in t: t = t.rstrip("0").rstrip(".")
        out.add(t)
    return out


def claim_check(text, cd, support_text="", answers=None, acks=None, notice_text=""):
    """Sentences that make a claim needing proof, and whether anything the contractor entered supports it.
    Returns [{kind, label, sentence, supported, reason}]. Text inside [[CONFIRM: ...]] markers is already flagged."""
    A = {k: str(v or "") for k, v in (answers or {}).items()}
    sup = " ".join([support_text or "", " ".join(A.values()), " ".join(cd.get("certifications") or []), " ".join(cd.get("services") or [])]).lower()
    nums = _num_tokens(sup); certs = {c.lower() for c in cd.get("certifications") or []}
    out = []
    clean = MARK.sub(" ", text or "")
    nt = " ".join((notice_text or "").split()).lower()
    def _drop_quotes(m_):
        q = " ".join(m_.group(1).split()).rstrip("\u2026").lower()
        return " " if q[:60] and q[:60] in nt else m_.group(0)
    clean = re.sub(r"\u201c([^\u201d]{12,})\u201d", _drop_quotes, clean)       # the solicitation's own words, quoted, are not our claims
    for para in clean.split("\n"):
        for s in _sentences(para):
            core = re.sub(r"^\s*(?:[-*\u2022]|\d+[.)])\s*", "", s).strip(); core = " ".join(core.split(": ", 1)[-1].split()).rstrip(".\u2026").lower()
            lab = re.sub(r":\s*(?:see |see$|instruction for |applies after award).*$", "", re.sub(r"^\s*[-*\u2022]\s*", "", s), flags=re.I); lab = [" ".join(x.split()).rstrip(".").lower() for x in (lab, lab.split(": ", 1)[-1])] if lab != s else []       # a line of the requirements table
            if any(len(x) > 25 and x in nt for x in lab): continue
            if len(core) > 25 and core in nt: continue                                    # restates the solicitation, not a claim about the company
            for kind, pat in CLAIM_RULES:
                m = re.search(pat, s, re.I) if kind not in ("past_performance",) else re.search(pat, s)
                if not m: continue
                frag = m.group(0); low = s.lower(); ok, why = False, ""
                if kind == "certification":
                    word = frag.lower()
                    ok = any(c in low or word in c for c in certs) and word != "certified" or (word == "certified" and any(c in low for c in certs))
                    why = "Your profile lists it." if ok else "Your company profile doesn't list this certification or status."
                elif kind in ("years", "employees", "safety_stats", "insurance", "pricing"):
                    n = _num_tokens(frag) or _num_tokens(s)
                    ok = bool(n) and n <= nums | _num_tokens(notice_text if kind == "pricing" else "")
                    if kind == "pricing" and re.search(r"bonding|capacity|aggregate", s, re.I): continue
                    if kind == "pricing" and re.search(r"lowest price|discount|no additional cost|at no cost", frag, re.I): ok = False
                    why = "The number matches something you entered." if ok else "No number you entered supports it."
                elif kind == "material":
                    ok = frag.lower() in sup or frag.lower() in (notice_text or "").lower()
                    why = "You named it, or the solicitation does." if ok else "Neither your answers nor the solicitation names it."
                elif kind == "schedule":
                    n = _num_tokens(frag); ok = bool(n) and n <= _num_tokens(A.get("duration", "") + " " + A.get("phases", ""))
                    if frag.lower() in ("on time", "ahead of schedule"): ok = False
                    if not ok and re.search(r"\b(we|they|both|crew|team|all|it) (?:[a-z]+ly )?(finished|completed|restored|delivered|replaced|handed)|\b(finished|completed|restored|delivered)\b", s, re.I) and " ".join(re.sub(r"^\s*[-*\u2022]\s*", "", s).lower().split()).rstrip(".") in " ".join(sup.split()): ok = True      # a past result, in the contractor's own words
                    why = "You wrote it, or it matches your schedule answers." if ok else "Your schedule answers don't say this."
                elif kind == "site_visit":
                    ok = A.get("site_visit_done", "").lower() in ("yes", "y", "true"); why = "You said you attended." if ok else "You haven't said you attended the site visit."
                elif kind == "acknowledgment":
                    ok = bool((acks or {}).get("amendments")); why = "You marked amendments as acknowledged." if ok else "No amendment is marked acknowledged."
                elif kind == "commitment":
                    if re.search(r"\b(when|once|after|until|while|as soon as|the day|if|before|unless|upon|by the time)\b", re.split(r"[.;]", s[:m.end()])[-1], re.I): continue      # a condition, not a claim that it has happened
                    sub = bool(re.search(r"subcontractor", frag, re.I)); st = A.get("subs_status" if sub else "materials_status", "")
                    ok = st == "confirmed" and not re.search(r"approved|delivered|surety|in stock|order", frag, re.I)
                    why = "You said it is confirmed in writing." if ok else "Nothing is approved, ordered or delivered before award unless you can show it. Say planned, requested or quoted instead."
                elif kind == "bonding":
                    ok = False; why = "Bonding for a specific job is confirmed by your surety, not by your profile capacity."
                elif kind == "equipment":
                    noun = re.search(r"(equipment|fleet|crane|lift|truck|excavator|machinery)", frag, re.I)
                    stem = noun.group(1).lower() if noun else "equipment"
                    ok = bool(re.search(r"\bown\w*\b[^.;\n]{0,40}" + stem, A.get("equipment", "").lower()))
                    why = "You said you own it." if ok else "You haven't said you own this equipment."
                elif kind == "past_performance":
                    words = {w.lower() for w in re.findall(r"[A-Z][A-Za-z]{3,}", s)} - {"we", "our", "the", "this", "that"}
                    ok = bool(words) and sum(1 for w in words if w in sup) >= max(1, len(words) // 2)
                    why = "It matches a past performance record you entered." if ok else "No past performance record you entered matches it."
                else:
                    ok = frag.lower() in sup; why = "You wrote this in your own answers or records." if ok else "Nothing you entered supports it."
                out.append({"kind": kind, "label": CLAIM_LABEL[kind], "sentence": s[:400], "match": frag[:80], "supported": ok, "reason": why})
    return out


def mark_unsupported(text, flags):
    """Wrap each unsupported claim sentence in a [[CONFIRM: ...]] marker so it can't pass as an approved fact."""
    out = text; by = {}
    for f in flags:
        if not f["supported"]: by.setdefault(f["sentence"], []).append(f["label"])
    for s, labs in by.items():
        if s in out and f"[[CONFIRM: {s}" not in out:
            out = out.replace(s, f"[[CONFIRM: {s.replace(']', ')')} (unsupported {', '.join(dict.fromkeys(labs))}: keep only if true and documented)]]", 1)
    return out


# ================================================================== readiness
GROUPS = [
    ("changes", "Solicitation changes to check", True),
    ("sections", "Required sections remaining", True), ("questions", "Unanswered required questions", True),
    ("documents", "Missing documents and forms", True), ("signatures", "Missing signatures", True),
    ("amendments", "Amendments not acknowledged", True), ("placeholders", "Blanks to fill or confirm", True),
    ("claims", "Unsupported claims", True), ("consistency", "Does the proposal agree with itself?", True), ("generated", "Drafted sections to review", True),
    ("eligibility", "Eligibility to confirm yourself", False), ("deliveries", "Separate deliveries not confirmed", False), ("optional", "Optional improvements", False), ("manual", "Can't be checked automatically", False),
]


# Wording earlier versions wrote into saved proposals that said more than anyone knew.
RETIRED = [("Confirmed in SAM.gov and the representations", "Nothing was checked in SAM.gov."), ("Listed in the package", "That was written whether or not a file was there."), ("days for weather and approvals", "That reason wasn't yours.")]
# Sentences this app writes that only stand once the contractor has confirmed the matching item for this offer.
ELIG_SAY = {"setaside": r"the offeror states that it (?:holds|is small under|is eligible under)", "size": r"the offeror states that it is small under", "sam": r"the offeror states that its SAM\.gov registration is active", "reps": r"the offeror states that its representations are current"}


def readiness(prop, req, cd, support_text="", today=None, notice_text=""):
    """What remains before this proposal is ready, grouped, each with where to fix it. 'ready' only when every
    mandatory group is empty. Progress counts only what this solicitation requires."""
    today = today or date.today()
    G = {g: [] for g, _, _ in GROUPS}
    secs = [s for s in prop.get("sections") or [] if s.get("included", True)]
    answers = prop.get("answers") or {}; acks = prop.get("acks") or {}
    sigs = set(prop.get("signatures") or [])
    def go(tab, section=None, field=None): return {"tab": tab, **({"section": section} if section else {}), **({"field": field} if field else {})}
    req_total = 0; req_done = 0
    for c in prop.get("_changes") or []:
        req_total += 1
        where = c["sections"][0]["key"] if c.get("sections") else None
        t = f"{c['label']} changed" if c["before"] and c["after"] else f"{c['label']} added" if c["after"] else f"{c['label']} removed"
        G["changes"].append({"text": f"{t}. " + (f"Now: {_shorten(c['after'], 180).rstrip('.')}. " if c["after"] else f"Was: {_shorten(c['before'], 180).rstrip('.')}. ") + c["action"], "go": go("changes", field=c["id"]), "change": c["id"], "sections": [x["title"] for x in c.get("sections") or []]})
    for c in prop.get("_doc_conflicts") or []:
        if c.get("set"):
            seen_v = []; [seen_v.append(f"{s['label']} says {s['value']}") for s in c["says"] if f"{s['label']} says {s['value']}" not in seen_v]
            last = next((s for s in reversed(c["says"]) if s["value"] != c["notice"]), c["says"][-1])
            G["consistency"].append({"text": f"{c['label']}: the buyer's documents give different answers. {'. '.join(seen_v[:5])}. Say which one controls.", "go": {"tab": "req", "opp_docs": True}, "kind": "contradiction", "a": {"where": c["says"][0]["label"], "quote": _shorten(c["says"][0]["quote"], 160)}, "b": {"where": f"{last['label']}{', page ' + str(last['page']) if last['page'] else ''}", "quote": _shorten(last["quote"], 160)}}); continue
        G["consistency"].append({"text": f"{c['label']}: the notice says {c['notice']}, but \u201c{c['doc']}\u201d says {c['document']}" + (f" (page {c['page']})" if c.get("page") else "") + ". Say which is right in the opportunity's Documents section.", "go": {"tab": "req", "opp_docs": True}, "kind": "contradiction"})
    for d_ in prop.get("_doc_unread") or []:
        if d_.get("amendment"): G["consistency"].append({"text": f"You haven't marked \u201c{d_['name']}\u201d as read. It may change the work, the price or the forms. Read it, then tick that you did.", "go": {"tab": "req", "opp_docs": True}, "kind": "confirm"}); continue
        G["consistency"].append({"text": f"\u201c{d_['name']}\u201d was {'only partly read' if d_['status'] == 'partly_read' else 'not read'} by ConstructBid{d_.get('unread_say') or ''}. A deadline, form or limit could be on a page it couldn't read. Read those pages yourself, then mark it as read.", "go": {"tab": "req", "opp_docs": True}, "kind": "confirm"})
    for s in secs:
        base = base_key(s["key"], s.get("title", ""))
        body = s.get("body") or ""
        marks = MARK.findall(body)
        if s.get("required"):
            req_total += 1
            if not body.strip(): G["sections"].append({"text": f"\u201c{s['title']}\u201d is required and not written yet.", "go": go("work", s["key"])})
            elif any(k == "ADD" for k, _ in marks): G["sections"].append({"text": f"\u201c{s['title']}\u201d is required and still has {sum(1 for k, _ in marks if k == 'ADD')} item(s) to write.", "go": go("work", s["key"])})
            else: req_done += 1
        elif not body.strip():
            G["optional"].append({"text": f"\u201c{s['title']}\u201d is included but empty. Write it or leave it out.", "go": go("work", s["key"])})
        for q in QUESTIONS.get(base, []):
            if q["required"] and s.get("required", False) and not str(answers.get(q["id"]) or "").strip() and not body.strip():
                G["questions"].append({"text": f"{s['title']}: {q['q']}", "go": go("work", s["key"], q["id"])})
        for k, v in marks:
            G["placeholders"].append({"text": f"{s['title']}: {'write' if k == 'ADD' else 'confirm'} {re.sub(r'^optional: ?', '(optional) ', v[:140])}", "go": go("work", s["key"])})
        if s.get("status") in ("generated", "suggested") and not s.get("reviewed"):
            G["generated"].append({"text": f"\u201c{s['title']}\u201d has {'AI-assisted' if s.get('gen_source') == 'ai' else 'suggested'} wording to review.", "go": go("work", s["key"])})
        for f in claim_check(body, cd, support_text, answers, acks, notice_text):
            if not f["supported"]:
                G["claims"].append({"text": f"{s['title']}: {f['label']}: \u201c{_shorten(f['sentence'], 140).rstrip('.')}.\u201d {f['reason']}", "go": go("work", s["key"])})
    from app import package as PK, consistency as CK, docfmt as DF
    rs = {x["id"]: x for x in PK.rows(prop, req, prop.get("_docs") or {})}
    done_ = lambda x: x["settled"] or x["planned"] or x["state"] in ("signed", "confirmed")
    for x in rs.values():
        if x["planned"]: G["deliveries"].append({"text": f"{x['name'].split(' (')[0]}: {x['plan']}", "go": go("pack", field=x["id"])})
        elif x["standing"] == "dispatched": G["deliveries"].append({"text": f"{x['name'].split(' (')[0]}: you recorded it as sent. Record the date it was received once you know it arrived.", "go": go("pack", field=x["id"])})
        if x["group"] == "extra" and not done_(x): G["documents"].append({"text": f"{x['name']}: {x['label'].lower()}. {x['next'][0] if x['next'] else ''}", "go": go("pack", field=x["id"])})
    for s in secs:
        for nm, lab in PK.false_included(s.get("body") or "", list(rs.values())):
            G["claims"].append({"text": f"{s['title']} says more about {nm} than the Package tab does, where it is \u201c{lab.lower()}\u201d. Change the wording, or attach the file or record the delivery.", "go": go("work", s["key"])})
        for old_, why_ in RETIRED:
            if old_.lower() in (s.get("body") or "").lower(): G["claims"].append({"text": f"{s['title']} still has older wording, \u201c{old_}\u201d. {why_} Start a new draft of this section or change the line.", "go": go("work", s["key"])})
        for e in prop.get("_elig") or []:
            say = ELIG_SAY.get(e["id"])
            if e["blocks_submission"] and say and re.search(say, MARK.sub(" ", s.get("body") or ""), re.I): G["claims"].append({"text": f"{s['title']} states your {e['label'].lower() if e['label'] != e['label'].upper() else e['label']}, but it isn't confirmed for this offer: {e['evidence']} Confirm it on the Requirements tab.", "go": go("req", field="eligibility")})
    for e in prop.get("_elig") or []:
        if e["blocks_submission"]: G["eligibility"].append({"text": f"{e['label']}: {e['evidence']} {e['next']}".strip(), "go": go("req", field="eligibility"), "elig": e["id"]})
    prop = {**prop, "_notice": notice_text}
    from app import schedule as SC
    if any(base_key(s["key"], s.get("title", "")) == "schedule" for s in secs):
        sk = next(s["key"] for s in secs if base_key(s["key"], s.get("title", "")) == "schedule")
        G["manual"] += [{"text": f["text"], "go": go("work", sk, f["field"])} for f in SC.analyze(answers, notice_text)["findings"] if f["level"] == "note"]
    from app import crosscheck as XC
    answered = []
    for c in CK.checks(prop, req, cd, price_total(prop.get("price_lines"))[0] or None, show_all=True):
        if c["answered"]: answered.append({"id": c["id"], "text": c["text"], "reason": c["reason"]}); continue
        G["consistency"].append({"text": c["text"], "go": c["go"], "kind": c["kind"], **({"settle": c["settle"]} if c.get("settle") else {"confirm": c["id"], "why": c["kind"] in XC.NEEDS_REASON})})
    SC2 = CK.solicitation_conflicts(notice_text, acks)
    for f in XC.review(prop, req, cd, notice_text, list(rs.values()), prop.get("_pps") or [], prop.get("_sheets") or []):
        if f["answered"]: answered.append({"id": f["id"], "text": f["text"], "reason": f["reason"]}); continue
        G["consistency" if f["kind"] in ("contradiction", "missing", "confirm") else "optional" if f["kind"] == "advisory" else "manual"].append({k: f[k] for k in ("text", "go", "go2", "kind", "a", "b")} | ({"confirm": f["id"], "why": f["kind"] in XC.NEEDS_REASON} if f["kind"] != "advisory" else {}))
    from app import compare as CP
    lost_ = [o["quote"].rstrip("\u2026. ") for c in SC2 if c["state"] != "open" for o in c["options"] if o["n"] != c["follow"]]; nt_ = notice_text or ""
    for q in lost_: nt_ = re.sub(re.escape(q).replace("\\ ", r"\s+") + r"[^.]*\.?", " ", nt_)                       # a sentence nobody follows any more isn't something to compare with
    cmp_ = CP.rows(prop, nt_) if any((s.get("body") or "").strip() for s in secs) else []; seen_ = set(acks.get("checked") or [])
    for c in cmp_: c["ok"] = c["id"] in seen_
    left_ = [c for c in cmp_ if not c["ok"]]
    if left_: G["consistency"].append({"text": f"Read {len(left_)} {'requirement' if len(left_) == 1 else 'requirements'} next to what you wrote. ConstructBid can't tell when two differently worded sentences disagree, so this check is yours.", "go": None, "kind": "confirm", "compare": True})
    for i in req["items"]:
        if i["cat"] == "forms":
            req_total += 1; x = rs[i["id"]]
            if not done_(x): G["documents"].append({"text": f"{i['text']}: {x['label'].lower()}. {x['next'][0] if x['next'] else ''}", "go": go("pack", field=i["id"])})
            else: req_done += 1
        if i["cat"] == "signatures":
            req_total += 1; x = rs.get("form_" + i["id"][4:])
            if i["id"] not in sigs and not (x and (x["signed"] or x["planned"] or x["state"] in ("dispatched", "delivered", "na"))): G["signatures"].append({"text": i["text"], "go": go("pack" if x else "req", field=x["id"] if x else i["id"])})
            else: req_done += 1
        if i["cat"] == "amendments" and i["id"].startswith("amend_"):
            req_total += 1
            if i["id"][6:] not in set(acks.get("amendments") or []) and not done_(rs[i["id"]]): G["amendments"].append({"text": f"Amendment {i['id'][6:]} isn't marked acknowledged.", "go": go("pack", field=i["id"])})
            else: req_done += 1
        if i["cat"] == "attachments" and i["level"] == "attachment":
            req_total += 1
            if not acks.get("attachments_read"): G["documents"].append({"text": "Solicitation attachments aren't marked as read.", "go": go("req", field="attachments")})
            else: req_done += 1
        if i["cat"] == "site_visit" and i["level"] == "required" and str(answers.get("site_visit_done", "")).lower() not in ("yes", "y", "true"):
            G["manual"].append({"text": "A mandatory site visit is listed. Answer whether you attended (Understanding of the project).", "go": go("work", "understanding", "site_visit_done")})
    psec = next((s for s in secs if base_key(s["key"], s.get("title", "")) == "pricing"), None)
    if psec and not (prop.get("price_lines") or []):
        G["sections"].append({"text": "No price entered. Add your price lines.", "go": go("work", psec["key"], "price_lines")})
    sp = DF.spec(req); pl_ = next((c for c in SC2 if c["key"] == "page_limit" and c["follow"]), None)
    if pl_ and sp.get("limit"): sp = {**sp, "limit": {**sp["limit"], "pages": pl_["follow"]}}
    est = DF.estimate(prop, sp, len(rs)); lim = est["limit"]
    if lim:
        what = {"technical": "The technical volume", "past_performance": "The past performance volume", "pricing": "The price volume"}.get(lim["scope"], "The whole document")
        t = f"{what} is about {lim['estimate']} page{'s' if lim['estimate'] != 1 else ''} in {est['basis']}. The limit is {lim['pages']}."
        cid = CK._id("pages", lim["estimate"], lim["pages"])
        if lim["over"] and not CK.settled(acks, cid): G["consistency"].append({"text": t + " Shorten it, or say what the finished file's own count is.", "go": go("export"), "confirm": cid, "why": True, "kind": "contradiction"})
        elif lim["over"]: answered.append({"id": cid, "text": t, "reason": str((acks.get("reasons") or {}).get(cid) or "")})
        else: G["manual"].append({"text": t + " This is an estimate; check the finished file.", "go": go("export")})
    elif any(i["cat"] == "page_limits" and i["source"] != "missing" for i in req["items"]):
        q_ = next(i for i in req["items"] if i["cat"] == "page_limits" and i["source"] != "missing")
        G["manual"].append({"text": f"Page limit in the solicitation: \u201c{_shorten(q_['quote'], 140)}\u201d. The document is about {est['total']} page(s) in {est['basis']}; check the finished file.", "go": go("export")})
    d = None
    for i in req["items"]:
        if i["id"] == "deadline" and (prop.get("due_date") or ""):
            pass
    due = prop.get("due_date") or ""
    if due:
        try:
            d = (date.fromisoformat(due[:10]) - today).days
            if d < 0: G["manual"].append({"text": "The deadline has passed.", "go": go("req", field="deadline")})
        except ValueError: pass
    G["manual"] += [{"text": "Compliance with every instruction in the full solicitation (ConstructBid reads only the notice text it has).", "go": go("req")},
                    {"text": "Prices match the solicitation's schedule and arithmetic in the agency's own form.", "go": go("work", "pricing")}]
    mandatory = [g for g, _, m in GROUPS if m]
    blocking = sum(len(G[g]) for g in mandatory)
    order = {k: n for n, (k, _, _) in enumerate(XC.KINDS)}; G["consistency"].sort(key=lambda x: order.get(x.get("kind"), 9))
    G["manual"] += [{"text": f["text"], "go": f["go"] or go("work"), "kind": "unverifiable"} for f in XC.cannot_check()]
    say = [f"The solicitation gives two answers on the {c['label']} ({c['options'][0]['n']} or {c['options'][1]['n']}). You are following {c['follow']}, the stricter one, without an answer from the contracting officer." for c in SC2 if c["state"] == "assumed"]
    say += [f"The app raised this and you kept it: {a['text'].rstrip()} Your reason: {a['reason'].rstrip('.')}." for a in answered if a["reason"]]
    cd_ = (prop.get("_controls") or {}).get("bid_deadline"); due_says = crosscheck_due(cd_["value"]) if cd_ else ""
    return {"due_controls": {"date": due_says, **cd_} if due_says and due_says != (prop.get("due_date") or "")[:10] else None, "ready": blocking == 0, "blocking": blocking, "answered": answered, "carried": say, "compare": cmp_, "settled": [c for c in SC2 if c["state"] != "open"], "kinds": [{"id": k, "label": l, "blocks": b, "n": sum(1 for x in G["consistency"] if x.get("kind") == k)} for k, l, b in XC.KINDS[:3]], "deliveries": len(G["deliveries"]), "changes": len(G["changes"]),
            "groups": [{"id": g, "label": l, "mandatory": m, "items": G[g]} for g, l, m in GROUPS],
            "progress": {"done": req_done, "total": req_total, "note": "Counts only what this solicitation requires: required sections, forms, signatures, amendments and attachments."},
            "disclaimer": "This checklist finds common gaps. It does not check compliance with the solicitation and cannot guarantee the agency will accept your offer."}
