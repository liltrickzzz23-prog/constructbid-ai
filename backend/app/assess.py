"""Second-stage assessment, applied after the frozen recommendation (app/recommend.py, frozen for the Dec 22 to Jan 11
benchmark). Deterministic: it reads only the notice text, the SAM.gov fields and the company profile, and costs nothing
to run. It never edits the frozen engine; it adjusts the final category only where the notice text gives evidence.

What it adds:
- Scope: what the job actually is (construction, repair or alteration, equipment rental, supply purchase, design,
  maintenance service...) from the product service code (PSC), the NAICS sector and the title.
- Requirements found in the notice text, each with the sentence it came from: bonding minimums by track, distance
  limits, site visits and question deadlines (and whether they have passed), security clearances, licensing,
  sole-source intent, NAICS conflicts, attachments not reviewed.
- A check of each AI reading against the notice text: a quote that appears in the text is "verified", one that
  doesn't is "AI reading, not found in the text".
- Seven separate dimensions (trade, location, eligibility, size and bonding, scope, readiness, information) so a trade
  match is never presented as a chance of winning.
- A short, plain decision line instead of the mechanical "Main work (from the title)..." sentence.
"""
import re
from datetime import date, datetime
from app import zipdist as ZD

VERSION = "assess-2"

# ---------------------------------------------------------------- scope
SCOPE_LABEL = {
    "construction": "Construction project", "repair_alteration": "Repair or renovation work", "installation": "Equipment installation",
    "equipment_service": "Equipment repair or service", "maintenance_service": "Recurring maintenance or service contract",
    "rental": "Equipment rental", "supply": "Purchase of equipment or materials", "design": "Design or engineering services",
    "facility_service": "Facility services", "other_service": "Professional or other services", "unknown": "Type of work not clear",
}
# Work types a construction contractor is assumed to want unless the profile says otherwise.
DEFAULT_WORK = {"construction", "repair_alteration", "installation", "equipment_service", "maintenance_service", "unknown"}
NOT_CONSTRUCTION = {"rental", "supply", "design", "facility_service", "other_service"}

RENTAL_W = re.compile(r"\b(rental|rent|lease|leasing|hire)\b", re.I)
SUPPLY_W = re.compile(r"\b(purchase|procure(ment)? of|supply|supplies|furnish(?!\s+(and|&)\s+install)|delivery of|brand name|equal to)\b", re.I)
INSTALL_W = re.compile(r"\b(install|installation|replace|replacement|repair|renovat|construct|construction|build|retrofit|upgrade|demolition|abatement|alteration|design[- ]build)\w*", re.I)
DESIGN_W = re.compile(r"\b(a-?e services|architect\w*|engineering services|design services|design only|feasibility study|survey(ing)? services|inspection services|commissioning services)\b", re.I)
MAINT_W = re.compile(r"\b(maintenance services?|preventive maintenance|pm services|service contract|operations and maintenance|o&m|janitorial|custodial|recurring|annual service)\b", re.I)

def scope_of(o):
    psc = (o.get("psc_code") or "").strip().upper()
    naics = str(o.get("naics") or "")
    t = o.get("title") or ""
    ev = []
    k = "unknown"
    if psc:
        c = psc[0]
        if c == "W": k = "rental"; ev.append(f"Product service code {psc} is a lease or rental of equipment")
        elif c.isdigit(): k = "supply"; ev.append(f"Product service code {psc} is a purchase of products, not services")
        elif c == "Y": k = "construction"; ev.append(f"Product service code {psc} is construction of structures or facilities")
        elif c == "Z": k = "repair_alteration" if psc[:2] == "Z2" else "maintenance_service"; ev.append(f"Product service code {psc} is {'repair or alteration' if psc[:2] == 'Z2' else 'maintenance'} of real property")
        elif c == "N": k = "installation"; ev.append(f"Product service code {psc} is installation of equipment")
        elif c == "J": k = "equipment_service"; ev.append(f"Product service code {psc} is maintenance or repair of equipment")
        elif c == "C": k = "design"; ev.append(f"Product service code {psc} is architect and engineering services")
        elif c == "S": k = "facility_service"; ev.append(f"Product service code {psc} is utilities or housekeeping services")
        else: k = "other_service"; ev.append(f"Product service code {psc} is a service, not construction")
    if naics.startswith("5324"): k = "rental"; ev.append(f"NAICS {naics} is equipment rental and leasing")
    elif naics.startswith(("42", "31", "32", "33")) and k in ("unknown", "other_service"): k = "supply"; ev.append(f"NAICS {naics} is manufacturing or wholesale")
    elif naics.startswith("5413") and k == "unknown": k = "design"; ev.append(f"NAICS {naics} is architectural or engineering services")
    # The title can make it clearer, never less clear.
    if RENTAL_W.search(t) and not INSTALL_W.search(t): k = "rental"; ev.append("The title describes a rental")
    elif DESIGN_W.search(t) and not re.search(r"design[- ]build", t, re.I) and k in ("unknown", "other_service", "construction"): k = "design"; ev.append("The title describes design or engineering services")
    elif k in ("unknown", "other_service") and SUPPLY_W.search(t) and not INSTALL_W.search(t): k = "supply"; ev.append("The title describes a purchase")
    elif k in ("maintenance_service", "equipment_service", "unknown") and MAINT_W.search(t): k = "maintenance_service"; ev.append("The title describes a recurring maintenance or service contract")
    elif k == "unknown" and INSTALL_W.search(t): k = "construction"; ev.append("The title describes construction, repair or installation work")
    return {"kind": k, "label": SCOPE_LABEL[k], "evidence": ev[:3]}

# ---------------------------------------------------------------- text helpers
def _clean(t): return re.sub(r"\s+", " ", t or "").strip()
def _sentence(text, i, j, w=260):
    a = max(0, text.rfind(".", 0, max(0, i - 20)) + 1); a = max(a, i - w)
    b = text.find(".", j); b = len(text) if b < 0 else min(b + 1, j + w)
    return _clean(text[a:b])
def _money(num, unit):
    try: v = float(num.replace(",", ""))
    except Exception: return None
    u = (unit or "").lower()
    if u.startswith("b"): v *= 1e9
    elif u.startswith("m"): v *= 1e6
    elif u.startswith(("k", "t")): v *= 1e3
    return v
def _fm(v):
    if v is None: return ""
    if v >= 1e6: s = f"${v / 1e6:,.1f}M".replace(".0M", "M")
    elif v >= 1e3: s = f"${v / 1e3:,.0f}K"
    else: s = f"${v:,.0f}"
    return s
DATE_PAT = r"(\d{1,2}/\d{1,2}/\d{2,4}|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4})"
def _date(s):
    s = (s or "").strip().replace(".", "")
    s = re.sub(r"(\d)(st|nd|rd|th)", r"\1", s)
    for f in ("%m/%d/%Y", "%m/%d/%y", "%B %d, %Y", "%B %d %Y", "%b %d, %Y", "%b %d %Y"):
        try: return datetime.strptime(s, f).date()
        except Exception: pass
    if s.lower().startswith("sept"):
        return _date("Sep" + s[4:])
    return None

