"""A bid checklist built from the contract itself: its dates, requirements found in the notice text, the set-aside,
bonding, attachments and the AI notes whose quotes were found in the text. Every item says where it came from.
Nothing is invented: when the notice says nothing about something, the item says to check it, not what it is."""
from datetime import date

CAT_ITEMS = {   # AI requirement categories worth a checklist line, when their quote is in the notice text
    "submission_instructions": "How to submit", "insurance": "Insurance", "wage_determination": "Wage rates",
    "past_performance": "Past performance", "registration_deadline": "Registration", "evaluation_criteria": "How bids are judged",
}

def _d(s):
    try: return date.fromisoformat(str(s)[:10]).strftime("%b %-d")
    except Exception: return ""

def build(o, cd, rec, pub=None, today=None):
    today = today or date.today()
    a = (rec or {}).get("assess") or {}
    checks = a.get("checks") or []
    items = []
    def add(text, source, due=None, quote="", key=None):
        k = key or text[:60]
        kind = ("required" if source in ("notice_text", "verified") and k in ("read", "site", "questions", "distance", "setaside", "license", "clearance", "submit", "bonding", "naics") or k.startswith("ai:")
                else "verify" if source in ("missing",) or k in ("sam",) else "recommended")
        if k == "bonding" and source == "calculated": kind = "verify"
        items.append({"text": text, "done": False, "state": "open", "kind": kind, "source": source, **({"due": due} if due else {}), **({"quote": quote[:240]} if quote else {}), "key": k})

    att = a.get("attachments") or {}
    if att.get("listed"):
        add(f"Read the solicitation and all {att['listed']} attachment{'s' if att['listed'] != 1 else ''} on SAM.gov", "verified", key="read")
    elif any(c["dim"] == "info" and "statement of work" in c["text"] for c in checks):
        add("Read the solicitation, and get the statement of work and drawings it refers to (they aren't attached here)", "notice_text", key="read")
    else:
        add("Read the full solicitation on SAM.gov", "verified", key="read")

    for d in a.get("dates") or []:
        if d["kind"] == "questions":
            if d["passed"]: add(f"The questions deadline was {_d(d['date'])}. Ask the contracting officer whether late questions are accepted", "notice_text", quote=d.get("quote", ""), key="questions")
            else: add(f"Send questions to the contracting officer by {_d(d['date'])}", "notice_text", due=d["date"], quote=d.get("quote", ""), key="questions")
        elif d["kind"] == "site_visit":
            if d["passed"]:
                add(f"The {'mandatory ' if d.get('mandatory') else ''}site visit was {_d(d['date'])}. " + ("You can't bid without having attended; confirm with the contracting officer" if d.get("mandatory") else "Check whether a recording, sign-in sheet or Q&A was posted"), "notice_text", quote=d.get("quote", ""), key="site")
            else: add(f"{'Attend the mandatory' if d.get('mandatory') else 'Attend the'} site visit on {_d(d['date'])} (register in advance if the notice says so)", "notice_text", due=d["date"], quote=d.get("quote", ""), key="site")

    for c in checks:
        t = c["text"]
        if c["dim"] == "location" and t.startswith("Eligibility unconfirmed"):
            miles = t.split("within ")[1].split(",")[0].split(". ")[0] if "within " in t else ""
            add(f"Confirm your place of business is within {miles} and include its address if the notice asks", "notice_text", quote=c.get("quote", ""), key="distance")
        elif c["dim"] == "eligibility" and c["status"] in ("check", "blocker") and "set-aside" in t.lower():
            add(f"Confirm you are small under the size standard for NAICS {o.get('naics') or 'this notice'}" if "Small business" in t else "Confirm you hold the set-aside certification and it shows in SAM.gov", c["source"], key="setaside")
        elif c["dim"] == "eligibility" and c["status"] in ("check",) and ("license" in t.lower() or "clearance" in t.lower()):
            add(t.replace(". Confirm you meet it.", "") + ": confirm you meet it before pricing", "notice_text", quote=c.get("quote", ""), key="license" if "license" in t.lower() else "clearance")
        elif c["dim"] == "info" and ("typo" in t or "NAICS" in t) and c["status"] == "check":
            add("Ask the contracting officer which NAICS code applies (the notice text and SAM.gov differ)", "notice_text", quote=c.get("quote", ""), key="naics")
        elif c["dim"] == "size" and c["source"] == "notice_text":
            add("Get a surety letter showing the bonding capacity the notice requires" if c["status"] != "blocker" else "Bonding: the notice's minimum is above your profile's capacity. Talk to your surety before going further", "notice_text", quote=c.get("quote", ""), key="bonding")
    if not any(i["key"] == "bonding" for i in items):
        add("Ask your surety about a bid bond and performance and payment bonds (the notice doesn't publish a value)" if ((rec or {}).get("value") or {}).get("kind") == "unknown" else "Confirm bid, performance and payment bond needs with your surety", "calculated", key="bonding")
    if not any(i["key"] == "setaside" for i in items):
        add("Confirm your SAM.gov registration is active and your size and certifications are current", "calculated", key="sam")

    for r_ in (a.get("ai_claims") or []):
        cat = r_.get("category")
        if r_.get("verified") and cat in CAT_ITEMS and not any(i["key"] == "ai:" + cat for i in items):
            add(f"{CAT_ITEMS[cat]}: {r_.get('text','').rstrip('.')}", "ai", quote=r_.get("quote", ""), key="ai:" + cat)

    add("Collect subcontractor and supplier quotes", "calculated", key="quotes")
    add("Build and review your price", "calculated", key="price")
    due = o.get("due_date")
    raw = o.get("deadline_raw") or o.get("response_deadline_raw") or ""
    tm = raw[11:16] if len(raw) >= 16 and raw[10] == "T" else ""
    if due: add(f"Submit by {_d(due)}{(' at ' + tm + ' (time zone as on the notice)') if tm else ''} and keep the confirmation", "verified", due=due[:10], key="submit")
    else: add("Submit before the deadline (no deadline is published; check the notice) and keep the confirmation", "missing", key="submit")
    items.sort(key=lambda i: (0 if i["key"] == "read" else 2 if i["key"] == "submit" else 1, i.get("due") or "9999"))
    return items

def merge(saved, fresh):
    """Saved items keep their ticks, notes and order. Items found since (new key) are offered as suggestions, and an
    item whose wording or date changed in the notice (an amendment) is offered as a change, never applied silently."""
    have = {i.get("key") or i.get("text", "")[:60] for i in saved} | {i.get("text", "")[:60] for i in saved}
    by_key = {i.get("key"): i for i in saved if i.get("key")}
    out = []
    for i in fresh:
        old = by_key.get(i["key"])
        if old is None and i["key"] not in have: out.append(i); continue
        if old is not None and not old.get("custom") and (old.get("due") != i.get("due") or (old.get("text") != i.get("text") and i["key"] not in ("read",))):
            if old.get("due") != i.get("due") or old.get("text") != i.get("text"):
                out.append({**i, "changed": True, "was": {"text": old.get("text"), "due": old.get("due")}})
    return out
