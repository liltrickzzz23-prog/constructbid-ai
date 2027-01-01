"""Everything the buyer has issued for one opportunity, compared: the notice, the original solicitation, attachments and amendments.

Shows what each one says about the same thing, where, and when it was issued. It never decides which controls: a later date is shown,
not trusted. The contractor chooses, and a new document with a different answer opens the question again. Fixed rules, no AI."""
import re, hashlib
from datetime import date
from app import attach as AT, events as E

PART = {"bid_deadline": ("Offer due", ["package"]), "site_visit": ("Site visit", ["understanding"]), "questions": ("Questions due", []), "pop": ("Time to finish the work", ["schedule"]), "page_limit": ("Page limit", ["technical"]),
        "bid_bond": ("Bid guarantee", ["package"]), "font": ("Font size", ["technical"]), "validity": ("How long the offer stays valid", ["cover"]), "projects": ("Past projects asked for", ["past_performance"]),
        "warranty": ("Warranty", ["technical"]), "finish_by": ("Finish date", ["schedule"]), "damages": ("Late-completion charge", ["schedule", "pricing"]), "offer_to": ("Where offers go", ["package"])}
UNIT = {k: u for k, _, _, u in AT.FACTS}
CHANGE = re.compile(r"\b(?:is|are|has been|have been|shall be)?\s*(?:hereby )?(?:extended|changed|revised|deleted|removed|replaced|added|amended|modified|superseded|rescinded)\b|\b(?:delete|replace|add|change|revise|remove|omit|insert|substitute)\b[^.]{3,}|\bin lieu of\b|\bnow reads?\b|\bshall now\b|\bno longer\b", re.I)
AREA = [("schedule", r"\b(?:calendar )?days\b|period of performance|completion|notice to proceed|schedule"), ("pricing", r"\bprice|\bCLIN|bid (?:form|schedule|item)|alternate|allowance|unit cost"), ("package", r"\bform\b|SF[- ]?\d+|bond|submi(?:t|ssion)|due date|bid (?:opening|date)|deadline|envelope|email"),
        ("past_performance", r"past performance|similar projects|references"), ("staffing", r"superintendent|project manager|personnel|licen[cs]e"), ("safety", r"safety|asbestos|lead\b"), ("technical", r"specification|section \d|drawing|sheet [A-Z]|install|material|roof|door|unit|electrical|mechanical|scope")]
MON = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"


def number_of(name, pages):
    """(kind word, number) when the document says it is an amendment or addendum."""
    head = " ".join((p.get("text") or "") for p in (pages or [])[:2])[:3000]
    for t in ((name or "").replace("_", " "), head):
        m = re.search(r"\b(amendment|addend(?:um|a)|amd\.?|modification)\s*(?:of solicitation[^0-9]{0,120}?)?(?:no\.?|number|#|:)?\s*[:#-]?\s*0*(\d{1,3})\b", t, re.I) or re.search(r"\b(add(?:end)?um)[ -]*(\d{1,2})\b", t, re.I)
        if m and int(m.group(2)) < 100: return ("Amendment" if m.group(1).lower().startswith(("am", "mod")) else "Addendum"), int(m.group(2))
    return None


def issued(pages):
    """The issue date printed near the top, as (iso, quoted words). Blank when it isn't stated; never guessed."""
    head = " ".join((p.get("text") or "") for p in (pages or [])[:2])[:5000]; head = re.sub(r"\s+", " ", head)
    for pat in (r"(?:date (?:of )?issued?|issue date|issued(?: on)?|effective date|addendum date|posted)\s*[:.]?\s*(?:\(?[a-z]+\)?,?\s+)?((?:%s\s+\d{1,2},?\s+\d{4})|(?:\d{1,2}/\d{1,2}/\d{2,4})|(?:\d{4}-\d\d-\d\d))" % MON, r"\bdate\s*[:.]\s*(?:[a-z]+,\s+)?((?:%s\s+\d{1,2},?\s+\d{4})|(?:\d{1,2}/\d{1,2}/\d{2,4}))" % MON):
        m = re.search(pat, head, re.I)
        if m:
            d = E.p_date(m.group(1)); d = d.isoformat() if hasattr(d, "isoformat") else d
            if d: return str(d)[:10], m.group(0)[:120]
    return "", ""


