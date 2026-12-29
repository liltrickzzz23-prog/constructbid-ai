"""One source attribution model for every screen, alert and export (Dec 28 assignment, section 1).

Two questions are kept apart:
  1. Where did a FACT come from?  sam, text, award, import, manual, email, profile, confirmed, ai, missing
  2. Is a statement a CONCLUSION ConstructBid worked out?  calc, always with what it was based on

Rules
- Only an opportunity that came from SAM.gov (source "sam.gov") can carry the "SAM.gov" label. A field from a
  contractor's spreadsheet, typed in by hand or read from a forwarded email never inherits it, whatever it looks like.
- A comparison ("above your bonding", "in your service area", "not one of your NAICS codes") is a calculation even when
  one side of it is a published fact. It is labeled "Calculated" and says what it compared.
- When an imported record has the same solicitation number as an official notice, the official notice is shown next to
  it: what matches, what differs, and which one the app is using, field by field. Nothing is overwritten unless the
  contractor chooses the official value, and the replaced value is kept in field_sources.

The recommendation engine's own "source" codes (verified, notice_text, calculated, ...) are left as they are because
the engine is frozen for the benchmark; this module translates them for people.
"""
import re

KINDS = {
    "sam": ("SAM.gov", "Published by the government in the notice's data on SAM.gov"),
    "text": ("Notice text", "Written in the notice on SAM.gov, shown with its own words"),
    "award": ("Award records", "Published in federal award records on USAspending.gov"),
    "import": ("Your file", "From a spreadsheet you imported. Not checked against SAM.gov"),
    "manual": ("You entered", "Typed in by your company. Not checked against SAM.gov"),
    "email": ("Forwarded email", "Read from an email you forwarded. Not checked against SAM.gov"),
    "profile": ("Your profile", "From your company profile"),
    "confirmed": ("You confirmed", "Your company marked this as checked"),
    "calc": ("Calculated", "Worked out by ConstructBid by comparing facts. Not a government statement"),
    "ai": ("AI reading", "Read from the notice by AI. Check it against the quote"),
    "dc": ("DC open data", "Published by the District of Columbia's Office of Contracting and Procurement. Not a federal notice, and not on SAM.gov"),
    "missing": ("Not stated", "Not found in the information available here"),
    "confirm": ("Confirm this", "You need to check this yourself"),
}
OFFICIAL = {"sam", "text", "award"}
FIELDS = ("title", "agency", "naics", "psc_code", "set_aside", "due_date", "value", "place", "sam_sol_number", "sam_posted_date", "sam_type", "scope")
FIELD_LABEL = {"title": "Title", "agency": "Agency", "naics": "NAICS code", "psc_code": "Product or service code", "set_aside": "Set-aside", "due_date": "Bid deadline",
               "value": "Contract value", "place": "Location", "sam_sol_number": "Solicitation number", "sam_posted_date": "Posted date",
               "sam_type": "Notice type", "scope": "Description"}


def origin(source):
    """Where the whole record came from: {kind, label, detail, official}."""
    s = (source or "manual").strip(); low = s.lower()
    if low == "sam.gov": k, d = "sam", "This record comes from SAM.gov."
    elif low == "dc_pass": k, d = "dc", "A Washington, DC government solicitation, from the District's open data. Federal rules such as SAM.gov registration don't apply unless the solicitation says so."
    elif low.startswith("csv"):
        name = s[4:].strip() if len(s) > 4 else ""
        k, d = "import", f"Imported from your file{' ' + name if name else ''}. Nothing here has been checked against SAM.gov."
    elif low.startswith("forwarded") or low.startswith("email"): k, d = "email", "Read from an email you forwarded. Nothing here has been checked against SAM.gov."
    else: k, d = "manual", "Added by hand. Nothing here has been checked against SAM.gov."
    return {"kind": k, "label": KINDS[k][0], "detail": d, "official": k == "sam", "file": s[4:].strip() if low.startswith("csv:") else ""}


def _has(d, f):
    if f == "place": return bool(d.get("pop_city") or d.get("pop_state") or d.get("location"))
    if f == "scope": return bool(d.get("scope") or d.get("has_description_text") or d.get("_text"))
    return bool(d.get(f))