MONEY = r"\$\s?([\d,]+(?:\.\d+)?)\s*(billion|million|thousand|[bmk])?\b"
TRACK_W = re.compile(r"(unrestricted|full[- ]and[- ]open|small business(?: reserve| set[- ]aside)?|8\(a\)|hubzone|sdvosb|service[- ]disabled|wosb|edwosb|women[- ]owned)", re.I)

def bonding_requirements(text):
    """Minimum bonding the notice asks for, per track (unrestricted, small business...). Each with its sentence."""
    out = []
    for m in re.finditer(r"bond(ing)?\s+capacity", text, re.I):
        seg = text[m.start(): m.start() + 420]
        stop = re.search(r"(?<=[a-z0-9)])\.\s+(?=[A-Z])", seg[30:])
        seg = seg[: 30 + stop.start() + 1] if stop else seg
        single = re.search(MONEY + r"[^$;]{0,40}?(single|per[- ](?:project|contract)|any one project|individual project)", seg, re.I)
        agg = re.search(MONEY + r"[^$;]{0,25}?aggregate", seg, re.I)
        plain = None if (single or agg) else re.search(MONEY, seg, re.I)
        before = text[max(0, m.start() - 220): m.start()]
        # "a single project bonding capacity of $30,000,000" and "bonding capacity for a single project of $5 million": the words come before the
        # amount (demonstration, Jan 1: this read as "the notice doesn't say whether single project or aggregate")
        if plain and (re.search(r"\b(single|per|any one|individual)[- ](project|contract|job)\s*$", before, re.I) or re.search(r"\b(single|per|any one|individual)[- ](project|contract|job)\b", seg[:plain.start()], re.I)): single, plain = plain, None
        elif plain and re.search(r"\baggregate\s*$", before, re.I): agg, plain = plain, None
        if agg and not single:
            f = re.search(MONEY, seg, re.I)
            if f and f.start() < agg.start() and re.search(r"\b(single|per|any one|individual)[- ](project|contract|job)\b", before[-40:] + seg[:f.start()], re.I): single = f
        if not single and not agg and not plain: continue
        first_money = (single or agg or plain).start()
        tr = TRACK_W.findall(before + " " + seg[:first_money])
        track = tr[-1] if tr else ""
        tk = "small" if re.search(r"small|8\(a\)|hubzone|sdvosb|service|wosb|women", track, re.I) else "unrestricted" if track else ""
        out.append({"track": tk, "track_text": track, "single": _money(single.group(1), single.group(2)) if single else None,
                    "aggregate": _money(agg.group(1), agg.group(2)) if agg else None,
                    # an amount with no "single project" or "aggregate" wording (staging walk, Dec 25: it used to be dropped
                    # and the panel then said the notice states no bonding requirement)
                    "unspecified": _money(plain.group(1), plain.group(2)) if plain else None,
                    "quote": _clean(before[-120:].split(".")[-1] + seg)[:420]})
    seen, uniq = set(), []
    for r in out:
        key = (r["track"], r["single"], r["aggregate"], r.get("unspecified"))
        if key in seen: continue
        seen.add(key); uniq.append(r)
    return uniq

def distance_limits(text):
    out = []
    for m in re.finditer(r"within\s+(?:a\s+)?(\d{1,4})[- ]?(?:road |driving |radius |commuting )?(miles?|mi\.?)\b(?:\s+radius)?\s+(?:of|from)\s+([^.;,()]{3,70})", text, re.I):
        sent = _sentence(text, m.start(), m.end())
        # Only a rule about where the contractor is: a question ("projects within 50 miles of ...?") or a description of
        # the area is not an eligibility requirement (found on staging Dec 24: a labor-agreement questionnaire).
        if "?" in sent or not re.search(r"place of business|office|located|location|facility|respond|servicing|mobiliz|headquarter|contractor|offeror|vendor|firm", sent, re.I):
            continue
        mand = bool(re.search(r"\b(must|shall|required|requirement|to be considered|in order to|eligible|will not be considered)\b", sent, re.I))
        out.append({"miles": int(m.group(1)), "of": re.sub(r"\s+(?:to be (?:eligible|considered)|in order to|at the time|prior to|for award|and (?:must|shall|be)|will not)\b.*$", "", _clean(m.group(3)), flags=re.I)[:60], "mandatory": mand, "quote": sent[:420]})
    return out[:3]

def site_visits(text, today):
    out = []
    for m in re.finditer(r"(site visit|pre-?bid (conference|meeting|walk)|pre-?proposal conference|site walk)", text, re.I):
        win = text[m.start(): m.start() + 200]
        d = re.search(DATE_PAT, win, re.I)
        if not d: continue
        dd = _date(d.group(1))
        if not dd: continue
        sent = _sentence(text, m.start(), m.start() + d.end())
        ctx = text[max(0, m.start() - 160): m.start() + 260]
        mand = bool(re.search(r"\bmandatory\b|attendance (is )?(required|mandatory)|must attend|required to attend", re.sub(r"\b(?:not|isn't|is not|non-?)\s*(?:a\s+|be\s+)?(?:mandatory|required)\b", " ", ctx, flags=re.I), re.I))      # "encouraged but not mandatory" is optional
        out.append({"date": dd.isoformat(), "passed": dd < today, "mandatory": mand, "quote": sent[:360]})
    seen, uniq = set(), []
    for r in out:
        if r["date"] in seen: continue
        seen.add(r["date"]); uniq.append(r)
    return uniq[:3]

def question_deadlines(text, today):
    out = []
    for m in re.finditer(r"questions?\b[^.]{0,60}?\b(due|submitted|no later than|deadline|by)\b[^.]{0,40}?" + DATE_PAT, text, re.I):
        dd = _date(m.group(2))
        if dd: out.append({"date": dd.isoformat(), "passed": dd < today, "quote": _sentence(text, m.start(), m.end())[:300]})
    return out[:2]

def notice_events(o, text, today):
    """Dated events in the notice text (app/events.py), plus any date the older patterns read that the event reader didn't."""
    from app import events as E
    ev = E.from_text(text, (o or {}).get("pop_state") or (o or {}).get("location") or "")
    have = {(e["kind"] if e["kind"] != "pre_bid" else "site_visit", e["date"]) for e in ev} | {("site_visit" if e["kind"] == "pre_bid" else e["kind"], x["date"]) for e in ev for x in e["superseded"]}
    kinds = {k for k, _ in have}
    for k, xs in (("site_visit", site_visits(text, today)), ("questions", question_deadlines(text, today))):
        if k not in kinds: ev += [E.make(k, date.fromisoformat(x["date"]), mandatory=x.get("mandatory"), quote=x["quote"], key=str(n)) for n, x in enumerate(xs, 1)]
    for e in ev: e["passed"] = date.fromisoformat(e["date"]) < today
    return ev

