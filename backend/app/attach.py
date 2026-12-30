"""Solicitation documents a contractor attaches to one opportunity (prototype, off unless ATTACHMENTS_PROTOTYPE=1).

The file is untrusted. Its type is decided from its bytes, its text is read by a separate limited process
(app/extract_worker.py), and everything here treats that text as data: it is searched with fixed patterns, shown with its
page, and never followed as an instruction, sent to an AI service or sent anywhere else. What could not be read is said
page by page; a drawing, a scan or an unreadable file is never counted as read."""
import os, re, sys, json, subprocess, threading, hashlib
from datetime import date

MAX_BYTES = 15 << 20; MAX_FILES = 20; MAX_COMPANY_BYTES = 150 << 20
GATE = threading.BoundedSemaphore(2)
def on(): return os.environ.get("ATTACHMENTS_PROTOTYPE") == "1"

KINDS = {"solicitation": "Solicitation", "sow": "Statement of work", "specification": "Specification", "amendment": "Amendment", "wage": "Wage determination", "form": "Bid form", "pricing": "Pricing schedule", "drawing": "Drawing", "other": "Other document"}
WHY = {"password": "It is password protected. Save an unlocked copy and attach that.", "too_large_inside": "It unpacks to far more than its size suggests, so it was not opened.", "not_word": "It is not a Word document inside.", "not_excel": "It is not an Excel workbook inside.", "memory": "It needed more memory than allowed.", "unreadable": "The file is damaged or built in a way that can't be read.", "timeout": "It took too long to read."}


def sniff(name, data):
    """('pdf'|'docx'|'xlsx', '') or ('', why not). By content first; the name is only a hint."""
    ext = (re.search(r"\.([a-z0-9]{1,5})$", (name or "").lower()) or [None, ""])[1]
    if data[:1024].lstrip()[:5] == b"%PDF-": return "pdf", ""
    if data[:4] == b"PK\x03\x04":
        if ext == "docm": return "", "Word files with macros are not accepted. Save it as .docx."
        if ext == "xlsm": return "", "Excel files with macros are not accepted. Save it as .xlsx."
        if ext in ("docx", "xlsx"): return ext, ""
        if not ext: return ("xlsx" if b"xl/workbook.xml" in data else "docx"), ""
        return "", {"zip": "ZIP files aren't opened. Attach the documents inside one at a time."}.get(ext, "This kind of file isn't supported. Attach a PDF, Word (.docx) or Excel (.xlsx) file.")
    if data[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1": return "", "This is an older Office format. Save it as .docx, .xlsx or PDF."
    if data[:3] == b"\xff\xd8\xff" or data[:8] == b"\x89PNG\r\n\x1a\n" or data[:4] in (b"II*\x00", b"MM\x00*"): return "", "This is a picture. ConstructBid can't read pictures or scans."
    if data[:4] == b"AC10": return "", "This is a CAD drawing. ConstructBid can't read drawings."
    return "", "This kind of file isn't supported. Attach a PDF, Word (.docx) or Excel (.xlsx) file."


def extract(kind, data):
    if not GATE.acquire(timeout=20): return {"error": "busy", "pages": []}
    try:
        w = os.path.join(os.path.dirname(os.path.abspath(__file__)), "extract_worker.py")
        r = subprocess.run([sys.executable, "-I", w, kind], input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=40, env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}, cwd="/")
        try: return json.loads(r.stdout or b"")
        except ValueError: return {"error": "memory" if r.returncode in (-9, -11, 1) else "timeout" if r.returncode == -24 else "unreadable", "pages": []}
    except subprocess.TimeoutExpired: return {"error": "timeout", "pages": []}
    finally: GATE.release()


def words(t): return len(re.findall(r"[A-Za-z]{2,}", t or ""))