def _facts(pages, state, bad):
    """{topic: {value: (page, quote)}}"""
    out = {}
    def put(k, v, n, q): out.setdefault(k, {}).setdefault(v, (n, " ".join((q or "").split())[:400]))
    for p in pages or []:
        t = p.get("text") or ""
        if p.get("n") in bad: continue
        for e in (AT.dates({"pages": [p]}, {"pop_state": state}) if p.get("n") is not None else E.from_text(t, state, offers=True)):
            if e["kind"] in ("bid_deadline", "site_visit", "questions") and not e.get("cancelled"): put(e["kind"], date.fromisoformat(e["date"]).strftime("%a, %b %-d, %Y") + (f" at {e['when']}" if e.get("when") else ""), p.get("n"), e.get("quote"))
        for k, vals in AT._facts(t).items():
            for v, q in vals.items(): put(k, f"{v}{UNIT.get(k, '')}", p.get("n"), q)
        for m in re.finditer(r"\b(?:(?:substantial |final )?completion(?: date)?|complet\w+ (?:by|before|no later than))\b[^.]{0,70}?(" + E.DPAT + ")", " ".join(t.split()), re.I):
            d = E.p_date(m.group(1))
            if d and not re.search(r"\b(?:start|begin|within|award|questions?|bid|phase|rooms?|walk|visit)\b", m.group(0), re.I): put("finish_by", d.strftime("%a, %b %-d, %Y"), p.get("n"), m.group(0))
        for m in re.finditer(r"[^.\n]*\b(\d{1,2})[- ]?year[^.\n]{0,40}warrant[^.\n]*", t, re.I): put("warranty", f"{int(m.group(1))} years", p.get("n"), m.group(0))
        for m in re.finditer(r"[^.\n]*liquidated damages[^.\n]{0,160}?\$\s?([\d,]+(?:\.\d\d)?)[^.\n]*|[^.\n]*\$\s?([\d,]+(?:\.\d\d)?)[^.\n]{0,60}(?:per|each) (?:calendar )?day[^.\n]*liquidated[^.\n]*", t, re.I): put("damages", "$" + (m.group(1) or m.group(2)).rstrip(",") + " a day", p.get("n"), m.group(0))
        for m in re.finditer(r"[^.\n]*\b(?:submit|deliver|email|send)\w*\b[^.\n]{0,90}?\b([\w.+-]+@[\w-]+(?:\.[\w-]+)+)[^\n]{0,60}", t, re.I):
            if re.search(r"offer|bid|proposal|quot", m.group(0), re.I) and not re.search(r"question|inquir|rfi", m.group(0), re.I): put("offer_to", m.group(1).lower().rstrip("."), p.get("n"), m.group(0))
    return out


# In the addendum itself (not its attached forms and drawings) a sentence that puts something on the bidder is part of what it changes, even with no "revised" in it
ADDS = re.compile(r"\b(?:shall|must|will pay|agree that|can ?not be|(?:is|are) (?:not )?to be|(?:is|are|will be) (?:not )?required|included (?:in|with) this (?:addendum|amendment))\b|\$\s?\d", re.I)
OURS = re.compile(r"\b(?:scope clarifications?|addend\w+|amendments?|clarif\w+|revis\w+|changes?)\b", re.I)
FORM_PAGE = re.compile(r"KNOW ALL (?:PERSONS|MEN)|To Be Executed By|_{8,}[\s\S]*_{8,}[\s\S]*_{8,}|NOTICE OF EXEMPTION|CERTIFICATION\b", re.I)


def statements(pages, bad=()):
    """What an amendment says it changes, sentence by sentence, with the part of a proposal it may touch."""
    from app import propgen as G
    out, seen = [], set(); own = True
    for p in pages or []:
        t = re.sub(r"(?<![.:;|])\n(?=[a-z(])", " ", p.get("text") or "")
        if FORM_PAGE.search(t) or (len(out) and p.get("n") and p["n"] > 3 and not OURS.search(t[:400])): own = False
        for s in G._sentences(t):
            s = " ".join(s.split())
            if not 20 <= len(s) <= 600 or not (CHANGE.search(s) or own and ADDS.search(s)) or re.search(r"except as (?:provided|noted) (?:herein|above)|remain unchanged|all other terms|if by virtue of this amendment|must acknowledge receipt|may be (?:changed|modified)|hour and date specified", s, re.I): continue
            k = AT._norm(s)[:120]
            if k in seen: continue
            seen.add(k); out.append({"page": p.get("n"), "quote": s[:500], "part": next((a for a, pat in AREA if re.search(pat, s, re.I)), "")})
            if len(out) >= 60: return out
    return out