NAICS_NAMES = {"236210": "Industrial Building Construction", "236220": "Commercial and Institutional Building Construction",
    "237110": "Water and Sewer Line Construction", "237310": "Highway, Street, and Bridge Construction", "237990": "Other Heavy and Civil Engineering Construction",
    "238110": "Poured Concrete Foundation and Structure Contractors", "238120": "Structural Steel and Precast Concrete Contractors",
    "238130": "Framing Contractors", "238140": "Masonry Contractors", "238150": "Glass and Glazing Contractors", "238160": "Roofing Contractors",
    "238170": "Siding Contractors", "238190": "Other Foundation, Structure, and Building Exterior Contractors", "238210": "Electrical Contractors",
    "238220": "Plumbing, Heating, and Air-Conditioning Contractors", "238290": "Other Building Equipment Contractors",
    "238310": "Drywall and Insulation Contractors", "238320": "Painting and Wall Covering Contractors", "238330": "Flooring Contractors",
    "238340": "Tile and Terrazzo Contractors", "238350": "Finish Carpentry Contractors", "238390": "Other Building Finishing Contractors",
    "238910": "Site Preparation Contractors", "238990": "All Other Specialty Trade Contractors", "561730": "Landscaping Services",
    "561210": "Facilities Support Services", "532490": "Other Commercial and Industrial Machinery and Equipment Rental and Leasing",
    "541330": "Engineering Services", "541310": "Architectural Services"}

def naics_conflicts(text, naics):
    naics = str(naics or "")
    out = []
    for m in re.finditer(r"NAICS\)?\s*(?:code)?\s*(?:is|of|:)?\s*(\d{6})(?:\s*\(([^)]{3,60})\))?", text, re.I):
        code, name = m.group(1), (m.group(2) or "").strip()
        if not naics or code == naics: continue
        sent = _sentence(text, m.start(), m.end())
        likely = ""
        if name and NAICS_NAMES.get(naics, "").lower().startswith(name.lower()[:12]) and not NAICS_NAMES.get(code, "").lower().startswith(name.lower()[:12]):
            likely = (f"The text says {code} but names \"{name}\", which is {naics}. It is probably a typo; ask the contracting officer which code applies.")
        out.append({"text_code": code, "text_name": name, "notice_code": naics, "likely": likely, "quote": sent[:300]})
        break
    return out

BOILERPLATE = re.compile(r"\bsubparts?\b|\(end of (clause|provision)\)|\bclause\b|\bprovision\b|\btask orders?\b|\borders?, regardless\b", re.I)

def flags(text):
    """Requirement flags found in the notice's own sentences. Sentences that are standard clause text (FAR section
    numbers, "subpart", "(End of clause)") or describe how task orders are competed after award are skipped, because
    they don't describe who can bid on this notice."""
    f = []
    def find(kind, pat, label, skip_boilerplate=False):
        for m in re.finditer(pat, text, re.I):
            sent = _sentence(text, m.start(), m.end())
            if skip_boilerplate and BOILERPLATE.search(sent): continue
            f.append({"kind": kind, "text": label, "quote": sent[:320]}); return
    find("clearance", r"\b(top secret|secret|ts/sci)\s+(facility\s+)?(security\s+)?clearance|facility (security )?clearance|\bFCL\b", "A security clearance is mentioned")
    find("license", r"\b(licen[cs]ed|licen[cs]e)\b[^.]{0,40}\b(state|commonwealth|county|city|district) of\b|\bcontractor'?s licen[cs]e\b", "A contractor license is mentioned")
    # Sole source needs sole-source wording. "Intends to award to one responsive, responsible offeror" is a competitive
    # single award, so competitive wording in the same sentence rules it out.
    for m in re.finditer(r"\b(sole[- ]source|only one responsible source|notice of intent to (award|sole source))\b", text, re.I):
        sent = _sentence(text, m.start(), m.end())
        if BOILERPLATE.search(sent) or re.search(r"\b(competitive|full and open|offerors?\b|responsive|lowest price|best value)", sent, re.I) and not re.search(r"notice of intent|intends? to (negotiate|award)[^.]{0,80}sole", sent, re.I):
            continue
        f.append({"kind": "sole_source", "text": "Notice of intent to award to one company (sole source)", "quote": sent[:320]}); break
    find("holders", r"\b(this (solicitation|requirement|rfq|rfp|request|acquisition|opportunity)|competition|offers?|quotes?|proposals?)\b[^.]{0,40}\b(restricted to|open only to|limited to|only from)\b[^.]{0,60}\b(existing|current|incumbent|contract|idiq|matoc|satoc|macc|schedule|gsa|bpa)\b[^.]{0,30}\b(holders|awardees)\b",
         "Only existing contract holders can bid", skip_boilerplate=True)
    find("past_performance", r"\bpast performance\b[^.]{0,80}\b(required|evaluated|considered|must)\b", "Past performance is evaluated")
    find("attachments", r"\b(see attach\w*|attached (sow|statement|drawings|specifications)|statement of work|\bSOW\b|drawings and specifications)\b", "The notice points to attachments (statement of work, drawings or specifications)")
    return f

def _norm(s): return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()
def verify_ai(pub, text):
    """Each AI requirement: verified if its quote is found in the notice text, otherwise unverified."""
    t = _norm(text); out = []
    for r in ((pub or {}).get("requirements") or []):
        q = _norm(r.get("quote") or r.get("evidence") or "")
        ok = bool(q) and (q[:80] in t if len(q) >= 20 else q in t)
        out.append({"category": r.get("category"), "text": r.get("text"), "quote": r.get("quote") or "", "verified": ok})
    return out

# ---------------------------------------------------------------- the assessment
def _dt(e):
    return date.fromisoformat(e["date"]).strftime("%b %-d") + (f" at {e['when']}" if e["when"] else "")