def classify(name, pages):
    n = (name or "").lower().replace("_", " "); t = " ".join(p["text"] for p in pages[:3])[:6000]
    for k, a, b in (("amendment", r"\bamend|\bamd\b|sf[- ]?30", r"AMENDMENT OF SOLICITATION|STANDARD FORM 30"), ("wage", r"wage|davis", r"General Decision Number|WAGE DETERMINATION"), ("pricing", r"price|pricing|bid schedule|clin", r"PRICE SCHEDULE|BID SCHEDULE|SCHEDULE OF PRICES"),
                    ("drawing", r"drawing|\bdwg\b|sheet|plans?\b", r"$^"), ("sow", r"\bsow\b|statement of work|scope of work|\bpws\b", r"STATEMENT OF WORK|SCOPE OF WORK|PERFORMANCE WORK STATEMENT"), ("specification", r"spec", r"SECTION \d{2} \d{2} \d{2}|SPECIFICATIONS"),
                    ("form", r"sf[- ]?(1442|1449|24|33|18)|bid form|offer form", r"STANDARD FORM (1442|1449|24|33|18)|BID BOND"), ("solicitation", r"solicit|\brfp\b|\brfq\b|\bifb\b", r"REQUEST FOR (PROPOSAL|QUOT)|INVITATION FOR BID")):
        if re.search(a, n): return k
        if re.search(b, t, re.I): return k
    return "other"


def coverage(x):
    """Page by page: read, or why not."""
    P = x.get("pages") or []; bad = []
    for p in P:
        w = words(p["text"])
        if p.get("note"): bad.append((p["n"], "could not be read"))
        elif p.get("big") and w < 250: bad.append((p["n"], "looks like a drawing sheet; only its text labels were found"))
        elif w < 12: bad.append((p["n"], "has no readable text (a scan or picture)" if p.get("images") else "is blank or has almost no text"))
    return bad


def status_of(x, bad):
    if x.get("error") or not x.get("pages"): return "not_read"
    real = [b for b in bad if "blank" not in b[1]]
    if len(real) >= len(x["pages"]) or not any(words(p["text"]) >= 12 for p in x["pages"]): return "not_read"
    return "partly_read" if real or x.get("total_pages", 0) > len(x["pages"]) or x.get("images") else "read"


def _norm(t): return re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()