def _nozone(v): return re.sub(r",? ?(?:time zone not stated|eastern|central|mountain|pacific|alaska|hawaii|local)\b(?: time)?", "", v or "", flags=re.I).strip()


def compare(docs, notice="", o=None, decided=None):
    """docs: [{id, name, kind, pages, reviewed_at, added}]. Returns the documents in order, the topics on which they differ, and what each
    amendment says it changes. decided: {topic id: {"doc", "value", "at", "by"}} from the contractor."""
    o = o or {}; decided = decided or {}; D = []
    if notice: D.append({"id": "notice", "name": "The notice ConstructBid has", "label": "Notice", "num": -1, "issued": str(o.get("sam_posted_date") or "")[:10], "issued_quote": "", "reviewed": True, "facts": _facts([{"n": None, "text": notice}], o.get("pop_state") or "", ()), "changes": [], "amendment": False})
    for d in docs or []:
        x = {"pages": d.get("pages") or []}; bad = {n for n, w in AT.coverage(x) if "blank" not in w}; nk = number_of(d.get("name"), x["pages"]); am = d.get("kind") == "amendment" or bool(nk); iso, q = issued(x["pages"])
        D.append({"id": d["id"], "name": d.get("name") or "Document", "label": f"{nk[0]} {nk[1]}" if nk else ("Amendment" if am else AT.KINDS.get(d.get("kind"), "Document")), "num": nk[1] if nk else (0 if not am else 50), "issued": iso, "issued_quote": q,
                  "reviewed": bool(d.get("reviewed_at")), "facts": _facts(x["pages"], o.get("pop_state") or "", bad), "changes": statements(x["pages"], bad) if am else [], "amendment": am})
    D.sort(key=lambda d: (d["num"], d["issued"] or "9999", d["name"])); T = []
    from app import events
    dl = events.deadline(o) if o.get("due_date") else None
    for k, (lab, parts) in PART.items():
        says = []
        for d in D:
            for v, (pg, qt) in (d["facts"].get(k) or {}).items(): says.append({"doc": d["id"], "label": d["label"], "name": d["name"], "issued": d["issued"], "reviewed": d["reviewed"], "value": v, "page": pg, "quote": qt})
            if d["id"] == "notice" and k == "bid_deadline" and dl and k not in d["facts"]: says.append({"doc": "notice", "label": "Notice", "name": d["name"], "issued": d["issued"], "reviewed": True, "value": date.fromisoformat(dl["date"]).strftime("%a, %b %-d, %Y") + (f" at {dl['when']}" if dl.get("when") else ""), "page": None, "quote": "The deadline on the notice"})
        # the same date and time, once with its time zone and once without, is one answer and not a disagreement
        bare = {_nozone(s["value"]) for s in says if "time zone not stated" in s["value"]}
        vals = {re.sub(r"\W+", "", (_nozone(s["value"]) if _nozone(s["value"]) in bare else s["value"]).lower()) for s in says}
        if len(vals) < 2 or len({s["doc"] for s in says}) < 2: continue
        i = hashlib.sha256((k + "|" + "|".join(sorted(vals))).encode()).hexdigest()[:10]; c = decided.get(i)
        if c and not any(s["doc"] == c.get("doc") and s["value"] == c.get("value") for s in says): c = None
        last = next((s for s in reversed(says) if s["issued"]), None)
        T.append({"id": i, "topic": k, "label": lab, "parts": parts, "says": says, "decided": c, "latest": {"label": last["label"], "issued": last["issued"], "value": last["value"]} if last and last["doc"] != "notice" else None})
    nums = sorted(d["num"] for d in D if d["amendment"] and 0 < d["num"] < 50); gaps = [n for n in range(1, (nums[-1] if nums else 0)) if n not in nums]
    return {"docs": [{k: d[k] for k in ("id", "name", "label", "issued", "issued_quote", "reviewed", "amendment", "changes")} for d in D], "topics": T, "open": sum(1 for t in T if not t["decided"]), "unread_amendments": [d["name"] for d in D if d["amendment"] and not d["reviewed"]], "missing_numbers": gaps}


def controls(cmp):
    """{topic: chosen value}: what the contractor said controls, for checking the proposal against."""
    return {t["topic"]: {"value": t["decided"]["value"], "label": next((s["label"] for s in t["says"] if s["doc"] == t["decided"]["doc"]), ""), "others": sorted({s["value"] for s in t["says"]} - {t["decided"]["value"]})} for t in cmp["topics"] if t["decided"]}
