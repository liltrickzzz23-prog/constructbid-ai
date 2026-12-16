"""SAM.gov ingestion: parsing notices, grouping versions of the same procurement, and procurement stages.

Design rules
- Keep every field SAM.gov gives us that a contractor needs. Never invent missing values.
- One opportunity row per procurement (per company). A procurement is identified by its solicitation
  number within the same top-level agency. A new notice for the same procurement (an amendment, an update,
  or the next stage, such as Presolicitation -> Solicitation) updates that row in place and is recorded in
  its `versions` history and as an OppEvent. User status, notes and saved state are never overwritten.
- Older duplicate rows are never deleted: they are marked superseded_by=<primary row id> and hidden.
"""
import re, uuid, hashlib
from datetime import datetime, date, timedelta

SA_MAP = {"NONE": "Full & Open", "SBA": "Small Business", "SBP": "Small Business", "8A": "8(a)", "8AN": "8(a)", "HZC": "HUBZone", "HZS": "HUBZone",
          "SDVOSBC": "SDVOSB", "SDVOSBS": "SDVOSB", "VOSBC": "VOSB", "VOSBS": "VOSB", "WOSB": "WOSB", "WOSBSS": "WOSB",
          "EDWOSB": "EDWOSB", "EDWOSBSS": "EDWOSB", "IEE": "Indian Economic Enterprise", "ISBEE": "Indian Small Business", "": "Full & Open", None: "Full & Open"}

# Plain-English procurement stages. `accepting` = is the government taking offers right now (if not past due).
STAGES = {
    "presolicitation": dict(label="Presolicitation", accepting=False,
        means="Advance notice. The government plans to release a solicitation. It is not accepting bids yet.",
        action="Watch for the solicitation, confirm you're registered and eligible, and line up past performance and teaming partners."),
    "solicitation": dict(label="Open solicitation", accepting=True,
        means="The government is accepting offers.",
        action="Read the submission requirements, check the deadline, and start your bid checklist."),
    "combined": dict(label="Combined synopsis/solicitation", accepting=True,
        means="Notice and solicitation in one, usually for simpler or commercial buys. Offers are being accepted.",
        action="Read the instructions in the notice and attachments and start your bid checklist."),
    "sources_sought": dict(label="Sources sought", accepting=False,
        means="Market research. The agency is finding out who can do the work. No contract will be awarded from this notice.",
        action="Respond with a short capability statement if this is your work. Responses can influence whether it's set aside for small businesses."),
    "rfi": dict(label="Request for information", accepting=False,
        means="Market research or an information request. Not a bid.",
        action="Answer the questions asked if the work fits. Watch for a later solicitation."),
    "special": dict(label="Special notice", accepting=False,
        means="An announcement such as an industry day, event or other information. Not a bid.",
        action="Read it for dates and next steps."),
    "award": dict(label="Award notice", accepting=False,
        means="The contract has been awarded. No longer open for bids.",
        action="Note who won and for how much. Request a debrief if you bid."),
    "justification": dict(label="Justification", accepting=False,
        means="The agency explains why it bought from a specific source without full competition. Not open for bids.",
        action="Usually informational."),
    "sale": dict(label="Sale of surplus property", accepting=False, means="A sale, not a contract.", action="Usually not relevant."),
    "unknown": dict(label="Notice", accepting=False, means="SAM.gov notice of an unrecognized type.", action="Read the notice on SAM.gov."),
}

def stage_key(sam_type, title=""):
    t = (sam_type or "").lower()
    if "presol" in t: return "presolicitation"
    if "combined" in t: return "combined"
    if "sources sought" in t: return "sources_sought"
    if "award" in t: return "award"
    if "justification" in t: return "justification"
    if "sale of surplus" in t: return "sale"
    if "special" in t:
        return "rfi" if re.search(r"\b(RFI|request for information)\b", title or "", re.I) else "special"
    if "solicitation" in t: return "solicitation"
    if re.search(r"\b(RFI|request for information)\b", title or "", re.I): return "rfi"
    return "unknown"

def parse_deadline(raw):
    """Returns (YYYY-MM-DD or '', raw string). Keeps the raw value with its time and time zone."""
    if not raw: return "", ""
    for f in ("%Y-%m-%d", "%m/%d/%Y"):
        try: return datetime.strptime(raw[:10], f).strftime("%Y-%m-%d"), raw
        except Exception: pass
    return "", raw

def _code(x):
    if isinstance(x, dict): return x.get("code") or ""
    return x or ""

def _name(x):
    if isinstance(x, dict): return x.get("name") or ""
    return x or ""

