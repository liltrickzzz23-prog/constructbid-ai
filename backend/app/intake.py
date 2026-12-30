"""Forwarded-email intake (prototype, staging only).

A contractor forwards a bid notice email (from eVA, ESBD, a county, a GC) to their private intake address. We read it as
untrusted data, pull out the opportunity, and add it to that company's dashboard only. Nothing here is shared with any
other company or added to the public notice store, so a notice a contractor received is never redistributed.

Safeguards
- Sender: the forwarding address must belong to a user of the company that owns the intake address, and the inbound
  provider's authentication results must show SPF or DKIM pass for it. Anything else is rejected.
- Content: HTML is reduced to text; nothing in the email is executed, followed, or given to an AI model; text that tries
  to give instructions is stored as plain text and never acted on.
- Links: only https links are kept; links on known procurement domains are marked as source links; javascript:, data:,
  plain http, IP-address and look-alike links are dropped and counted.
- Attachments: never opened. Names, types and sizes are recorded; executable or script types make the email rejected.
- Deadlines: only dates with a four-digit year next to a deadline label are used. Ambiguous or already-past dates are
  flagged "check the deadline" instead of being trusted or used to close the opportunity.
- Duplicates and amendments: one opportunity per company per solicitation number (or agency + title); an amendment adds
  a version and updates the deadline instead of creating a second row.
- Size limits: 2 MB raw, 60,000 characters of text kept.
"""
import re, hashlib, html, json, uuid
from datetime import datetime, date
from email import policy
from email.parser import BytesParser
from urllib.parse import urlsplit

MAX_RAW = 2 * 1024 * 1024
MAX_TEXT = 60000
SOURCE_DOMAINS = ("sam.gov", "eva.virginia.gov", "cgieva.com", "txsmartbuy.gov", "emma.maryland.gov", "ocp.dc.gov", "dgs.dc.gov",
                  "evp.nc.gov", "caleprocure.ca.gov", "dot.ca.gov", "myfloridamarketplace.com", "emarketplace.state.pa.us",
                  "bidnetdirect.com", "demandstar.com", "bonfirehub.com", "opengov.com", "procurement.opengov.com")
BLOCKED_ATTACH = re.compile(r"\.(exe|bat|cmd|com|scr|js|jse|vbs|vbe|ps1|msi|jar|dll|hta|lnk|iso|docm|xlsm|pptm)$", re.I)
LABEL_DEADLINE = r"(?:closing|close|due|response|bid|proposal|submission|opening)\s*(?:date|deadline|by|time)?(?:\s*(?:and|&)\s*time)?"
MONTHS = "january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec"

NOT_THE_DUE_DATE = re.compile(r"(?i)\b(questions?|inquir\w+|rfis?|clarification\w*|pre-?bid|pre-?proposal|site visit|walk-?through|rsvp|registration)\b")

class Rejected(Exception):
    pass

def _text_of(msg):
    parts = []; attachments = []
    for part in msg.walk():
        if part.is_multipart(): continue
        fn = part.get_filename()
        ctype = part.get_content_type()
        if fn or part.get_content_disposition() == "attachment":
            payload = part.get_payload(decode=True) or b""
            attachments.append({"name": (fn or "unnamed")[:120], "type": ctype, "bytes": len(payload)})
            continue
        if ctype in ("text/plain", "text/html"):
            try: t = part.get_content()
            except Exception: t = (part.get_payload(decode=True) or b"").decode("utf-8", "replace")
            if ctype == "text/html":
                links = re.findall(r'''href\s*=\s*["']([^"']+)["']''', t, re.I)
                t = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", t)
                t = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>|</li>", "\n", t)
                t = html.unescape(re.sub(r"<[^>]+>", " ", t)) + "\n" + "\n".join(links)
            parts.append(t)
    text = "\n".join(parts)
    text = re.sub(r"[ \t\r\f\v]+", " ", text); text = re.sub(r"\n\s*\n+", "\n", text)
    return text.strip()[:MAX_TEXT], attachments