def assess(o, cd, rec, pub=None, company_ai=None, text="", today=None):
    today = today or date.today()
    text = text or ""
    ft = (pub.get("summary", {}).get("what", "") + " " if pub and isinstance(pub.get("summary"), dict) else "") + text
    sc = scope_of(o)
    prefs = set((cd.get("work_types") or [])) or DEFAULT_WORK
    cnaics = {str(x) for x in (cd.get("naics") or [])}
    # A company whose own listed code is a service trade (remediation, landscaping, security systems) does that service.
    own_service = str(o.get("naics") or "") in cnaics and not str(o.get("naics")).startswith("23") and sc["kind"] in ("other_service", "facility_service", "maintenance_service", "equipment_service") and ((rec.get("trade") or {}).get("score") or 0) >= 75
    want_scope = sc["kind"] in prefs or sc["kind"] == "unknown" or own_service
    bonds = bonding_requirements(ft)
    dist = distance_limits(ft)
    evs = notice_events(o, ft, today)
    visits = [e for e in evs if e["kind"] in ("site_visit", "pre_bid") and not e["cancelled"]]
    qs = [e for e in evs if e["kind"] == "questions" and not e["cancelled"]]
    nconf = naics_conflicts(ft, o.get("naics"))
    fl = flags(ft)
    ai = verify_ai(pub, text)
    bonding = cd.get("bonding_capacity") or 0
    certs = cd.get("certifications") or []
    certs_confirmed = bool(cd.get("certs_confirmed"))
    docs_reviewed = len(((pub or {}).get("documents") or []))
    n_attach = len(o.get("resource_links") or [])

    checks = []   # {dim, status: ok|check|blocker|unknown, text, source, quote}
    def add(dim, status, text_, source, quote=""):
        checks.append({"dim": dim, "status": status, "text": text_, "source": source, **({"quote": quote} if quote else {})})

    # trade
    tm = rec.get("trade") or {}
    ts = tm.get("score") or 0
    trade_label = "Direct match" if ts >= 90 else "Close match" if ts >= 75 else "Partial match" if ts >= 45 else "Weak match"
    add("trade", "ok" if ts >= 75 else "check" if ts >= 45 else "blocker", f"{trade_label} with the work you list", "calculated")
    if o.get("naics") and str(o.get("naics")) not in cnaics:
        add("trade", "check", f"The notice's NAICS {o.get('naics')} ({NAICS_NAMES.get(str(o.get('naics')), 'another code')}) is not one of your codes", "verified")
    # scope
    if not want_scope:
        add("scope", "blocker" if sc["kind"] in NOT_CONSTRUCTION else "check", f"{sc['label']}, not construction or installation work" if sc["kind"] in NOT_CONSTRUCTION else sc["label"], "verified" if o.get("psc_code") else "calculated")
    else:
        add("scope", "ok", sc["label"], "verified" if o.get("psc_code") else "calculated")
    # location
    g = rec.get("geo") or {}
    gc = g.get("class")
    add("location", {"in_area": "ok", "adjacent": "check", "unknown": "unknown"}.get(gc, "blocker"),
        {"in_area": "In your service area", "adjacent": "Next to your service area, not in it", "unknown": "Place of performance not stated"}.get(gc, "Outside your service area"), "verified" if g.get("source") in ("sam", "verified") else "calculated")
    bzip = (cd.get("business_zip") or "").strip()
    pzip = ZD.norm(o.get("pop_zip"))
    approx = ZD.miles(bzip, pzip) if bzip and pzip else None
    for d in dist:
        if not d["mandatory"]:
            add("location", "unknown", f"Mentioned: a place of business within {d['miles']} miles of {d['of']}. Check whether it is a requirement.", "notice_text", d["quote"])
        elif bzip and approx is not None:
            lean = ("which is likely farther than the limit" if approx > d["miles"] + 25 else
                    "which looks within the limit" if approx < d["miles"] - 15 else "which is close to the limit")
            add("location", "check", f"Eligibility unconfirmed: the notice requires a place of business within {d['miles']} miles of {d['of']}. "
                f"From your business ZIP {bzip} to the place of performance ZIP {pzip} is {ZD.phrase(approx)}, {lean}. "
                "The notice decides how distance is measured; confirm it yourself.", "notice_text", d["quote"])
        elif bzip:
            add("location", "check", f"Eligibility unconfirmed: the notice requires a place of business within {d['miles']} miles of {d['of']}. "
                f"Your profile's business ZIP is {bzip}, but the notice gives no place of performance ZIP to estimate from, so confirm the distance yourself.", "notice_text", d["quote"])
        else:
            add("location", "check", f"Eligibility unconfirmed: the notice requires a place of business within {d['miles']} miles of {d['of']}, "
                "and your business location isn't in your profile.", "notice_text", d["quote"])
    radius = int(cd.get("max_travel_miles") or 0)
    if radius and approx is not None:
        add("travel", "ok" if approx <= radius else "check",
            f"{ZD.phrase(approx).capitalize()} from your business ZIP; your travel radius is {radius} miles." + ("" if approx <= radius else " Beyond your radius."), "calculated")
    elif radius and bzip and not pzip:
        add("travel", "unknown", "No place of performance ZIP is published, so the distance from your business can't be estimated.", "missing")
    # eligibility
    sa = (o.get("set_aside") or "").strip()
    el = rec.get("eligibility") or {}
    if rec.get("key") == "ineligible": add("eligibility", "blocker", rec.get("headline") or "Set-aside you don't hold", "verified")
    elif sa and sa not in ("Full & Open", "None", "Open to all"):
        if re.search(r"small business", sa, re.I) and not re.search(r"8\(a\)|hubzone|service|women|wosb|sdvosb|veteran", sa, re.I):
            sb = cd.get("small_business")
            if sb is True: add("eligibility", "ok", "Small business set-aside. You told us you are small under the size standards for your NAICS codes; confirm it for this notice's code.", "calculated")
            elif sb is False: add("eligibility", "blocker", "Small business set-aside, and your profile says you are not a small business.", "calculated")
            else: add("eligibility", "check", "Small business set-aside. Small business status depends on your average annual receipts or employees against the size standard for this NAICS, not on a certification. Confirm you are under it.", "verified")
        else:
            add("eligibility", "ok" if el.get("state") == "confirmed" else "check",
                f"{sa}: {'you list this certification' if el.get('state') == 'confirmed' else 'confirm you hold this certification (your profile does not confirm it)'}", "verified")
    else:
        add("eligibility", "ok", "Open to all businesses (no set-aside)", "verified")
    for f in fl:
        if f["kind"] == "sole_source": add("eligibility", "blocker", f["text"] + ". It is not open for bids.", "notice_text", f["quote"])
        elif f["kind"] == "holders": add("eligibility", "blocker", f["text"] + ".", "notice_text", f["quote"])
        elif f["kind"] in ("clearance", "license"): add("eligibility", "check", f["text"] + ". Confirm you meet it.", "notice_text", f["quote"])
    for n in nconf:
        add("info", "check", n["likely"] or f"The notice text lists NAICS {n['text_code']} but SAM.gov lists {n['notice_code']}. Ask the contracting officer which applies; it changes the size standard.", "notice_text", n["quote"])
    # size and bonding
    if bonds:
        tracks = [b for b in bonds if b.get("single")]
        if tracks:
            small = [b for b in tracks if b["track"] == "small"]
            relevant = small or tracks
            need = min(b["single"] for b in relevant)
            desc = "; ".join(f"{_fm(b['single'])} single project{(' / ' + _fm(b['aggregate']) + ' aggregate') if b.get('aggregate') else ''} ({b['track_text'] or 'all offerors'})" for b in tracks)
            q = relevant[0]["quote"]
            if bonding and need > bonding:
                add("size", "blocker", f"Bonding required: {desc}. Your profile lists {_fm(bonding)} single project.", "notice_text", q)
            elif bonding:
                add("size", "ok", f"Bonding required: {desc}. Within your {_fm(bonding)} single project capacity.", "notice_text", q)
            else:
                add("size", "check", f"Bonding required: {desc}. Add your bonding capacity to compare.", "notice_text", q)
        loose = [b for b in bonds if not b.get("single") and not b.get("aggregate") and b.get("unspecified")]
        if not tracks and loose:
            need = min(b["unspecified"] for b in loose); q = loose[0]["quote"]
            base = f"Bonding required: {_fm(need)} bonding capacity (the notice doesn't say whether single project or aggregate)."
            if bonding and need > bonding:
                add("size", "check", base + f" Your profile lists {_fm(bonding)} single project; confirm with your surety which limit applies.", "notice_text", q)
            elif bonding:
                add("size", "ok", base + f" Within your {_fm(bonding)} single project capacity.", "notice_text", q)
            else:
                add("size", "check", base + " Add your bonding capacity to compare.", "notice_text", q)
        elif not tracks and [b for b in bonds if b.get("aggregate")]:
            b0 = [b for b in bonds if b.get("aggregate")][0]
            add("size", "check", f"Bonding required: {_fm(b0['aggregate'])} aggregate (no single project amount stated). Confirm with your surety.", "notice_text", b0["quote"])
    elif re.search(r"\b(bid|performance|payment)\s+(bond|guarantee)", ft, re.I):
        m_ = re.search(r"\b(bid|performance|payment)\s+(bond|guarantee)", ft, re.I)
        add("size", "check", "Bonding required: the notice asks for bid, performance or payment bonds, but no bonding capacity amount was found in the text. Confirm the amounts with your surety.", "notice_text", _sentence(ft, m_.start(), m_.end())[:300])
    v = rec.get("value") or {}
    if not bonds:
        if v.get("kind") == "vehicle_ceiling": add("size", "unknown", "Only the total ceiling for the whole contract vehicle is published, not the size of each job.", "verified")
        elif v.get("kind") == "unknown": add("size", "unknown", "No contract value is published, so job size can't be compared with your capacity. This is missing information, not a reason you can't bid.", "missing")
    # readiness
    days = o.get("days")
    for s in visits:
        if s["passed"]:
            add("readiness", "blocker" if s["mandatory"] else "check",
                f"The {'mandatory ' if s['mandatory'] else ''}{'site visit' if s['kind'] == 'site_visit' else 'pre-bid conference'} was {date.fromisoformat(s['date']).strftime('%b %-d')}." + (" If you didn't attend, you may not be able to bid." if s["mandatory"] else " The notice doesn't say attendance was required."), "notice_text", s["quote"])
        else:
            add("readiness", "check", f"{('Mandatory ' if s['mandatory'] else '') + (s['label'].lower() if s['mandatory'] else s['label'])} on {_dt(s)}." + (f" {s['confirm']}" if s["confirm"] else ""), "notice_text", s["quote"])
    for qd in qs:
        if qd["passed"]: add("readiness", "unknown", f"The questions deadline ({date.fromisoformat(qd['date']).strftime('%b %-d')}) has passed.", "notice_text", qd["quote"])
        else: add("readiness", "check", f"Questions are due {_dt(qd)}." + (f" {qd['confirm']}" if qd["confirm"] else ""), "notice_text", qd["quote"])
    if isinstance(days, int) and 0 <= days <= 3: add("readiness", "check", "Due today." if days == 0 else f"Due in {days} day{'s' if days != 1 else ''}. Check you can prepare a complete bid in time.", "verified")
    # information
    if pub is None: add("info", "unknown", "The notice hasn't been read in depth yet. Treat this as preliminary.", "calculated")
    if n_attach and not docs_reviewed: add("info", "check", f"{n_attach} attachment{'s' if n_attach != 1 else ''} not reviewed. Read {'them' if n_attach != 1 else 'it'} on SAM.gov before deciding.", "verified")
    elif not n_attach and any(f["kind"] == "attachments" for f in fl): add("info", "check", "The notice refers to a statement of work or drawings that aren't available here. Open the notice on SAM.gov to read them.", "notice_text", next(f["quote"] for f in fl if f["kind"] == "attachments"))
    if o.get("due_date"):
        from app import events as EV
        td = [e for e in EV.from_text(text, o.get("pop_state") or "", offers=True) if e["kind"] == "bid_deadline"]
        if td and all(e["date"] != str(o["due_date"])[:10] for e in td):
            e = td[-1]; add("info", "check", f"The {'notice text' if official(o) else 'description'} gives a different due date, {date.fromisoformat(e['date']).strftime('%b %-d, %Y')}, than the deadline field, {date.fromisoformat(str(o['due_date'])[:10]).strftime('%b %-d, %Y')}. Plan for the earlier one until {'the contracting officer' if official(o) else 'the buyer'} confirms.", "notice_text", e["quote"])
    unver = [a for a in ai if not a["verified"] and a.get("text")]
    if unver: add("info", "unknown", f"{len(unver)} AI note{'s' if len(unver) != 1 else ''} could not be matched to the notice text. Treat {'them' if len(unver) != 1 else 'it'} as unconfirmed.", "ai")

    blockers = [c for c in checks if c["status"] == "blocker"]
    must = [c for c in checks if c["status"] == "check" and c["dim"] in ("location", "eligibility", "size", "readiness") and c["source"] == "notice_text"]
    key = rec.get("key")
    new_key = key
    reason = ""
    if key in ("strong", "review", "watch", "noloc"):
        if any(c["dim"] == "scope" and c["status"] == "blocker" for c in checks):
            new_key = "weak" if (o.get("naics") and str(o.get("naics")) not in cnaics) else "review"
            reason = "scope"
        elif any(c["dim"] == "eligibility" and c["status"] == "blocker" and "sole source" in c["text"] for c in checks):
            new_key = "weak"; reason = "sole_source"
        elif blockers and key in ("strong", "review"):
            new_key = "blocker" if gc == "in_area" else "weak"; reason = "blocker"
    out = dict(rec)
    if new_key != key:
        from app import recommend as REC
        out.update(key=new_key, label=REC.LABELS[new_key], tone=REC.TONE[new_key], rank=REC.ORDER.index(new_key))
        top = (blockers or [c for c in checks if c["dim"] == "scope"])[0]
        out["blocker"] = {"kind": "blocker", "text": top["text"], "source": "verified" if top["source"] == "verified" else "ai" if top["source"] == "ai" else "notice_text", **({"quote": top["quote"]} if top.get("quote") else {})}
        out["next"] = {"scope": "Pass unless you also take on this kind of work.", "sole_source": "Pass. This is a notice that one company will get the award.",
                       "blocker": "Resolve the blocker before spending time on this."}.get(reason, out.get("next"))
    elif blockers:
        top = blockers[0]
        out["blocker"] = {"kind": "blocker", "text": top["text"], "source": "notice_text" if top["source"] == "notice_text" else top["source"], **({"quote": top["quote"]} if top.get("quote") else {})}
    elif must and not (rec.get("blocker") and rec["blocker"].get("kind") in ("blocker", "concern")):
        top = must[0]
        out["blocker"] = {"kind": "concern", "text": top["text"], "source": "notice_text", **({"quote": top["quote"]} if top.get("quote") else {})}
    # Eligibility is only "met" when nothing that decides who can bid is left to confirm.
    # "Unconfirmed" means a specific requirement that decides who may bid, which your profile can't settle: a distance
    # rule, a license or clearance, a set-aside or size status you haven't confirmed, or a bonding minimum with no
    # bonding on file. Missing information (no value published) is not an eligibility question; it shows as "Information".
    def _elig_q(c):
        if c["status"] not in ("check", "unknown"): return False
        if c["dim"] == "eligibility": return True
        if c["dim"] == "location": return c["source"] == "notice_text" and c["text"].startswith("Eligibility unconfirmed")
        if c["dim"] == "size": return c["source"] == "notice_text"
        return False
    if any(c["status"] == "blocker" for c in checks if c["dim"] in ("eligibility", "location", "size", "scope")): elig = "blocked"
    elif any(_elig_q(c) for c in checks): elig = "unconfirmed"
    else: elig = "no_known_barrier"
    out["assess"] = {"version": VERSION, "eligibility": elig, "scope": sc, "checks": checks, "trade_label": trade_label, "must_confirm": [c["text"] for c in must],
                     "preliminary": pub is None, "attachments": {"listed": n_attach, "reviewed": docs_reviewed},
                     "ai_claims": ai, "bonding": bonds, "frozen_key": key,
                     "dates": evs,
                     "distance": {"miles": round(approx), "text": ZD.phrase(approx), "from": bzip} if approx is not None else None}
    if not official(o) and "SAM.gov" in (out.get("next") or ""): out["next"] = "Get the full bid package from the buyer, then decide whether to pursue."
    out["assess"]["next_step"] = next_step(checks, o, cd)
    out["assess"]["dimensions"] = dimensions(checks, rec, cd)
    out["assess"]["brief"] = brief(o, cd, out, out["assess"])
    out["headline"] = _dot(decision_line(o, cd, out, sc))
    return out