# Requirements that usually live in the documents and not in the notice. Fixed patterns, one label each. Only used on attached files.
MORE = [("allowance", "Money to put in your price", "must", r"\b(?:allowance|placeholder|contingency)s?\b[^.]{0,80}\$\s?\d|\$\s?\d[\d,.]*[^.]{0,40}\ballowance\b"),
        ("intent", "Letter needed before bidding", "must", r"\b(?:letter of intent|intent to bid|notice of intent to (?:bid|propose)|pre[- ]?qualif\w+)\b"),
        ("how_to_send", "How to send it", "must", r"\b(?:e-?mailed?|faxed?|electronic\w*|digital|hard ?cop(?:y|ies)|paper|telephone|hand[- ]deliver\w*)\b[^.]{0,70}\b(?:not be (?:accepted|considered)|not (?:accepted|allowed|permitted|considered)|only|required|must|shall)|\bno (?:e-?mailed|faxed|paper|hard)\b[^.]{0,80}|\bsealed envelope|\b(?:one|two|three|four|\d)\s*\(?\d?\)?\s*(?:original|cop(?:y|ies)|paper)\b[^.]{0,80}|\bsubmitted (?:to|via|through|on|online|electronically|by e-?mail)\b|\bonly allow electronic\b|\bouter envelope\b|\bsingle (?:PDF|e-?mail)\b"),
        ("held", "How long the price holds", "must", r"\b(?:withdraw\w*|irrevocable|firm|valid|good|held?|open to acceptance)\b[^.]{0,90}\b(?:\d{2,3}|thirty|forty|forty-five|sixty|ninety)\b[^.]{0,30}\bdays\b|\b(?:\d{2,3}|sixty|ninety)\b[^.]{0,24}\bdays\b[^.]{0,60}\b(?:withdraw|firm|irrevocable)"),
        ("acknowledge", "Addenda to acknowledge", "must", r"\backnowledg\w*\b[^.]{0,80}\b(?:addend\w+|amendments?)|\b(?:addend\w+|amendments?)\b[^.]{0,80}\backnowledg\w*"),
        ("visit", "Site visit", "must", r"\bsite visit (?:is )?(?:required|mandatory)|\bmandatory (?:pre[- ]?(?:bid|proposal)|site)|\battendance is (?:mandatory|required)|\bno site visits?\b|\bsite visits? may be arranged"),
        ("license", "License or registration", "must", r"\blicen[cs]ed (?:as|to|by|in|with|contractor)|\blicen[cs]e requirements?\b|\bcontractors?'? registration\b|\bregistered (?:in|with|as)\b[^.]{0,60}\b(?:SAM|state|contractor|board)|\bactively registered\b|\bcontractor'?s? licen[cs]e\b|\bworks bond\b|\bcertified by (?:the )?SBA\b|\bVetCert\b|\bapprenticeship\b"),
        ("safety_record", "Safety record", "must", r"\bexperience modification\b|\bEMR\b|\bOSHA (?:records?|300|logs?)\b"),
        ("goals", "Small or local business forms and goals", "must", r"\b(?:MWBE|MBE|WBE|DBE|SBE|HUB|MBE/WBE|targeted small business|minority(?: and women)?[- ]owned|set[- ]aside|small business (?:enterprise|participation|goal))\b[^.]{0,120}\b(?:form|goal|participation|percent|%|required|must|shall|submit|only|information|concerns?|set[- ]aside)\b|\b100% (?:small business|set[- ]aside)"),
        ("season", "When the work can be done", "must", r"\b(?:must|shall|will|is to) be (?:scheduled|completed|performed|done)\b[^.]{0,60}\b(?:months?|summer|winter|within|before|between|no later|days?|weekends?|after hours)\b"),
        ("wages", "Wage rates", "must", r"\b(?:davis[- ]bacon|prevailing (?:rate of )?wages?|wage (?:determination|decision|requirements?))\b"),
        ("warranty", "Warranty", "must", r"\b(?:\d{1,2}|one|two|five|ten|twenty)[- ]?(?:\(\d+\) ?)?(?:years?|months?)\b[^.]{0,40}\b(?:warrant|guarant)|\bwarrant(?:y|ed)\b[^.]{0,60}\b(?:\d{1,2}|one|two|five|ten|twenty)[- ]?(?:\(\d+\) ?)?(?:years?|months?)\b"),
        ("bonding", "Bonds", "must", r"\bbid security\b|\b(?:payment|performance|bid) (?:and \w+ )?bonds?\b|bid guarantee"),
        ("time", "Time allowed", "must", r"\b\d{1,4}\)?\s+(?:consecutive )?(?:calendar|working) days\b|\b(?:less than|within) \d{2,4} (?:calendar )?days\b|\bcompletion:? \d{2,4}\b|\b(?:substantially )?complet\w+ (?:on or )?(?:before|by)\b[^.]{0,60}\d|\bend on\b[^.]{0,30}\d{4}|\b\d{1,4}\)?\s+(?:calendar |working |business )?days\b[^.]{0,50}(?:notice to proceed|\bNTP\b|award)"),
        ("validity", "How long the price holds", "must", r"\b(?:price|offer|quote|bid|proposal)s?\b[^.]{0,50}\b(?:hold|valid|firm|good|remain)\b[^.]{0,40}\bdays\b"),
        ("insurance", "Insurance", "must", r"\b(?:liability|automobile|builder'?s risk|umbrella)\b[^.]{0,80}\binsurance\b|\binsurance\b[^.]{0,80}(?:\$|per occurrence|liability)|workers'? compensation|certificates? of insurance"),
        ("damages", "Liquidated damages", "must", r"liquidated damages[^.]{0,120}\$|\$[\d,.]+[^.]{0,60}(?:per|each) (?:calendar )?day[^.]{0,80}(?:late|delay|liquidated)"),
        ("evaluation", "How offers are judged", "info", r"\b(?:factors?|criteria)\b[^.]{0,120}\b(?:important|equal|weight|descending|order of)|(?:more|less|equally|equal in) important|(?:equal to|than) (?:cost or )?price\b|lowest[- ]priced? technically|\baward\b[^.]{0,60}\b(?:lowest|best|highest)\b|best[- ]value|tradeoff|\bpass/fail\b|\(?\d{1,3} points\)?"),
        ("past_performance", "Past projects asked for", "must", r"\bfour \(4\) previous projects|\breferences\b[^.]{0,60}\b(?:three|four|five|\(?\d\)?)\b|\b\d to \d\b[^.]{0,40}\bprojects\b|\b(?:one|two|three|four|five|six|\d+)\b\)?\s+(?:\w+\s+){0,3}(?:projects?|contracts?|references|jobs)\b[^.]{0,90}\b(?:past|last|previous|within|completed|similar|since|finished|like this)"),
        ("people", "People and qualifications", "must", r"\b(?:superintendent|project manager|foreman|designer|engineer|inspector|safety officer|quality control manager|electrician|technician|installer|welder|personnel)\b[^.]{0,120}\b(?:shall|must|required to)\b[^.]{0,120}\b(?:hold|have|possess|be (?:a )?(?:licensed|certified|registered)|certif|licen[cs]e|years|OSHA)|\b(?:minimum|at least)\b[^.]{0,20}\byears\b[^.]{0,60}experience"),
        ("hours", "Working hours", "must", r"\b[0-2]\d[0-5]\d\s*(?:to|through|until|and|-|\u2013)\s*[0-2]\d[0-5]\d\b(?! ?(?:sq|feet))|(?:duty|working|work|business) hours\b[^.]{0,80}\d|\b(?:nights?|weekends?|federal holidays)\b[^.]{0,60}\b(?:work|only|prohibited|permitted|not)"),
        ("permits", "Permits and approvals", "must", r"\b(?:permits?|licenses?)\b[^.]{0,80}\b(?:obtain|responsib|required|shall|must)|\b(?:obtain|secure)\b[^.]{0,60}\bpermits?\b"),
        ("closeout", "Close-out", "must", r"as[- ]built|record drawings|operation and maintenance manuals?|O&M manuals?|final cleaning|training of (?:government|owner|agency)|guaranteed? for|warrant(?:y|ed|ies)[^.]{0,60}(?:year|month)"),
        ("reporting", "Reports and payroll", "must", r"certified payrolls?|daily reports?|progress (?:schedule|reports?|photographs?)|weekly (?:meetings?|reports?)"),
        ("restrictions", "Materials and security", "must", r"Buy American|Trade Agreements Act|\bBABA\b|background (?:check|investigation)|badg(?:e|ing)|escort|photograph(?:y|s) (?:is|are) (?:not|prohibited)|asbestos|lead[- ]based"),
        ("small_business", "Subcontracting rules", "must", r"limitations? on subcontracting|self[- ]perform|subcontracting plan|perform at least \d+")]