def _links(text):
    keep, dropped = [], 0
    for u in dict.fromkeys(re.findall(r"""(?i)\b(?:https?|javascript|data):[^\s<>"')\]]+""", text)):
        u = u.rstrip(".,;")
        p = urlsplit(u)
        host = (p.hostname or "").lower()
        if p.scheme != "https" or not host or re.fullmatch(r"[\d.]+", host) or "@" in p.netloc or host.startswith("xn--") or ".xn--" in host:
            dropped += 1; continue
        official = any(host == d or host.endswith("." + d) for d in SOURCE_DOMAINS) or host.endswith(".gov") or host.endswith(".us") or ".state." in host
        lookalike = (not official) and re.search(r"(sam|eva|esbd|txsmartbuy|emma|bidnet|demandstar)[\-.]?(gov|virginia|texas)?", host) is not None
        if lookalike: dropped += 1; continue
        keep.append({"url": u[:500], "official": official})
    return keep, dropped

def _field(text, labels, maxlen=200):
    for lab in labels:
        m = re.search(rf"(?im)^\s*(?:{lab})\s*[:#\-]\s*(.+)$", text)
        if m: return m.group(1).strip()[:maxlen]
    return ""

def _parse_date(s):
    s = s.strip()
    m = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", s)
    if m:
        mo, d, y = map(int, m.groups())
        try: return date(y, mo, d)
        except ValueError: return None
    m = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{2})\b(?!/)", s)
    if m:
        mo, d, y = map(int, m.groups())
        try: return date(2000 + y, mo, d)
        except ValueError: return None
    m = re.search(rf"(?i)\b({MONTHS})\.?\s+(\d{{1,2}}),?\s+(\d{{4}})\b", s)
    if m:
        try: return datetime.strptime(f"{m.group(1)[:3]} {m.group(2)} {m.group(3)}", "%b %d %Y").date()
        except ValueError: return None
    m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", s)
    if m:
        try: return date(*map(int, m.groups()))
        except ValueError: return None
    return None

def _deadline(text, received):
    found = []; moved = []
    for m in re.finditer(rf"(?im)\b{LABEL_DEADLINE}\s*[:\-]\s*([^\n]{{0,60}})", text):
        line = text[text.rfind("\n", 0, m.start()) + 1:m.end()]
        if NOT_THE_DUE_DATE.search(line[:line.rfind(m.group(1)) if m.group(1) else None]): continue
        d = _parse_date(m.group(1))
        if not d: continue
        if re.search(r"(?i)\b(old|original|previous|former|was)\b", line): continue
        found.append(d)
        if re.search(r"(?i)\b(new|revised|extended|changed|updated)\b", line): moved.append(d)
    for m in re.finditer(r"(?i)\b(?:received|submitted|delivered|due)\b[^\n:]{0,40}?\b(?:no later than|not later than|on or before|by|before)\b\s*:?\s*([^\n]{0,40})", text):
        line = text[text.rfind("\n", 0, m.start()) + 1:m.start(1)]; d = _parse_date(m.group(1))
        if d and not NOT_THE_DUE_DATE.search(line): found.append(d)
    if not found: return None, "No deadline with a full date was found. Check the notice."
    dates = sorted(set(moved or found)); ahead = [x for x in dates if not received or x >= received]
    d = (ahead or dates)[0]; note = ""          # the earliest: being early costs nothing, being late costs the bid
    if len(set(found)) > 1: note = f"Several dates were labelled as deadlines ({', '.join(x.isoformat() for x in sorted(set(found)))}). {'The one marked as new' if moved and len(dates) == 1 else 'The earliest one ahead'} is used. Check the notice."
    if received and d < received: note = "This deadline is before the email arrived. Check the notice."
    return d, note

def _money(text):
    m = re.search(r"(?i)(?:estimated|contract|project|budget|construction)\s+(?:value|cost|amount|budget|range)[^\n$]{0,30}\$\s?([\d,]+(?:\.\d+)?)\s*(million|m\b|k\b)?", text)
    if not m: return 0.0
    v = float(m.group(1).replace(",", ""))
    unit = (m.group(2) or "").lower()
    return v * 1e6 if unit.startswith("m") else v * 1e3 if unit == "k" else v