def official(o): return bool(o.get("sam_notice_id")) or o.get("source") == "sam.gov"

def next_step(checks, o, cd):
    """One complete instruction for the most important open question. Written per kind of check, never cut from its text."""
    o = o or {}; asker = "the contracting officer" if official(o) else "the buyer"
    order = {"eligibility": 0, "location": 1, "size": 2, "readiness": 3}
    open_ = sorted((c for c in checks if c["dim"] in order and c["status"] in ("check", "blocker") and (c["source"] == "notice_text" or c["dim"] == "eligibility")), key=lambda c: (c["status"] != "blocker", order[c["dim"]]))
    for c in open_:
        t = c["text"]
        if c["dim"] == "location":
            m = re.search(r"within (\d+) miles of (.+?)(?:\.|,|$)", t)
            if m: return f"Check that your place of business is within {m.group(1)} miles of {m.group(2)}, measured the way the notice says."
            continue
        if c["dim"] == "size":
            m = re.search(r"\$[\d.,]+\s?(?:[KMB]\b|billion|million)?", t); amt = m.group(0).strip() if m else ""
            if "no bonding capacity amount" in t:
                kind = "bid" if re.search(r"\bbid (?:bond|guarantee)", c.get("quote") or "", re.I) else "performance and payment" if re.search(r"performance", c.get("quote") or "", re.I) else "required"
                pct = bid_percent(c.get("quote"))
                return (f"Tell your surety the bid guarantee is {pct} percent of your price and ask for it early." if pct and kind == "bid" else f"Ask {asker} for the required {kind} bond amount, then confirm it with your surety.")
            if c["status"] == "blocker": return f"Ask your surety whether they would raise your limit to {amt} before you spend time on this." if amt else "Talk to your surety before you spend time on this."
            if "aggregate" in t: return f"Ask your surety whether you can carry {amt} in total bonded work."
            if "Add your bonding capacity" in t: return "Add your bonding capacity on the Company page so it can be compared with this job."
            return "Confirm the bonding amount with your surety."
        if c["dim"] == "eligibility":
            if "sole source" in t.lower(): return "Pass. This notice says one company will get the award."
            if "Small business set-aside" in t: return "Confirm you are small for NAICS " + (str(o.get("naics")) if o.get("naics") else "code on this notice") + " under the SBA size standard." if c["status"] == "check" else "Pass, or look for a small business you can work under."
            m = re.match(r"(.+?): confirm you hold this certification", t)
            if m: return f"Confirm you hold the certification this set-aside needs: {set_aside_name(m.group(1)).replace(" set-aside", "")}."
            if "holders" in t.lower(): return "Pass unless you already hold this contract vehicle."
            return f"Ask {asker} to confirm you meet this: {t.rstrip('.')[0].lower() + t.rstrip('.')[1:].replace('. Confirm you meet it', '')}."
        if c["dim"] == "readiness":
            if "site visit" in t.lower() or "conference" in t.lower():
                if c["status"] == "blocker": return f"Confirm you attended the mandatory {'conference' if 'conference' in t.lower() else 'site visit'}. If you didn't, ask {asker} whether you can still bid."
                m = re.search(r" on (.+?)\. ", t + " ")
                return ("Plan to attend the mandatory " if "andatory" in t else "Decide whether to attend the ") + ("pre-bid conference" if "conference" in t.lower() else "site visit") + (f" on {m.group(1)}." if m else ".")
            if t.startswith("Questions are due"): return "Send your questions by " + t[len("Questions are due "):].split(". ")[0].rstrip(".") + "."
    return ""