NOISE = re.compile(r"\.{6,}|_{12,}|\(End of (?:clause|provision)\)|^\W*(?:Q\d+[.:]|QUESTION\b|\d+\.\s*QUESTION\b)|^\W*52\.\d{3}-\d+ [A-Z]", re.I)
CLAUSE = re.compile(r"\b(?:FASCSA|WAWF|Buy American statute|solicitation provision|this clause|this provision|contracting officer may|commercial item|VECP|competitive range|subcontracts under this contract|electronic funds|payment request|covered (?:article|defense|telecom)\w*|convict labor|disputes?\b.{0,40}claim|non-Federal entity|mentor|invoices?|progress payments?|Wage and Hour|secondary site|public records act|protest|terminated for default|SAM exclusions|internal number|classification considered|profit, consideration|obtaining bonding|economically disadvantaged individuals)", re.I)
CLAUSE_PAGE = re.compile(r"\b(?:52|852|252|1452)\.\d{3}-\d+\s+[A-Z]{2}|General Decision Number|Wage and Hour|\b2 CFR|Executive Order \d{5}|\(End of (?:clause|provision)\)")
OWN = re.compile(r"\$\s?\d|\b\d{1,3}(?:\.\d+)?\s?(?:%|percent)|\b\d{1,4}\)?\s+(?:calendar |working |business )?days|\bscheduled for\b|\bnot required\b")   # a number of this job's own, inside a standard clause
KEY = {"bonding", "time", "validity", "held", "insurance", "damages", "evaluation", "past_performance", "people", "hours", "permits", "allowance", "intent", "how_to_send", "acknowledge", "visit", "license", "safety_record", "goals", "season", "wages", "warranty", "submission", "forms", "format", "disqualifiers", "amendments", "small_business"}


def running_heads(pages):
    """Lines that repeat on many pages (a project name, a page number) say nothing about the page they are on."""
    from collections import Counter
    c = Counter(); n = len(pages)
    for p in pages:
        for l in {re.sub(r"\d+", "#", " ".join(x.split())) for x in (p["text"] or "").split("\n")[:8] + (p["text"] or "").split("\n")[-4:] if x.strip()}: c[l] += 1
    return {l for l, k in c.items() if n >= 4 and k >= max(3, n * .4)}


def unwrap(text, heads=()):
    """Page text with running heads removed and wrapped lines joined, so a sentence that breaks across lines is one sentence. A line that
    reads as a label, a list item or a heading keeps its own line."""
    out = []
    for l in (text or "").split("\n"):
        l = " ".join(l.split())
        if not l or re.sub(r"\d+", "#", l) in heads: out.append(""); continue
        prev = out[-1] if out else ""
        if prev and not re.search(r"[.:;?!|]$", prev) and not re.match(r"(?:[\u2022\u25d8\u25cf\u25aa*-]|\(?[a-z0-9]{1,3}[.)]\s|[A-Z0-9][A-Z0-9 &/,'-]{6,}$|[A-Z][\w /&'-]{2,40}:\s?|(?:A|Q)\d+\.)", l) and (len(prev) > 45 or l[0].islower()): out[-1] = prev + " " + l
        else: out.append(l)
    return "\n".join(x for x in out if x)