def _eligibility(text):
    out = []
    for lab, rx in (("SWaM (Virginia small, women- and minority-owned)", r"\bSWaM\b"), ("HUB (Texas historically underutilized business)", r"\bHUBs?\b"),
                    ("DBE", r"\bDBE\b"), ("MBE", r"\bMBE\b"), ("Small business set-aside", r"small business set[- ]aside"),
                    ("SDVOSB", r"\bSDVOSB\b|service[- ]disabled veteran"), ("8(a)", r"\b8\(a\)"), ("Pre-qualification required", r"pre-?qualif"),
                    ("Mandatory pre-bid meeting", r"mandatory\s+pre-?(bid|proposal)"), ("Bid bond required", r"bid bond"), ("Contractor license required", r"(class [abc] contractor|contractor'?s? licen[cs]e)")):
        if re.search(rx, text, re.I): out.append(lab)
    return out

def parse(raw, received=None):
    """Raw email bytes -> extracted fields. Raises Rejected for emails we won't accept."""
    if len(raw) > MAX_RAW: raise Rejected("Email is larger than 2 MB")
    msg = BytesParser(policy=policy.default).parsebytes(raw)
    subject = re.sub(r"(?i)^\s*((fwd?|fw|re)\s*:\s*)+", "", str(msg.get("subject") or "")).strip()[:300]
    text, attachments = _text_of(msg)
    bad = [a["name"] for a in attachments if BLOCKED_ATTACH.search(a["name"])]
    if bad: raise Rejected("Email has a blocked attachment type: " + ", ".join(bad[:3]))
    if not received:
        try: received = msg.get("date").datetime.date()
        except Exception: received = date.today()
    links, dropped = _links(text)
    title = _field(text, ["solicitation title", "project title", "bid title", "title", "project name", "description of work"]) or subject
    sol = _field(text, ["solicitation (?:id|number|no\\.?|#)", "bid (?:number|no\\.?|#)", "ifb (?:number|no\\.?|#)", "rfp (?:number|no\\.?|#)", "project (?:number|no\\.?)", "event id", "ref(?:erence)?\\.? ?(?:number|no\\.?|#)"], 80)
    if not sol:
        m = re.search(r"\b((?:IFB|RFP|RFQ|ITB|ITN)[\s#:\-]*[A-Z0-9][A-Z0-9\-]{3,30})\b", subject + "\n" + text)
        if m: sol = m.group(1).strip()
        else:
            m = re.search(r"(?im)^\s*ref(?:erence)?\.?\s*(?:no|number)\.?\s+([A-Z0-9][A-Z0-9\-/]{3,30})\s*$", text)
            if m: sol = m.group(1)
    agency = _field(text, ["agency(?:/texas smartbuy member name)?", "issuing agency", "issued by", "entity", "owner", "department", "buyer organization", "organization"], 160)
    where = _field(text, ["location", "project location", "place of performance", "work location", "site", "address"], 200)
    d, dnote = _deadline(text, received)
    amendment = bool(re.search(r"(?i)\b(addendum|amendment|amended|revised|revision|change notice)\b", subject))
    cancelled = bool(re.search(r"(?i)\bcancel+(?:ed|ation)\b|\bwithdrawn\b", subject) or re.search(r"(?im)^\s*status\s*:\s*(?:cancel|withdrawn)", text))
    several = len(re.findall(r"(?im)^\s*(?:\d{1,2}[.)]|[-*\u2022])\s+.{8,}\b(?:due|clos\w+|deadline)\b.*\d", text)) >= 2 or len(re.findall(r"(?im)^\s*(?:solicitation|bid|project) (?:title|name)\s*:", text)) >= 2
    desc = _field(text, ["description", "scope of work", "scope", "summary", "project description"], 2000)
    return {"title": title, "agency": agency, "solicitation_number": sol, "description": desc or text[:2000], "location": where,
            "deadline": d.isoformat() if d else "", "deadline_note": dnote, "value": _money(text), "eligibility": _eligibility(text),
            "source_link": next((l["url"] for l in links if l["official"]), ""), "links": links[:20], "links_dropped": dropped,
            "attachments": attachments[:20], "amendment": amendment, "cancelled": cancelled, "several": several, "subject": subject, "received": received.isoformat(), "text": text}