def field_sources(d):
    """{field: kind} for every shown field. A stored override (the contractor chose the official value, or typed over
    a published one) wins; otherwise the field has the record's own origin; an empty field is "missing"."""
    o = origin(d.get("source"))["kind"]; over = d.get("field_sources") or {}
    out = {}
    for f in FIELDS:
        if not _has(d, f): out[f] = "missing"; continue
        k = (over.get(f) or {}).get("k")
        out[f] = k if k in KINDS else ("text" if f == "scope" and o == "sam" else o)
    if out["set_aside"] == "missing" and o == "sam": out["set_aside"] = "sam"     # SAM.gov publishes "no set-aside used" as an empty field
    return out


# ------------------------------------------------------------------ relabel the engine's output
# Statements that repeat a published field and nothing else.
_FACT = (re.compile(r"^Open to all businesses \(no set-aside\)$"), re.compile(r"^No set-aside: open to all businesses"), re.compile(r"^Only the total ceiling for the whole contract vehicle"),
         re.compile(r"^\d+ attachments? not reviewed"), re.compile(r"^Small business set-aside$"))


def _basis(c, o, fs):
    """What a conclusion was worked out from, in plain words."""
    t, dim = c.get("text") or "", c.get("dim") or ""
    who = {"sam": "SAM.gov", "import": "your file", "manual": "what you entered", "email": "the forwarded email", "dc": "DC's listing"}[o]
    def src(f):
        k = fs.get(f) or "missing"
        return {"sam": "SAM.gov", "import": "your file", "manual": "what you entered", "email": "the forwarded email", "dc": "DC's listing", "missing": "not stated"}.get(k, who)
    if dim == "trade" and "NAICS" in t: return f"NAICS code ({src('naics')}) compared with your profile's codes"
    if dim == "trade": return f"the title and codes ({who}) compared with the work in your profile"
    if dim == "scope": return f"the {'product or service code' if fs.get('psc_code') not in (None, 'missing') else 'title'} ({who}) and the kinds of work in your profile"
    if dim == "travel": return "approximate ZIP code distance and your travel radius"
    if dim == "location": return f"place of performance ({src('place')}) compared with your profile"
    if dim == "eligibility": return f"set-aside ({src('set_aside')}) compared with your profile"
    if dim == "size" and t.startswith("Bonding required"): return f"the bonding wording quoted below compared with your profile" if c.get("quote") else "the notice wording and your profile"
    if dim == "size": return f"contract value ({src('value')}) compared with your profile"
    if dim == "readiness" and "Due" in t: return f"bid deadline ({src('due_date')}) and today's date"
    return f"{who} and your profile"


_COMPARES = re.compile(r"your (profile|bonding|service area|codes|capacity|business|travel|preferred)|you (list|told|are)|not one of your|in your|within your|with the work you list|likely farther|looks within|close to the limit|has passed|was [A-Z][a-z]{2} \d|Due (today|in)", re.I)


def attribute(c, o, fs):
    """{k, basis} for one engine check, blocker or evidence line."""
    s = c.get("source"); t = c.get("text") or ""
    note = {"sam": "text", "import": "import", "manual": "manual", "email": "email", "dc": "dc"}[o]
    if s == "ai": return {"k": "ai", "basis": ""}
    if s == "missing": return {"k": "missing", "basis": ""}
    if s == "notice_text": 
        if _COMPARES.search(t): return {"k": "calc", "basis": _basis(c, o, fs), "quoted_from": note}
        return {"k": note, "basis": ""}
    if any(p.search(t) for p in _FACT):
        f = "value" if "ceiling" in t else "set_aside"
        k = fs.get(f, o)
        return {"k": k if k != "missing" else o, "basis": ""} if not ("Open to all" in t or "open to all" in t) or fs.get("set_aside") != "missing" else {"k": "missing", "basis": "no set-aside is given, so this assumes none"}
    if s in ("zip", "title", "text", "inferred"): return {"k": "calc", "basis": {"zip": "the ZIP code", "title": "a place named in the title", "text": "a place named in the text", "inferred": "a site named in the title"}[s]}
    return {"k": "calc", "basis": _basis(c, o, fs)}