def more(t):
    """[(cat, label, level, sentence)] from the patterns above."""
    from app import propgen as G
    out = []
    for s in G._sentences(t):
        s = " ".join(s.split())
        if not 20 <= len(s) <= 700: continue
        for cat, lab, lv, pat in MORE:
            if re.search(pat, s, re.I):
                if len(s) > 330:                                                           # a run of short lines: keep the part that matched
                    m = re.search(pat, s, re.I); a = max(0, m.start() - 110); b = min(len(s), m.end() + 170); s2 = s[a:b]; s = s2[s2.find(" ") + 1 if a else 0:s2.rfind(" ") if b < len(s) else len(s2)]
                out.append((cat, lab, "required" if lv == "must" and G.MUST.search(s) else "confirm", s)); break
    return out


def findings(x, o, notice):
    """Possible requirements, each with its page and words, and whether the notice text already says it. key: the kind a bidder prices,
    schedules or can be thrown out over; those come first, and the rest is kept apart as other wording."""
    from app import propgen as G
    out = []; nt = _norm(notice); seen = set(); badp = {n for n, w in coverage(x) if "blank" not in w}; heads = running_heads(x.get("pages") or []); per = {}
    def add(cat, label, text, level, q, page, key):
        k = _norm(q)[:110]
        if not k or k in seen or NOISE.search(q) or q.rstrip().endswith("?"): return
        if any(w in k or k in w for w in per.get(page, ())): return
        seen.add(k); per.setdefault(page, []).append(k); out.append({"cat": cat, "label": label, "text": text, "level": level, "quote": q[:500], "page": page, "new": k[:90] not in nt, "from_drawing": page in badp, "key": key and not CLAUSE.search(q)})
    for p in x.get("pages") or []:
        raw = p["text"]
        if words(raw) < 12 or len(re.findall(r"\.{6,}", raw)) > 8: continue                # nothing to read, or a contents page
        std = len(CLAUSE_PAGE.findall(raw)) > 0; t = unwrap(raw, heads); lines = [l for l in t.split("\n") if l]
        for l in lines:
            for cat, lab, lv, q in more(l): add(cat, lab, lab + ".", lv, q, p["n"], cat in KEY and (not std or bool(OWN.search(q))))
        for i in G.requirement_items({"title": o.get("title"), "naics": o.get("naics")}, {}, {}, t)["items"]:
            q = i.get("quote") or ""
            if i["source"] == "missing" or not q or i["cat"] in ("format", "signatures", "attachments", "deadline", "questions", "site_visit") and not i["id"].startswith("duty_"): continue
            if len(q) > 420 and "|" not in q: continue                                     # a whole page run together tells nobody anything
            add(i["cat"], i["cat_label"], i["text"], i["level"], q, p["n"], i["cat"] in KEY and (not std or bool(OWN.search(q))))
    out.sort(key=lambda f: (not f["key"], f["page"] or 0)); keyed = [f for f in out if f["key"]]
    return (keyed[:220] + [f for f in out if not f["key"]][:max(30, 250 - len(keyed))])[:250]


LAB = [("questions", r"\b(?:questions?|RFIs?|inquir(?:y|ies)|clarifications?|request\w* for information)\b(?! and answers)"), ("pre_bid", r"\bpre[- ]?(?:bid|proposal|quote)\b"), ("site_visit", r"\bsite[- ]?(?:visit|walk|meeting)|\bwalk[- ]?through"),
       ("bid_deadline", r"\b(?:bids?|proposals?|offers?|quotes?|quotations?|submittals?|submissions?|IFB|RFP|ITB)\b[^.]{0,60}\b(?:due|deadline|received|submission|accepted|close|no later|until|submittals? due|by:?$)|\bdue date\b|\b(?:closing|bid opening|opening) (?:date|time)|\bbid opening\b|\bdeadline\b|\bopening date\b|\bconstruction deadline\b|\bbids? will be received by\b")]
NOTDUE = re.compile(r"\b(?:award|issue[sd]?|dated|effective|notice to proceed|NTP|responses? to|answers? (?:to|sent)|addend\w+ (?:issu|sent)|contract execution|presentations?|interviews?|finalists?|expires?|begin construction|anticipated|estimated)\b", re.I)