def parse_notice(s, company_id, fallback_naics=""):
    """Turn one SAM.gov search result into opportunity fields. Missing values stay empty."""
    nid = s.get("noticeId", "")
    pop = s.get("placeOfPerformance") or {}
    state = _code(pop.get("state")); city = _name(pop.get("city")); zipc = pop.get("zip") or ""
    country = _code(pop.get("country"))
    if country and country not in ("USA", "US") and not state: state = ""
    due, raw = parse_deadline(s.get("responseDeadLine") or "")
    aw = s.get("award") or {}
    try: v = float(aw.get("amount") or 0)
    except Exception: v = 0
    pocs = [p for p in (s.get("pointOfContact") or []) if isinstance(p, dict)]
    primary = next((p for p in pocs if p.get("type") == "primary" and p.get("email")), None) or next((p for p in pocs if p.get("email")), None) or (pocs[0] if pocs else {})
    sa_code = s.get("typeOfSetAside")
    return {
        "id": f"sam-{uuid.uuid4().hex[:8]}", "company_id": company_id,
        "title": (s.get("title") or "Untitled").strip(), "agency": s.get("fullParentPathName", "") or "",
        "naics": s.get("naicsCode") or fallback_naics, "location": state or "",
        "due_date": due, "response_deadline_raw": raw or None, "value": v,
        "set_aside": SA_MAP.get(sa_code or "", s.get("typeOfSetAsideDescription") or sa_code or "Full & Open"),
        "scope": (s.get("description", "") or "")[:2000], "status": "new", "source": "sam.gov",
        "sam_notice_id": nid, "sam_sol_number": s.get("solicitationNumber", "") or "",
        "sam_posted_date": s.get("postedDate", "") or "", "sam_type": s.get("type", "") or "",
        "sam_base_type": s.get("baseType") or None, "sam_active": s.get("active") or None,
        "sam_archive_date": s.get("archiveDate") or None,
        "sam_link": s.get("uiLink") or (f"https://sam.gov/opp/{nid}/view" if nid else ""),
        "poc_name": primary.get("fullName") or "", "poc_email": primary.get("email") or "", "poc_phone": primary.get("phone") or "",
        "contacts": [{k: p.get(k) for k in ("type", "fullName", "title", "email", "phone")} for p in pocs] or None,
        "pop_city": city or None, "pop_state": state or None, "pop_zip": zipc or None,
        "psc_code": s.get("classificationCode") or None,
        "resource_links": list(s.get("resourceLinks") or []) or None,
    }

def top_agency(agency):
    return (re.split(r"[.]", agency or "")[0] or "").strip().upper()

_PIID13 = re.compile(r"^[A-Z0-9]{6}\d{2}[A-Z]\d{4}$")      # uniform federal PIID: office code(6) + FY(2) + type(1) + serial(4)
_AMEND_TAIL = re.compile(r"^(.{8,}?)(AMENDMENT|AMEND|AMD|MODIFICATION|MOD|QUESTIONSANDANSWERS|QANDA)\d{0,4}$")

def sol_base(sol):
    """Procurement number without a recognised amendment suffix. Only two forms are recognised: a word suffix
    (AMENDMENT1, MOD2, QUESTIONSANDANSWERS2) and a 4-digit modification number (or a State Dept QA2 suffix) on a
    standard 13-character federal number. Anything else is left as is."""
    s = re.sub(r"[^A-Z0-9]", "", (sol or "").upper())
    m = _AMEND_TAIL.match(s)
    if m: return m.group(1)
    if len(s) == 17 and _PIID13.match(s[:13]) and s[13:].isdigit(): return s[:13]
    if 14 <= len(s) <= 16 and _PIID13.match(s[:13]) and re.fullmatch(r"QA\d{1,2}", s[13:]): return s[:13]
    return s

def group_key(o):
    """Procurement identity: solicitation number (amendment suffixes removed) within a top-level agency. Falls back to notice id."""
    sol = sol_base(o.get("sam_sol_number"))
    if sol: return f"sol:{top_agency(o.get('agency'))}:{sol}"
    return f"nid:{o.get('sam_notice_id') or o.get('id')}"

_TITLE_STOP = {"the", "of", "and", "for", "at", "to", "in", "on", "a", "an", "amendment", "amd", "mod", "notice", "solicitation",
               "presolicitation", "combined", "synopsis", "rfq", "rfp", "ifb", "sources", "sought"}

def _agency_parts(a):
    return [re.sub(r"[^A-Z0-9]", "", p.upper()) for p in (a or "").split(".") if p.strip()]

def same_office(a, b):
    """Same contracting office: same department, and the same office where both name one (else the same sub-tier).
    Different offices of one agency are different buyers, even with an identical number."""
    A, B = _agency_parts(a), _agency_parts(b)
    if not A or not B or A[0] != B[0]: return False
    if len(A) >= 3 and len(B) >= 3: return A[-1] == B[-1]
    if len(A) >= 2 and len(B) >= 2: return A[1] == B[1]
    return False