# Engine sentences mention SAM.gov because every benchmark record comes from there. For other records they'd be untrue.
_NONSAM = [
    (r"Open the notice on SAM\.gov to read them\.", "Get them from whoever issued the bid."),
    (r"Read (them|it) on SAM\.gov before deciding\.", r"Read \1 before deciding."),
    (r"\s*listed on SAM\.gov", ""), (r"but SAM\.gov lists", "but the record lists"),
    (r"(Read|Download) the full solicitation( and (all|every) [^.]*?)? (on|from) SAM\.gov", r"\1 the full solicitation\2 from whoever issued the bid"),
    (r"Read the solicitation and all (\d+) attachments? on SAM\.gov", r"Read the solicitation and all \1 attachments"),
    (r"Not published on SAM\.gov", "Not in your record"), (r"SAM\.gov (set-aside field|response date)", r"Your record's \1"),
    (r" on SAM\.gov", ""), (r"The notice hasn't been read in depth yet", "Only the details you provided have been read"),
    (r"in the notice text", "in the description you provided"), (r"The notice text", "The description you provided"), (r"the notice text", "the description you provided"),
    (r"The notice refers to", "The description refers to"), (r"The notice doesn't state", "The description you provided doesn't state"),
    (r"the notice requires", "the description requires"), (r"The notice's NAICS", "The record's NAICS"), (r"The notice doesn't say", "The description doesn't say"),
    (r"the notice doesn't say", "the description doesn't say"), (r"the notice asks for", "the description asks for"), (r"the notice gives no", "the record gives no"),
]


_DC = [(r"The notice hasn't been read in depth yet", "Only DC's short listing has been read, not the solicitation documents"), (r"Not published on SAM\.gov", "Not in DC's listing"), (r"SAM\.gov (set-aside field|response date)", r"DC's \1"),
       (r"[Tt]he notice text", "DC's listing"), (r"\bThe notice\b", "DC's listing"), (r"\bthe notice\b", "DC's listing"), (r"(on|from) SAM\.gov", r"\1 DC's procurement site"), (r"SAM\.gov", "DC's listing")]
def plain(text, o):
    if o == "sam" or not text: return text
    if o == "dc":
        for pat, rep in _DC: text = re.sub(pat, rep, text)
    for pat, rep in _NONSAM: text = re.sub(pat, rep, text)
    return text


def relabel(rec, d):
    """Adds "src" ({k, basis}) to every statement in a recommendation and corrects SAM.gov wording for records that
    didn't come from there. Never changes the recommendation, a status or the engine's own source codes."""
    if not rec: return rec
    o = origin(d.get("source"))["kind"]; fs = field_sources(d); out = dict(rec)
    def one(c):
        c = dict(c); c["src"] = attribute(c, o, fs); c["text"] = plain(c.get("text"), o); return c
    if out.get("blocker"): 
        b = dict(out["blocker"]); hit = next((c for c in (out.get("assess") or {}).get("checks") or [] if c.get("text") == b.get("text")), None)
        out["blocker"] = one({**b, "dim": (hit or {}).get("dim", ""), "source": (hit or b).get("source")})
    if out.get("evidence"): out["evidence"] = [one({**e, "dim": _dim_of(e.get("text") or "")}) for e in out["evidence"]]
    out["headline"] = plain(out.get("headline"), o); out["next"] = plain(out.get("next"), o)
    v = dict(out.get("value") or {})
    if v:
        k = {"verified": fs.get("value"), "ai": "ai", "missing": "missing"}.get(v.get("source"), "text" if o == "sam" else o)
        v["src"] = {"k": k or o, "basis": ""}; v["text"] = plain(v.get("text"), o); out["value"] = v
    g = dict(out.get("geo") or {})
    if g: 
        gs = g.get("source")
        g["src"] = {"k": fs["place"] if gs in ("verified", "sam", None, "") else ("text" if o == "sam" and gs in ("title", "text") else "calc" if gs in ("zip", "inferred", "title", "text") else "ai" if gs == "ai" else fs["place"]),
                    "basis": {"zip": "worked out from the ZIP code", "inferred": "worked out from the site named in the title", "title": "named in the title", "text": "named in the text"}.get(gs, "")}
        out["geo"] = g
    dl = dict(out.get("deadline") or {})
    if dl: dl["src"] = {"k": fs["due_date"], "basis": ""}; dl["note"] = plain(dl.get("note"), o); out["deadline"] = dl
    a = out.get("assess")
    if a:
        a = dict(a); a["checks"] = [one(c) for c in a.get("checks") or []]; a["must_confirm"] = [plain(t, o) for t in a.get("must_confirm") or []]
        a["dimensions"] = [{**x, "items": [plain(t, o) for t in x.get("items") or []]} for x in a.get("dimensions") or []]
        out["assess"] = a
    return out if o == "sam" else _deep(out, o)