def labelled_dates(text, state):
    """Dates in schedules and cover pages, where the label and the date sit on neighbouring lines and no sentence joins them."""
    from app import events as E
    L = [" ".join(l.split()) for l in (text or "").split("\n")]; L = [l for l in L if l]; out = []
    for i, l in enumerate(L):
        for m in re.finditer(E.DPAT, l, re.I):
            d = E.p_date(m.group(0))
            if not d: continue
            here = l[:m.start()]; after = l[m.end():]; kind = quote = ""
            for near in (here, l, " ".join(L[max(0, i - 1):i]) + " " + here, " ".join(L[max(0, i - 3):i]) + " " + here):
                hits = [(max(x.start() for x in re.finditer(p, near, re.I)), k) for k, p in LAB if re.search(p, near, re.I)]
                if not hits: continue
                nd = [x.end() for x in re.finditer(E.DPAT, near[:len(near) - len(here)] if near.endswith(here) and near != here else "", re.I)]
                hits = [h for h in hits if not nd or h[0] >= nd[-1]] or ([] if nd else hits)          # another date in between owns the label
                if not hits: continue
                kind = max(hits)[1]; quote = (near if near.endswith(here) and near != here else here) + l[m.start():]
                if any(k in ("pre_bid", "site_visit") for _, k in hits) and kind == "bid_deadline": kind = next(k for _, k in hits if k in ("pre_bid", "site_visit"))
                if any(k == "questions" for _, k in hits) and kind == "bid_deadline": kind = "questions"
                if NOTDUE.search(near[-90:]) or NOTDUE.search(after[:40]): kind = ""
                break
            if not kind: continue
            T = lambda z: next((t for t in re.finditer(E.TPAT, z, re.I)), None)
            t = T(after[:70]); t = t if t else None
            if not t: nx = (L[i + 1] if i + 1 < len(L) else ""); t = T(nx[:48]) if not re.search(E.DPAT, nx[:48], re.I) and (re.match(r"(?:time|at|by|\d)", nx, re.I) or not nx[:1].isupper()) else None
            if not t: ts = list(re.finditer(E.TPAT, here[-60:], re.I)); t = ts[-1] if ts else None
            if not t and i and re.match(r"\s*(?:time|date)\b", L[i - 1], re.I): t = T(L[i - 1])
            hm, note = E.p_time(t.group(0)) if t else ("", ""); z = re.search(E.ZPAT, after[:90], re.I); tz, zs = E.p_zone(z.group(0) if z else "", state) if t else ("", "")
            ctx = quote + " " + (L[i + 1] if i + 1 < len(L) else "")
            out.append(E.make(kind, d, hm, tz, note=note, zstat=zs, mandatory=E._mandatory(ctx) if kind in ("pre_bid", "site_visit") else None, quote=quote[-400:], key="l"))
    return out


def dates(x, o):
    from app import events as E
    out, seen = [], set()
    heads = running_heads(x.get("pages") or [])
    for p in x.get("pages") or []:
        st = o.get("pop_state") or ""; t = unwrap(p["text"], heads)
        for e in E.from_text(p["text"], st, offers=True) + E.from_text(t, st, offers=True) + labelled_dates(p["text"], st):
            k = (e["kind"], e["date"], e["time"])
            if k in seen or (not e["time"] and any((a, b) == k[:2] for a, b, _ in seen)): continue
            old = next((i for i, z in enumerate(out) if (z["kind"], z["date"]) == k[:2] and not z["time"]), None)      # the same day, now with its time
            seen.add(k); new = {**e, "source": "attachment", "page": p["n"]}
            if old is not None and e["time"]: out[old] = new
            else: out.append(new)
    return out[:60]