def sender_ok(from_addr, auth_results, allowed):
    """The forwarder must be one of the company's users, and the inbound provider must report SPF or DKIM pass for them."""
    addr = (re.search(r"[\w.+\-']+@[\w\-.]+", from_addr or "") or [""])[0] if re.search(r"@", from_addr or "") else ""
    addr = addr.lower()
    if not addr or addr not in {a.lower() for a in allowed}: return False, "The sender isn't a user of this company"
    dom = addr.split("@")[1]
    ar = (auth_results or "").lower()
    if not re.search(rf"\b(spf=pass[^;]*{re.escape(dom)}|dkim=pass[^;]*{re.escape(dom)}|dkim=pass[^;]*header\.d=[\w.\-]*{re.escape(dom)})", ar):
        return False, "The sender's domain didn't pass SPF or DKIM"
    return True, ""

def state_of(s):
    from app.fit import STATES
    s = s or ""
    m = re.search(r",\s*([A-Z]{2})\b(?:\s+\d{5})?", s)
    if m and m.group(1) in STATES: return m.group(1)
    for code, name in STATES.items():
        if re.search(rf"\b{re.escape(name)}\b", s, re.I): return code
    return ""

def dedupe_key(company_id, f):
    base = (f.get("solicitation_number") or "").upper().replace(" ", "")
    if not base: base = (re.sub(r"\W+", " ", (f.get("agency") or "").lower()).strip() + "|" + re.sub(r"(?i)\b(addendum|amendment|revised)\b.*$", "", re.sub(r"\W+", " ", (f.get("title") or "").lower())).strip())
    return "fwd-" + hashlib.sha256(f"{company_id}|{base}".encode()).hexdigest()[:24]

def store(se, company_id, f):
    """Add or update the company's opportunity. Returns (opportunity id, 'added' | 'amended' | 'duplicate')."""
    from app.database import Opportunity
    from app import recommend as REC, trades as TR
    key = dedupe_key(company_id, f)
    if f.get("cancelled"): f = {**f, "title": "CANCELLED: " + re.sub(r"(?i)^\s*cancel+ed\s*:\s*", "", f["title"])}
    st = state_of(f["location"]) or state_of(f["agency"])
    if not st:
        st, foreign, _, _ = REC.locate({"title": f["title"], "pop_state": "", "agency": f["agency"]}, (f["location"] + "\n" + f["description"])[:3000])
    prim, _, _ = TR.notice_scope({"title": f["title"], "naics": ""}, f["description"][:3000])
    sa = "; ".join(e for e in f["eligibility"] if re.search(r"set-aside|SDVOSB|8\(a\)", e))
    entry = {"received": f["received"], "subject": f["subject"][:200], "deadline": f["deadline"], "deadline_note": f["deadline_note"], "amendment": f["amendment"]}
    row = se.get(Opportunity, key)
    if row:
        versions = list(row.versions or [])
        if any(v.get("subject") == entry["subject"] and v.get("deadline") == entry["deadline"] for v in versions): return key, "duplicate"
        versions.append(entry); row.versions = versions
        if f.get("cancelled") and not (row.title or "").startswith("CANCELLED"): row.title = ("CANCELLED: " + (row.title or ""))[:300]
        if f["deadline"]: row.due_date = f["deadline"]
        if f["description"] and f["amendment"]: row.description_text = ((row.description_text or "") + "\n\n--- " + f["subject"][:120] + " ---\n" + f["description"])[:MAX_TEXT]
        row.last_changed_at = datetime.utcnow(); se.commit()
        return key, "amended"
    row = Opportunity(id=key, company_id=company_id, title=f["title"][:300], agency=f["agency"][:200], location=st or f["location"][:100],
                      pop_state=st or None, due_date=f["deadline"], value=f["value"] or 0, set_aside=sa[:200], scope="", status="new",
                      source="forwarded", sam_notice_id=None, sam_sol_number=f["solicitation_number"][:80], sam_posted_date=f["received"],
                      sam_type="Forwarded notice", sam_link=f["source_link"], description_text=f["description"][:MAX_TEXT], description_status="forwarded",
                      resource_links=[l["url"] for l in f["links"] if l["official"]][:10], contacts=[],
                      versions=[entry], last_changed_at=datetime.utcnow())
    row.notes = ""
    se.add(row); se.commit()
    return key, "added"