def _deep(x, o):
    """No leftover wording anywhere in the record (value sources, eligibility notes) says SAM.gov when it isn't."""
    if isinstance(x, str): return plain(x, o)
    if isinstance(x, list): return [_deep(i, o) for i in x]
    if isinstance(x, dict): return {k: v if k in ("quote", "basis", "src") else _deep(v, o) for k, v in x.items()}
    return x


def _dim_of(t):
    if re.search(r"NAICS|trade|work you list|matches your", t, re.I): return "trade"
    if re.search(r"set-?aside|eligib|certif|small business", t, re.I): return "eligibility"
    if re.search(r"service area|place of performance|miles", t, re.I): return "location"
    if re.search(r"bond|value", t, re.I): return "size"
    if re.search(r"due|deadline", t, re.I): return "readiness"
    return ""


def requirement_sources(req, d):
    """Proposal requirements: replaces the raw code with a labeled source for the record's real origin."""
    o = origin(d.get("source"))["kind"]; fs = field_sources(d)
    for i in req.get("items") or []:
        s = i.get("source"); f = "due_date" if i["cat"] == "deadline" else "set_aside" if i["id"] == "setaside" else None
        k = {"missing": "missing", "ai": "ai"}.get(s) or ("text" if s == "notice_text" and o == "sam" else fs.get(f, o) if s == "notice_field" and f else o)
        i["src"] = {"k": k, "label": KINDS[k][0]}
        if o != "sam": i["text"] = plain(i["text"], o); i["quote"] = plain(i["quote"], o)
        elif i["quote"].startswith("SAM.gov response date: "): i["quote"] = "SAM.gov response date: " + _readable(i["quote"][23:])
    return req


def _readable(raw):
    m = re.match(r"(\d{4})-(\d\d)-(\d\d)(?:T(\d\d):(\d\d))?", raw or "")
    if not m: return raw
    from datetime import date
    s = date(int(m[1]), int(m[2]), int(m[3])).strftime("%B %-d, %Y")
    if m[4]: h = int(m[4]); s += f", {h % 12 or 12}:{m[5]} {'PM' if h >= 12 else 'AM'}"
    return s


# ------------------------------------------------------------------ matching an imported record to its official notice
CMP = ("due_date", "set_aside", "naics", "value", "place", "title", "agency")


def _norm(f, v):
    v = str(v or "").strip()
    if f == "due_date": return v[:10]
    if f == "value":
        try: return str(round(float(v or 0))) if float(v or 0) else ""
        except ValueError: return ""
    if f == "set_aside":
        t = re.sub(r"[^a-z0-9]+", " ", v.lower()).strip()
        if t in ("", "none", "n a", "full open", "full and open", "no set aside used"): return "none"
        if re.search(r"small business", t) and not re.search(r"8 a|hubzone|service|women|veteran", t): return "small business"
        for pat, lab in ((r"8 ?a\b", "8a"), (r"hubzone", "hubzone"), (r"sdvosb|service disabled", "sdvosb"), (r"edwosb|economically", "edwosb"), (r"wosb|women", "wosb")):
            if re.search(pat, t): return lab
        return t
    if f == "place":
        m = re.search(r"\b([A-Z]{2})\b", v); return (m.group(1) if m else v.lower())
    return re.sub(r"[^a-z0-9]+", " ", v.lower()).strip()


def _place(d):
    st = d.get("pop_state") or ""; city = (d.get("pop_city") or "").title()
    return ", ".join(x for x in (city, st) if x) or (d.get("location") or "")