FACTS = [("page_limit", "Page limit", r"(?:not (?:to )?exceed|no more than|maximum of|limited to|limit(?:ed)? (?:of|to))\s+(?:\w+\s*\()?(\d{1,3})\)?\s*(?:single[- ]sided |double[- ]spaced )?pages", " pages"),
         ("bid_bond", "Bid guarantee", r"(?:bid (?:bond|guarantee|security)[^.]{0,80}?|)(\d{1,3})\s*(?:%|percent)[^.]{0,40}(?:bid (?:price|amount|bond|guarantee)|offer(?:ed)? price)", " percent"),
         ("pop", "Period of performance", r"(?:period of performance|completion|complete[^.]{0,40}|performance time)[^.]{0,60}?\b(\d{2,4})\)?\s*(?:calendar |working )?days", " days"),
         ("font", "Font size", r"\b(\d{1,2})[- ]?(?:point|pt)\b", "-point"), ("validity", "Offer validity", r"(?:valid|firm|acceptance period|remain open)[^.]{0,50}?\b(\d{2,3})\)?\s*(?:calendar )?days", " days"),
         ("projects", "Past projects asked for", r"\((\d)\)\s*(?:similar|comparable|relevant|recent)?\s*(?:projects|contracts|references)", " projects")]


def _facts(t):
    out = {}
    for k, lab, pat, unit in FACTS:
        ms = {}
        for m in re.finditer(pat, t or "", re.I):
            a = max(t.rfind(".", 0, m.start()), t.rfind("\n", 0, m.start())) + 1; b = t.find(".", m.end()); ms.setdefault(int(m.group(1)), re.sub(r"\s+", " ", t[a:b + 1 if b > 0 else m.end() + 80]).strip()[:400])
        if ms: out[k] = ms
    return out


def conflicts(x, o, notice, evs, keep=()):
    """Where the document and the notice give different answers. Each waits for the contractor to say which is right."""
    from app import events as E
    out = []; old = {c["id"]: c for c in keep or []}; bad = {n for n, w in coverage(x) if "blank" not in w}
    def add(kind, label, notice_says, doc_says, page, quote, nq=""):
        i = hashlib.sha256(f"{kind}|{_norm(notice_says)}|{_norm(doc_says)}".encode()).hexdigest()[:10]
        if any(c["id"] == i for c in out): return
        c = {"id": i, "kind": kind, "label": label, "notice": notice_says, "document": doc_says, "page": page, "quote": quote[:400], "notice_quote": nq[:400], "decision": "", "note": ""}
        if i in old: c.update({k: old[i].get(k) for k in ("decision", "note", "decided_at", "decided_by")})
        out.append(c)
    say = lambda e: date.fromisoformat(e["date"]).strftime("%a, %b %-d, %Y") + (f" at {e['when']}" if e["when"] else "")
    dl = E.deadline(o); N = {}
    if dl: N["bid_deadline"] = [dl]
    for e in E.from_text(notice or "", o.get("pop_state") or ""): N.setdefault(e["kind"], []).append(e)
    for e in evs:
        mine = N.get(e["kind"]) or []
        if not mine or e["cancelled"]: continue
        same = [m for m in mine if m["date"] == e["date"] and (not m["time"] or not e["time"] or m["time"] == e["time"] or (m["utc"] and m["utc"] == e["utc"]))]
        if not same: add(e["kind"], e["label"], say(mine[0]), say(e), e["page"], e["quote"], mine[0].get("quote") or "")
    nf = _facts(notice)
    for p in x.get("pages") or []:
        if p["n"] in bad: continue
        for k, vals in _facts(p["text"]).items():
            if k not in nf: continue
            lab, unit = next((l, u) for kk, l, _, u in FACTS if kk == k)
            for v, q in vals.items():
                if v not in nf[k]: n0 = next(iter(nf[k])); add(k, lab, f"{n0}{unit}", f"{v}{unit}", p["n"], q, nf[k][n0])
    ams = {int(m) for m in re.findall(r"\bamendment\s*(?:no\.?\s*)?0*(\d{1,3})\b", " ".join(p["text"] for p in x.get("pages") or [])[:40000], re.I) if 0 < int(m) < 200}; nams = {int(m) for m in re.findall(r"\bamendment\s*(?:no\.?\s*)?0*(\d{1,3})\b", notice or "", re.I)}
    if nams and ams - nams and max(ams) > max(nams): add("amendment", "Latest amendment", f"Amendment {max(nams):04d}", f"Amendment {max(ams):04d}", next((p["n"] for p in x["pages"] if re.search(rf"amendment\s*(?:no\.?\s*)?0*{max(ams)}\b", p["text"], re.I)), None), "The document names a later amendment than the notice text ConstructBid has.")
    return out[:40]


PRICE_HEAD = {"clin": r"^(clin|item( ?(no|number|#))?\.?|line( item)?|no\.?|bid item)$", "description": r"descript|supplies|services|scope|work item", "qty": r"^(est(imated)?\.? )?(qty|quantity)", "unit": r"^(unit|u/?m|uom|unit of (issue|measure))$", "unit_price": r"unit (price|cost)", "amount": r"^(total|extended|amount|price|total (price|amount))"}


