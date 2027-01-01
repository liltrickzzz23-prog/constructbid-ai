"""Who may bid, and what is actually known about this company. Five things are kept apart and never merged:

  requirement  what the solicitation asks for, in its own words
  contractor   what the contractor entered or confirmed (their word, not checked by anyone here)
  verified     what an official record showed when ConstructBid looked it up (company.verified, written only by the SAM.gov lookup)
  confirm      needs the contractor to check
  missing      nothing on file

ConstructBid never says it verified a registration, size, ownership or certification unless a lookup result is stored with
its source and date. A stored lookup says what SAM.gov listed that day; it is not a decision that the company is eligible.
"""
import re
from datetime import date, datetime

PROGRAMS = [      # key, name, what counts in a profile, how solicitations write it. Order matters: the narrower program first.
    ("EDWOSB", "Economically Disadvantaged Women-Owned Small Business", {"edwosb"}, r"\bEDWOSB\b|economically disadvantaged wom[ae]n"),
    ("WOSB", "Women-Owned Small Business", {"wosb", "edwosb"}, r"(?<!ED)\bWOSB\b|(?<!disadvantaged )wom[ae]n[- ]owned small"),
    ("SDVOSB", "Service-Disabled Veteran-Owned Small Business", {"sdvosb"}, r"\bSDVOSBC?\b|service[- ]disabled veteran"),
    ("VOSB", "Veteran-Owned Small Business", {"vosb", "sdvosb"}, r"(?<!SD)\bVOSB\b|(?<!disabled )veteran[- ]owned small"),
    ("HUBZone", "HUBZone small business", {"hubzone"}, r"\bHUB[- ]?Zone\b"),
    ("8(a)", "8(a) program participant", {"8(a)", "8a"}, r"\b8\s?\(a\)"),
    ("small", "Small business", set(), r"(?:total|partial|100\s?(?:%|percent)) small business|small business (?:set|concerns? only)|set[- ]aside for small"),
]
NAME = {k: n for k, n, _, _ in PROGRAMS}
STATES = {"open": "Open to any responsible firm", "verified": "Listed in an official record", "contractor": "Stated by you, not verified", "confirm": "Needs your confirmation", "missing": "Nothing on file", "conflict": "The notice disagrees with itself", "no": "Your profile says no"}


def program(t):
    """The program a set-aside field or sentence names, or None."""
    for k, _, _, pat in PROGRAMS:
        if re.search(pat, t or "", re.I): return k
    return "small" if re.search(r"small business", t or "", re.I) and re.search(r"set[- ]?aside|\(FAR 19", t or "", re.I) else None


def stated_in_text(text):
    """[(program, sentence)] for sentences that set the competition aside. Clauses that only mention a program don't count."""
    out = []
    for s in re.split(r"(?<=[.;])\s+|\n+", text or ""):
        if not re.search(r"set[- ]?aside|sole[- ]source|competed (?:as|under)|restricted to|only .{0,40}(?:firms|concerns|businesses) (?:may|are eligible)|full and open|unrestricted", s, re.I): continue
        if re.search(r"not (?:a |been )?set[- ]?aside|\bif\b|subcontracting goal|previous(?:ly)?", s, re.I): continue
        k = "open" if re.search(r"full and open|unrestricted", s, re.I) and not program(s) else program(s)
        if k and k not in [x[0] for x in out]: out.append((k, " ".join(s.split())[:300]))
    return out


def _held(key, cd):
    want = next(w for k, _, w, _ in PROGRAMS if k == key); have = {str(c).strip().lower() for c in cd.get("certifications") or []}
    return bool(want & have)


def _expired(key, docs, today):
    """A Library file for this certification whose expiry date has passed, unless a current one is also there."""
    pat = next(p for k, _, _, p in PROGRAMS if k == key); hit = [d for d in (docs or {}).values() if d.get("expires_on") and (d.get("category") in (None, "certification", "other")) and re.search(pat + r"|" + re.escape(key), d.get("name") or "", re.I)]
    if not hit or any(d["expires_on"] >= today.isoformat() for d in hit): return None
    return max(hit, key=lambda d: d["expires_on"])


def _day(s):
    try: return datetime.strptime((s or "")[:10], "%Y-%m-%d").strftime("%B %-d, %Y")
    except ValueError: return ""