def _title_tokens(t):
    return {w for w in re.findall(r"[a-z0-9]+", (t or "").lower()) if len(w) > 1 and w not in _TITLE_STOP}

def titles_agree(a, b):
    A, B = _title_tokens(a), _title_tokens(b)
    if not A or not B: return False
    inter = len(A & B)
    return inter / len(A | B) >= 0.5 or (inter >= 2 and (A <= B or B <= A))

def same_procurement(row, n):
    """A notice joins an existing procurement only with the same office, the same number (group_key) and agreeing
    titles. An identical number alone is not enough; when in doubt the notices stay separate."""
    return same_office(row.get("agency"), n.get("agency")) and titles_agree(row.get("title"), n.get("title"))

def is_past(o, today=None):
    d = o.get("due_date") or ""
    try: return bool(d) and datetime.strptime(d, "%Y-%m-%d").date() < (today or date.today())
    except Exception: return False

def is_open(o, today=None):
    """Whether the government is plausibly still accepting offers. Unknown deadline is not 'open'."""
    today = today or date.today()
    st = STAGES[stage_key(o.get("sam_type"), o.get("title"))]
    if not st["accepting"]: return False
    if (o.get("sam_active") or "").lower() == "no": return False
    d = o.get("due_date")
    if not d: return None
    try: return datetime.strptime(d, "%Y-%m-%d").date() >= today
    except Exception: return None

VERSION_FIELDS = ("sam_notice_id", "sam_type", "sam_posted_date", "due_date", "response_deadline_raw", "sam_link", "title")

def version_entry(o):
    return {k: o.get(k) for k in VERSION_FIELDS}

UPDATABLE = ("title", "agency", "naics", "location", "due_date", "response_deadline_raw", "set_aside", "scope", "sam_notice_id",
             "sam_posted_date", "sam_type", "sam_base_type", "sam_active", "sam_archive_date", "sam_link", "poc_name", "poc_email",
             "poc_phone", "contacts", "pop_city", "pop_state", "pop_zip", "pop_country", "psc_code", "resource_links")

STAGE_RANK = {"award": 4, "solicitation": 3, "combined": 3, "presolicitation": 2, "sources_sought": 1, "rfi": 1}
def stage_rank(sam_type):
    """Procurement progress: special notices, justifications and sales rank lowest."""
    return STAGE_RANK.get(stage_key(sam_type), 0)

def apply_new_version(row, new):
    """Update an existing opportunity row with a newer notice for the same procurement.
    Returns a dict describing what changed (for events). Never touches status, notes or outcome."""
    changes = {}
    old_type, old_due = row.sam_type or "", row.due_date or ""
    hist = list(row.versions or [])
    if not hist: hist.append({k: getattr(row, k, None) for k in VERSION_FIELDS})
    hist.append(version_entry(new))
    nr, orank = stage_rank(new.get("sam_type")), stage_rank(old_type)
    if nr < orank:
        # A later notice of an earlier stage (e.g. a sources sought posted after the solicitation) is kept in the
        # history but doesn't move the procurement backwards or replace its deadline.
        row.versions = hist; row.last_changed_at = datetime.utcnow()
        return {"updated": True}
    if nr > orank and not new.get("due_date"):
        # The old deadline belonged to the earlier-stage notice. Unknown is shown rather than a date that isn't this stage's.
        row.due_date = ""; row.response_deadline_raw = None
    for k in UPDATABLE:
        nv = new.get(k)
        if nv in (None, "", [], {}) and k not in ("sam_active",): continue   # never blank out data we had
        if getattr(row, k, None) != nv: setattr(row, k, nv)
    if (new.get("value") or 0) > 0 and not (row.value or 0): row.value = new["value"]
    row.versions = hist
    row.last_changed_at = datetime.utcnow()
    if row.description_status == "fetched" and new.get("sam_notice_id") != hist[-2].get("sam_notice_id"):
        row.description_status = "pending"   # new notice version: fetch the new description
    if stage_key(old_type) != stage_key(new.get("sam_type")): changes["stage"] = [old_type, new.get("sam_type")]
    if old_due != (new.get("due_date") or old_due): changes["deadline"] = [old_due, new.get("due_date")]
    if re.search(r"amend|modif", (new.get("title") or "") + " " + (new.get("sam_type") or ""), re.I) or not changes:
        changes.setdefault("updated", True)
    return changes

def content_hash(*parts):
    h = hashlib.sha256()
    for p in parts: h.update(str(p or "").encode("utf-8", "ignore")); h.update(b"\x00")
    return h.hexdigest()[:24]