def price_rows(x):
    """Bid schedule lines from an Excel sheet: item, description, quantity and unit exactly as written. Prices already typed in are not taken."""
    out = []
    for p in x.get("pages") or []:
        cols = None
        for g in p.get("grid") or []:
            h = {k: next((c for c, v in g.items() if re.search(pat, v.strip(), re.I)), None) for k, pat in PRICE_HEAD.items()}
            if h["description"] and (h["qty"] or h["unit"]) and (h["unit_price"] or h["amount"]): cols = h; continue
            if not cols: continue
            d = (g.get(cols["description"]) or "").strip(); q = (g.get(cols["qty"]) or "").replace(",", "") if cols["qty"] else ""; it = (g.get(cols["clin"]) or "").strip() if cols["clin"] else ""
            if not d or re.match(r"(sub)?-?total\b|grand total", d, re.I) or not (it or q): continue
            if q and not re.fullmatch(r"\d+(\.\d+)?", q): q = ""
            out.append({"clin": it[:20], "description": d[:400], "qty": re.sub(r"\.0+$", "", q), "unit": (g.get(cols["unit"]) or "")[:12] if cols["unit"] else "", "sheet": p.get("head") or str(p["n"])})
    return out[:200]


def analyze(name, kind, data, o, notice, keep=()):
    x = extract(kind, data); bad = coverage(x); st = status_of(x, bad); dk = classify(name, x.get("pages") or [])
    if st != "not_read" and dk == "other" and x["pages"] and sum(p.get("big") for p in x["pages"]) > len(x["pages"]) / 2: dk = "drawing"
    if dk == "drawing" and st == "read": st = "partly_read"
    PR_ = price_rows(x) if kind == "xlsx" else []
    if PR_ and dk == "other": dk = "pricing"
    ref = "page" if x.get("paged") else "sheet" if x.get("sheets") else "part"; F = findings(x, o, notice) if st != "not_read" else []; E_ = dates(x, o) if st != "not_read" else []
    why = WHY.get(x.get("error") or "", "") or ("No page has readable text. It is probably a scan. ConstructBid can't read scans, so read it yourself." if st == "not_read" else "")
    total = x.get("total_pages") or len(x.get("pages") or [])
    notes = []
    if total > len(x.get("pages") or []) and x.get("pages"): notes.append(f"Only the first {len(x['pages'])} of {total} pages were read.")
    if x.get("images"): notes.append(f"{x['images']} picture{'s' if x['images'] != 1 else ''} in the {'Excel' if kind == 'xlsx' else 'Word'} file {'were' if x['images'] != 1 else 'was'} not read.")
    if x.get("macros"): notes.append("The file contains macros. They were not run.")
    if dk == "drawing": notes.append("Drawings need a person. Only printed text was found, not dimensions, details or notes in the artwork.")
    if dk == "wage": notes.append("Rates in wage determinations are not checked against your price.")
    if x.get("hidden"): notes.append(f"Hidden sheet{'s' if len(x['hidden']) != 1 else ''} also read: {', '.join(x['hidden'][:5])}.")
    if x.get("uncalculated"): notes.append(f"{x['uncalculated']} formula cell{'s have' if x['uncalculated'] != 1 else ' has'} no saved value and could not be read.")
    if PR_: notes.append(f"{len(PR_)} price line{'s' if len(PR_) != 1 else ''} found. You can copy the item numbers, descriptions and quantities into your proposal's price schedule. Prices are never filled in, and you still complete the agency's own file.")
    if not x.get("paged") and not x.get("sheets") and x.get("pages"): notes.append("Word files don't store page numbers, so references are to parts of the document, split at headings.")
    unread = [{"n": n, "why": w} for n, w in bad if "blank" not in w]
    return {"kind": dk, "status": st, "pages": [{k: p[k] for k in ("n", "text") } | ({"head": p["head"]} if p.get("head") else {}) for p in x.get("pages") or []], "findings": F, "events": E_, "conflicts": conflicts(x, o, notice, E_, keep) if st != "not_read" else [],
            "detail": {"ref": ref, "total": total, "read": len(x.get("pages") or []) - len(bad), "blank": len(bad) - len(unread), "unread": unread[:200], "why": why, "notes": notes, "busy": x.get("error") == "busy", **({"price_lines": PR_} if PR_ else {})}}