def official_matches(se, opps):
    """{opportunity id: match} for records that didn't come from SAM.gov but share a solicitation number with a stored
    official notice. A shared number alone is reported as a possible match; the titles have to agree to call it the same."""
    from sqlalchemy import or_
    from app.database import PublicNotice
    from app import ingest as ING
    want = {}
    for o in opps:
        if (o.source or "") == "sam.gov" or not o.sam_sol_number: continue
        b = ING.sol_base(o.sam_sol_number)
        if b and len(b) >= 8 and re.search(r"\d", b): want.setdefault(b, []).append(o)
    if not want: return {}
    keys = list(want); found = {}
    for i in range(0, len(keys), 40):
        chunk = keys[i:i + 40]
        for n in se.query(PublicNotice).filter(or_(*[PublicNotice.group_key.like(f"sol:%:{k}") for k in chunk])).all():
            b = (n.group_key or "").rsplit(":", 1)[-1]
            if b in want: found.setdefault(b, []).append(n)
    out = {}
    for b, ns in found.items():
        n = sorted(ns, key=lambda x: ((x.active or "") != "No", x.posted_date or ""))[-1]; nd = dict(n.data or {})
        for o in want[b]:
            same = ING.titles_agree(o.title, nd.get("title"))
            over = getattr(o, "field_sources", None) or {}
            mine = {"due_date": o.due_date, "set_aside": o.set_aside, "naics": o.naics, "value": o.value, "place": _place({"pop_city": o.pop_city, "pop_state": o.pop_state, "location": o.location}), "title": o.title, "agency": o.agency}
            off = {"due_date": nd.get("due_date"), "set_aside": nd.get("set_aside"), "naics": n.naics or nd.get("naics"), "value": nd.get("value"), "place": _place(nd), "title": nd.get("title"), "agency": nd.get("agency")}
            fields = []
            for f in CMP:
                a, c = _norm(f, mine[f]), _norm(f, off[f])
                if f in ("title", "agency") and a and c: st = "same" if (same if f == "title" else (a in c or c in a or bool(set(a.split()) & set(c.split()) - {"the", "of", "department", "dept"}))) else "differs"
                elif not c or (f == "set_aside" and c == "none" and a == "none"): st = "same" if a == c else "official_missing"
                elif not a or (f == "set_aside" and not (mine[f] or "").strip()): st = "yours_missing"
                else: st = "same" if a == c else "differs"
                fields.append({"field": f, "label": FIELD_LABEL[f], "yours": mine[f] or "", "official": off[f] or "", "status": st,
                               "using": "official" if (over.get(f) or {}).get("k") == "sam" else "yours"})
            out[o.id] = {"notice_id": n.notice_id, "certain": bool(same), "active": n.active != "No", "link": nd.get("sam_link") or "", "sol": o.sam_sol_number,
                         "fields": fields, "discrepancies": [f for f in fields if f["status"] in ("differs", "yours_missing") and f["field"] not in ("title", "agency")]}
    return out


def use_official(o, match, fields):
    """Copies chosen official values into the contractor's record and remembers where each came from and what it replaced."""
    from datetime import datetime
    over = dict(getattr(o, "field_sources", None) or {}); done = []
    for f in match["fields"]:
        k = f["field"]
        if k not in fields or k in ("title", "agency") or not f["official"]: continue
        over[k] = {"k": "sam", "notice": match["notice_id"], "was": f["yours"], "at": datetime.utcnow().isoformat(timespec="seconds")}
        if k == "place":
            parts = [x.strip() for x in str(f["official"]).split(",")]
            o.location = parts[-1]; o.pop_state = parts[-1] if len(parts[-1]) == 2 else o.pop_state; o.pop_city = parts[0] if len(parts) > 1 else o.pop_city
        else: setattr(o, k, f["official"])
        done.append(k)
    o.field_sources = over
    return done


def restore_yours(o, fields):
    over = dict(getattr(o, "field_sources", None) or {}); done = []
    for k in fields:
        x = over.get(k)
        if not x or x.get("k") != "sam": continue
        if k == "place": o.location = x.get("was") or ""; o.pop_city = None; o.pop_state = None
        elif k == "value": o.value = float(x.get("was") or 0)
        else: setattr(o, k, x.get("was") or "")
        over.pop(k); done.append(k)
    o.field_sources = over
    return done