DIM_ORDER = [("trade", "Trade relevance"), ("formal", "Formal eligibility"), ("geographic", "Geographic eligibility"),
             ("bonding", "Bonding compatibility"), ("financial", "Financial feasibility"), ("info", "Missing information"), ("readiness", "Bid readiness")]
_RANK = {"blocker": 3, "check": 2, "unknown": 1, "ok": 0}

def dimensions(checks, rec, cd):
    """Seven separate answers, each judged only from its own evidence. An unpublished contract value is a gap in
    financial information, never a formal-eligibility problem; a trade match says nothing about eligibility."""
    def part(c):
        d, t = c["dim"], c["text"]
        if d in ("trade", "scope"): return "trade"
        if d == "eligibility": return "formal"
        if d in ("location", "travel"): return "geographic"
        if d == "size": return "bonding" if t.startswith("Bonding required") else "financial"
        if d == "readiness": return "readiness"
        return "info"
    groups = {k: [] for k, _ in DIM_ORDER}
    for c in checks: groups[part(c)].append(c)
    v = rec.get("value") or {}
    amt = (v.get("high") or v.get("low") or 0) if v.get("kind") in ("listed", "range", "estimate") else 0
    bonding = cd.get("bonding_capacity") or 0
    lo, hi = cd.get("pref_min_value") or 0, cd.get("pref_max_value") or 0
    if amt:
        low = v.get("low") or 0
        if bonding and low and low <= bonding < amt: groups["financial"].append({"dim": "size", "status": "check", "text": f"The published range is {_fm(low)} to {_fm(amt)}. Your single project bonding is {_fm(bonding)}, so it depends on where the price lands.", "source": "verified"})
        elif bonding and amt > bonding: groups["financial"].append({"dim": "size", "status": "check", "text": f"Published value {_fm(amt)} is above your {_fm(bonding)} single project bonding.", "source": "verified"})
        elif hi and amt > hi: groups["financial"].append({"dim": "size", "status": "check", "text": f"Published value {_fm(amt)} is above your preferred maximum job size.", "source": "verified"})
        elif lo and amt < lo: groups["financial"].append({"dim": "size", "status": "check", "text": f"Published value {_fm(amt)} is below your preferred minimum job size.", "source": "verified"})
        else: groups["financial"].append({"dim": "size", "status": "ok", "text": f"Published value {_fm(amt)} fits your capacity and preferences.", "source": "verified"})
    if not groups["bonding"]:
        groups["bonding"].append({"dim": "size", "status": "unknown", "text": "The notice doesn't state a bonding requirement.", "source": "missing"})
    if not groups["financial"]:
        groups["financial"].append({"dim": "size", "status": "unknown", "text": "No contract value is published, so job size can't be compared with your capacity. This is missing information, not a reason you can't bid.", "source": "missing"})
    if not groups["readiness"]:
        groups["readiness"].append({"dim": "readiness", "status": "ok", "text": "No site visit or questions deadline found in the notice text.", "source": "calculated"})
    words = {"ok": "No issue found", "check": "Needs confirmation", "unknown": "Not known", "blocker": "Potential blocker"}
    out = []
    for k, label in DIM_ORDER:
        cs = groups[k]
        if k == "geographic" and any(c["dim"] == "location" and c["status"] == "ok" for c in cs): cs = [c for c in cs if not (c["dim"] == "travel" and c["status"] == "unknown")]   # inside the area you chose; only the mileage is missing
        cs = sorted(cs, key=lambda c: -_RANK[c["status"]])
        if not cs: st = "ok" if k != "info" else "ok"
        else: st = max((c["status"] for c in cs), key=lambda x: _RANK[x])
        out.append({"key": k, "label": label, "status": st, "word": words[st], "items": [c["text"] for c in cs]})
    return out