def _lookup(cd, today, within=60):
    """A stored SAM.gov lookup, only if it is for this company's own UEI and recent enough to mean anything."""
    v = cd.get("verified") or {}
    if v.get("source") != "SAM.gov entity record" or not v.get("checked_on") or not cd.get("uei") or v.get("uei") != cd.get("uei"): return None
    try: age = (today - date.fromisoformat(v["checked_on"][:10])).days
    except ValueError: return None
    return {**v, "age": age} if 0 <= age <= within else None


def items(set_aside, naics, text, cd, docs=None, confirmed=None, today=None, federal=True):
    """[{id, label, requirement, quote, state, evidence, proposal, next, blocks_submission}]. confirmed: {id: date the
    contractor ticked it for this offer}. proposal is what the exported requirements list may say, markers included."""
    today = today or date.today(); cf = confirmed or {}; look = _lookup(cd, today); out = []
    def add(i, label, req, quote, state, evidence, claim="", ask="", nxt=""):
        day = _day(cf.get(i)) if state in ("contractor", "confirm") else ""
        if day: evidence = f"You confirmed this for this offer on {day}. ConstructBid didn't verify it."; state = "contractor"
        prop = claim if day or state in ("verified", "open") else f"{claim} {ask}".strip() if state == "contractor" else ask
        out.append({"id": i, "label": label, "requirement": req, "quote": quote, "state": state, "state_label": STATES[state], "evidence": evidence, "proposal": prop, "next": "" if day else nxt, "confirmed_on": cf.get(i) if day else "",
                    "can_confirm": state in ("contractor", "confirm"), "blocks_submission": state not in ("open", "verified") and not day})
    sa = (set_aside or "").strip(); field = None if not sa else "open" if re.fullmatch(r"(?i)none|n/a|full (?:&|and) open.*|no set aside used.*", sa) else program(sa) or ("small" if re.fullmatch(r"(?i)(?:total |partial )?small business(?:es)?(?: \(sba\))?", sa) else "other")
    said = stated_in_text(text); kinds = [k for k, _ in said]; quote = f"SAM.gov set-aside field: {sa}" if field and federal else f"Set-aside: {sa}" if field else said[0][1] if said else ""
    nm = lambda k: "open competition" if k == "open" else NAME.get(k, k); narrow = [k for k in kinds if k not in ("small", "open")]; ask_co = "Ask the contracting officer in writing which one applies."
    if field and field != "other" and kinds and field not in kinds and not (kinds == ["small"] and field != "open"):
        add("setaside", "Set-aside", f"The set-aside field says \u201c{sa}\u201d, but the notice text says {nm(kinds[0])}.", said[0][1], "conflict", "The two don't agree, and only one can be right.", ask="[[CONFIRM: which set-aside applies. The notice gives two different ones; ask the contracting officer]]", nxt=ask_co)
    elif len(narrow) > 1:
        add("setaside", "Set-aside", "The notice text names more than one set-aside.", " / ".join(q for _, q in said)[:300], "conflict", "Named: " + ", ".join(nm(k) for k in kinds) + ".", ask="[[CONFIRM: which set-aside applies. The notice names more than one; ask the contracting officer]]", nxt=ask_co)
    else:
        key = field or (narrow or kinds or [None])[0]
        if key == "open": add("setaside", "Set-aside", "No set-aside.", quote, "open", "Any responsible firm may offer.", "Open to any responsible firm; no set-aside applies")
        elif key == "other" and re.search(r"\bCBE\b|certified business enterprise", sa, re.I):
            has = "cbe" in {str(c).strip().lower() for c in cd.get("certifications") or []}
            add("setaside", "DC CBE status", "Only firms the District has certified as a Certified Business Enterprise may submit. This is DC's own program, not a federal set-aside.", quote, "contractor" if has else "confirm", "Your company profile lists it. ConstructBid didn't verify it." if has else "Nothing in your profile says you hold it. A federal certification such as 8(a) or HUBZone doesn't count.",
                "The offeror states that it holds DC CBE certification", "[[CONFIRM: your firm is certified by the DC Department of Small and Local Business Development]]", "Look yourself up in DC's CBE directory before you spend time on this.")
        elif key == "other": add("setaside", "Set-aside", f"Set-aside: {sa}.", quote, "confirm", "ConstructBid doesn't recognize this program, so it can't compare it with your profile.", f"The offeror states that it is eligible under this set-aside ({sa})", "[[CONFIRM: your firm is eligible under this set-aside]]", "Check the program's rules yourself.")
        elif key == "small": _size(add, cd, naics, quote, "setaside", "Only small businesses may submit.")
        elif key:
            req = f"Only {NAME[key]} firms may submit."; ex = _expired(key, docs, today); lab = f"{key} status"; claim = f"The offeror states that it holds {key} status"
            if ex: add("setaside", lab, req, quote, "confirm", f"The file \u201c{ex['name']}\u201d expired on {_day(ex['expires_on'])}." + (" Your profile still lists the certification." if _held(key, cd) else ""), claim, f"[[CONFIRM: your {key} certification is current. The certificate on file expired {_day(ex['expires_on'])}]]", "Renew it, or upload the current certificate, before relying on it.")
            elif look and key.lower() in {str(c).lower() for c in look.get("certifications") or []}: add("setaside", lab, req, quote, "verified", f"SAM.gov listed {key} for UEI {cd['uei']} on {_day(look['checked_on'])}. That is what the record said that day, not a ruling that you are eligible.", f"The offeror's SAM.gov record listed {key} status on {_day(look['checked_on'])}", nxt="Check that it is still current on the day you submit.")
            elif _held(key, cd): add("setaside", lab, req, quote, "contractor", "Your company profile lists it. ConstructBid didn't verify it.", claim, f"[[CONFIRM: your {key} certification is current and shows in SAM.gov]]", "Confirm it is current and shows in SAM.gov.")
            elif cd.get("certs_confirmed"): add("setaside", lab, req, quote, "no", "You told us your certification list is complete, and this isn't on it.", ask=f"[[ADD: your {key} status. Your profile doesn't list it, and only eligible firms may submit]]", nxt="Don't submit unless you hold this status.")
            else: add("setaside", lab, req, quote, "missing", "Your profile doesn't list this certification.", ask=f"[[ADD: your {key} status, only if you hold it. Your profile doesn't list it]]", nxt="Add it to your profile if you hold it.")
            _size(add, cd, naics, "", "size", "The program is for small businesses, so the size standard applies too.")
    if federal:
        m = re.search(r"[^.\n]*(?:registered in (?:sam\b|the system for award)|(?:active|current)[^.\n]{0,30}(?:sam\b|system for award))[^.\n]*", text or "", re.I); q = " ".join(m.group(0).split())[:300] if m else ""
        lab, req, claim = "SAM.gov registration", "Federal offers need an active registration.", "The offeror states that its SAM.gov registration is active"
        if look and str(look.get("registration_status") or "").lower() == "active" and (look.get("registration_expires") or "9999")[:10] >= today.isoformat():
            add("sam", lab, req, q, "verified", f"SAM.gov showed UEI {cd['uei']} as active on {_day(look['checked_on'])}" + (f", expiring {_day(look['registration_expires'])}" if look.get("registration_expires") else "") + ".", f"The offeror's SAM.gov registration was active on {_day(look['checked_on'])}", nxt="Check again on the day you submit.")
        elif cd.get("uei"): add("sam", lab, req, q, "confirm", "You entered a UEI. ConstructBid hasn't checked whether the registration is active.", claim, "[[CONFIRM: your SAM.gov registration is active]]", "Look yourself up on SAM.gov and check the status and expiry date.")
        else: add("sam", lab, req, q, "missing", "No UEI on file.", ask="[[ADD: your SAM.gov registration. No UEI is on file]]", nxt="Add your UEI in Settings, then check your registration on SAM.gov.")
        add("reps", "Representations and certifications", "Most federal offers rely on the annual representations in SAM.gov.", "", "confirm", "ConstructBid can't see your representations.", "The offeror states that its representations are current", "[[CONFIRM: your representations in SAM.gov are current and correct for this offer]]", "Open your SAM.gov record and read them.")
    return out


def _size(add, cd, naics, quote, i, req):
    lab = "Small business size"; code = f"NAICS {naics}" if naics else "this notice's NAICS code"; claim = f"The offeror states that it is small under {code}"
    if cd.get("small_business") is True: add(i, lab, req, quote, "contractor", "You said the company is small under its size standards. ConstructBid didn't verify it.", claim, f"[[CONFIRM: small under the size standard for {code}]]", f"Check it against the size standard for {code}.")
    elif cd.get("small_business") is False: add(i, lab, req, quote, "no", "Your profile says the company is not a small business.", ask="[[ADD: your size status. Your profile says you are not a small business, and only small businesses may submit]]", nxt="Don't submit unless your profile is wrong.")
    else: add(i, lab, req, quote, "missing", "You haven't said whether the company is small.", ask=f"[[ADD: whether you are small under {code}. Your profile doesn't say]]", nxt=f"Check the SBA size standard for {code}, then answer it in Settings.")