def _place(o, rec):
    city = (o.get("pop_city") or "").strip().title()
    st = (o.get("pop_state") or (rec.get("geo") or {}).get("state") or "").strip()
    return f"{city}, {st}" if city and st else st or ""

def set_aside_name(sa):
    """"Service-Disabled Veteran-Owned Small Business (SDVOSB) Set-Aside (FAR 19.14)" -> "SDVOSB set-aside"."""
    s = re.sub(r"\s*\((?:FAR|DFARS)[^)]*\)", "", sa).strip(); sole = re.search(r"sole source", s, re.I)
    m = re.search(r"\((SDVOSB|VOSB|WOSB|EDWOSB|SDVOSBC|8\(?a\)?)\)", s) or re.search(r"\b(SDVOSB|EDWOSB|WOSB|VOSB|HUBZone|8\(a\))", s)
    if m: n = "SDVOSB" if m.group(1) == "SDVOSBC" else m.group(1)
    elif re.search(r"partial small", s, re.I): n = "Partial small business"
    elif re.search(r"small business", s, re.I): n = "Small business"
    else: return s if re.search(r"set[- ]aside|sole source", s, re.I) else s + " set-aside"
    return n + (" sole source" if sole else " set-aside")

def decision_line(o, cd, rec, sc):
    """One plain sentence: what it is, where, who can bid, and the first thing to check."""
    k = rec.get("key")
    if k in ("closed", "outside", "ineligible"): return rec.get("headline") or ""
    a = rec.get("assess") or {}
    what = sc["label"] if sc["kind"] in NOT_CONSTRUCTION else (_work_phrase(o.get("title") or "") or sc["label"])
    place = _place(o, rec)
    gc = (rec.get("geo") or {}).get("class")
    where = f" in {place}" if place else ""
    if gc == "in_area" and place: where += ", in your service area"
    sa = (o.get("set_aside") or "").strip()
    who = "" if not sa or sa in ("Full & Open", "None") else f" {set_aside_name(sa)}."
    first = ""
    b = rec.get("blocker")
    if b and b.get("kind") == "blocker": first = " " + b["text"].rstrip(".") + "."
    elif b and b.get("kind") == "concern": first = " " + (a.get("next_step") or b["text"].rstrip(".") + ".")
    elif a.get("must_confirm"): first = " " + (a.get("next_step") or a["must_confirm"][0].rstrip(".") + ".")
    s = f"{what}{where}.{who}{first}"
    return re.sub(r"\.\.", ".", s).strip()

WORK_PHRASES = [(r"roof", "Roof work"), (r"hvac|air[- ]condition|chiller|boiler|mechanical|heating|ventilat", "HVAC and mechanical work"),
                (r"plumb", "Plumbing work"), (r"electric", "Electrical work"), (r"paving|asphalt|pave\b", "Paving work"), (r"renovat|alteration|remodel", "Renovation work"),
                (r"fire (alarm|sprinkler|suppression|protection)", "Fire protection work"), (r"demoli", "Demolition"), (r"paint", "Painting"),
                (r"landscap|grounds", "Landscaping"), (r"design[- ]build", "Design-build construction"), (r"macc|matoc|satoc|idiq", "Multiple-award construction contract")]
def _work_phrase(title):
    t = title.lower()
    rep = "replacement" if re.search(r"replac", t) else "repair" if re.search(r"repair", t) else ""
    for pat, lab in WORK_PHRASES:
        if re.search(pat, t):
            if rep and lab.endswith(" work"): return lab[:-5] + " " + rep
            return lab
    return ""

def bid_percent(q):
    """The bid guarantee's own percentage. A sentence often names 100 percent performance bonds too."""
    m = re.search(r"bid (?:bond|guarantee|security)(?:(?!performance|payment)[^.;%]){0,70}?(\d{1,3})\s*(?:%|percent)|(\d{1,3})\s*(?:%|percent)[^.;%]{0,40}?bid (?:bond|guarantee|security)", q or "", re.I)
    return m and (m.group(1) or m.group(2))
def _dot(t): return t if not t or t[-1] in ".?!\u201d" else t + "."
def _lc(t): return t[:1].lower() + t[1:] if t[1:2].islower() else t
def brief(o, cd, rec, a):
    """The short answers a contractor needs first: can we qualify, can we handle it, what could stop us, what isn't
    known, what to ask. Built from the sourced checks only (no AI). Each answer is one of: yes_so_far, unconfirmed, no,
    unknown. A gap in the notice or the profile is always 'unknown' or 'missing', never 'no'."""
    checks = a["checks"]; sam = official(o); asker = "the contracting officer" if sam else "the buyer"
    where = "the notice text" if sam else "the description you provided"
    def strip(t, quote=""):
        if "no bonding capacity amount" in t:
            k = [n for n, p in (("bid", r"\bbid (?:bond|guarantee|security)"), ("performance", r"performance (?:bond|and payment)"), ("payment", r"payment bond")) if re.search(p, quote or "", re.I)]
            pct = bid_percent(quote)
            if pct and k[:1] == ["bid"]: return f"A bid guarantee of {pct} percent is required. No bonding capacity amount is stated."
            return f"{'A ' if len(k) == 1 else ''}{' and '.join(k) or 'bond'} bond{'s' if len(k) != 1 else ''} {'are' if len(k) != 1 else 'is'} required, but the amount isn't stated."
        return _dot(re.sub(r"^(?:Eligibility unconfirmed|Bonding required):\s*", "", t).strip())
    cap = lambda t: t[:1].upper() + t[1:]
    pick = lambda dims, sts: [c for c in checks if c["dim"] in dims and c["status"] in sts]
    # can we qualify: who may bid, where the business must be, a mandatory visit already missed
    qb = pick(("eligibility", "location"), ("blocker",)); qc = pick(("eligibility",), ("check",)) + [c for c in checks if c["dim"] == "location" and c["status"] == "check" and c["source"] == "notice_text"]
    missed = [c for c in checks if c["dim"] == "readiness" and c["status"] == "blocker"]
    ok_line = next((c["text"] for c in checks if c["dim"] == "eligibility" and c["status"] == "ok"), "")
    if missed and not qb: q = {"state": "unconfirmed", "word": "Only if you attended", "text": cap(strip(missed[0]["text"])), "more": len(missed) - 1 + len(qc)}   # we can't know whether they went
    elif qb: q = {"state": "no", "word": "Not as things stand", "text": cap(strip((qb + missed)[0]["text"])), "more": len(qb + missed) - 1 + len(qc)}
    elif qc: q = {"state": "unconfirmed", "word": "Not confirmed yet", "text": cap(strip(qc[0]["text"])), "more": len(qc) - 1}
    else: q = {"state": "yes_so_far", "word": "Nothing rules you out so far", "text": ((ok_line.rstrip(".") + ". ") if ok_line else "") + f"This covers {where} and your profile. The full solicitation decides.", "more": 0}
    # can we handle it: value against bonding, bonding asked for
    bonding = cd.get("bonding_capacity") or 0; v = rec.get("value") or {}
    dims = {d["key"]: d for d in a["dimensions"]}; bd, fd = dims["bonding"], dims["financial"]
    sts = {bd["status"], fd["status"]}; lead = next((d["items"][0] for d in sorted((bd, fd), key=lambda d: -_RANK[d["status"]]) if d["items"]), "")
    lead = cap(strip(lead, next((x.get("quote", "") for x in checks if x["text"] == lead), "")))
    if "blocker" in sts: c = {"state": "no", "word": "Above your bonding", "text": lead}
    elif "check" in sts: c = {"state": "unconfirmed", "word": "Needs checking", "text": lead}
    elif fd["status"] == "ok" or bd["status"] == "ok": c = {"state": "yes_so_far", "word": "Fits what you told us", "text": (fd if fd["status"] == "ok" else bd)["items"][0]}
    else: c = {"state": "unknown", "word": "Can't tell yet", "text": "No contract value or bonding amount is published. That is a gap in the notice, not a reason you can't do the work."}
    if not bonding and c["state"] != "yes_so_far" and not re.search("your bonding capacity", c["text"]): c["text"] += " Your profile has no bonding amount to compare with."
    # what could stop us: every blocker, then every open requirement the notice itself states
    stop = [{"text": cap(strip(x["text"], x.get("quote", ""))), "level": "blocker" if x["status"] == "blocker" else "confirm", "quote": x.get("quote", ""), "source": x["source"]}
            for x in sorted(pick(("eligibility", "location", "size", "scope", "readiness"), ("blocker",)) + [y for y in checks if y["status"] == "check" and y["dim"] in ("eligibility", "location", "size") and y["source"] in ("notice_text", "verified")]
                            + [y for y in checks if y["status"] == "check" and (y["dim"] == "readiness" and "andatory" in y["text"] or "different due date" in y["text"])], key=lambda y: y["status"] != "blocker")]
    # what isn't known, in the notice and in the profile
    miss = []
    if v.get("kind") == "unknown": miss.append({"k": "value", "who": "notice", "text": "Contract value"})
    elif v.get("kind") == "vehicle_ceiling": miss.append({"k": "value", "who": "notice", "text": "Size of each job (only the total ceiling is published)"})
    if bd["status"] == "unknown": miss.append({"k": "bonding", "who": "notice", "text": "Bonding requirement"})
    if o.get("due_date") in (None, ""): miss.append({"k": "due", "who": "notice", "text": "Bid deadline"})
    if (rec.get("geo") or {}).get("class") == "unknown": miss.append({"k": "place", "who": "notice", "text": "Where the work is"})
    att = a["attachments"]
    if att["listed"] > att["reviewed"]: miss.append({"k": "attachments", "who": "unread", "text": f"{att['listed'] - att['reviewed']} attachment{'s' if att['listed'] - att['reviewed'] != 1 else ''} we haven't read"})
    elif any(x["dim"] == "info" and "statement of work" in x["text"] for x in checks): miss.append({"k": "sow", "who": "unread", "text": "The statement of work or drawings the notice refers to"})
    if not bonding: miss.append({"k": "p_bonding", "who": "profile", "text": "Your bonding capacity"})
    if not (cd.get("business_zip") or "").strip(): miss.append({"k": "p_zip", "who": "profile", "text": "Your business ZIP, for distance"})
    if cd.get("small_business") is None and re.search("small", o.get("set_aside") or "", re.I): miss.append({"k": "p_small", "who": "profile", "text": "Whether you are a small business"})
    # questions worth sending, written from the gaps; never claims the answer
    ask = []
    text_ok = {x["k"] for x in miss}
    if "value" in text_ok: ask.append("What is the estimated price range (magnitude) for this project?")
    if "bonding" in text_ok: ask.append("Are bid, performance or payment bonds required, and in what amounts?")
    for x in checks:
        if x["source"] != "notice_text" or x["status"] not in ("check", "unknown"): continue
        t = x["text"]
        if x["dim"] == "size" and "no bonding capacity amount" in t: ask.append("What bond amounts are required for the bid, and for performance and payment?")
        elif x["dim"] == "size" and "doesn't say whether single" in t: ask.append("Is the stated bonding capacity a single project limit or an aggregate limit?")
        elif x["dim"] == "location" and "within" in t:
            m = re.search(r"within (\d+) miles of (.+?)(?:\.|,|$)", t)
            if m: ask.append(f"How is the {m.group(1)}-mile limit from {m.group(2)} measured, and is it a condition of award?")
        elif x["dim"] == "info" and "NAICS" in t: ask.append("Which NAICS code and size standard apply to this solicitation?")
        elif x["dim"] == "readiness" and re.search("visit|conference", t) and "didn't say" not in t and "attendance was required" in t: ask.append("Was attendance at the site visit required, and can you share the notes?")
        elif x["dim"] == "info" and "different due date" in t: ask.insert(0, "The posted deadline and the notice text give different due dates. Which one applies?")
    for e in a.get("dates") or []:
        if e.get("confirm") and not e.get("passed") and not e.get("cancelled") and e["kind"] in ("site_visit", "pre_bid", "questions", "bid_due") and not e.get("tz"): ask.append(f"What time zone applies to the {_lc(e['label'])}?")
    if "place" in text_ok: ask.append("Where will the work be performed?")
    seen = []; [seen.append(z) for z in ask if z not in seen]
    must = [{"label": e["label"], "when": _dt(e), "passed": bool(e.get("passed")), "date": e["date"], "kind": e["kind"]} for e in a.get("dates") or [] if e.get("mandatory") and not e.get("cancelled") and e["kind"] in ("site_visit", "pre_bid", "registration")]
    return {"qualify": q, "capacity": c, "stop": stop, "missing": miss, "ask": seen[:6], "ask_who": asker, "mandatory": must}
