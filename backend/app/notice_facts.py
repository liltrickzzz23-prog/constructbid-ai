"""The size of the job, when the notice's own text states it. SAM.gov has no field for it, so without this the product said "Not published" about a
notice that reads "The magnitude of this project is between $1,000,000 and $5,000,000". Fixed rules, no AI. The matching engine is not changed: it already
accepts a stated magnitude, and this hands it the sentence. An upper limit alone ("less than $25,000") isn't passed on: it says nothing about a minimum."""
import re
A = r"\$\s?[\d,]+(?:\.\d+)?(?:\s*(?:billion|million|thousand|[bmk])\b)?"
SAYS = re.compile(r"\bmagnitude\b|\b(?:estimated|anticipated|projected)\s+(?:construction\s+|project\s+)?(?:price|cost|value)(?:\s+range)?\b|\b(?:price|cost)\s+range\b", re.I)
RANGE = re.compile(rf"(?:between|from|more than|over|range[sd]?(?:\s+(?:is|of|from|between))?)?\s*{A}\s*(?:-|–|—|to|and(?:\s+(?:less than|not more than|under))?|but less than)\s*{A}", re.I)
OVER = re.compile(rf"\b(?:more than|greater than|over|in excess of|exceeds?|above|at least)\s+{A}", re.I)
NOT_JOB = re.compile(r"\bbond|insurance|liquidated|liability|per (?:day|occurrence)|size standard|past performance|similar|experience|recent|previous|threshold|contract awards?\b", re.I)


def magnitude(text):
    """The sentence that states how big the job is, or None. (sentence, "range" | "over")"""
    for m in SAYS.finditer(text or ""):
        a = max((text.rfind(x, 0, m.start()) for x in (". ", "\n", "; ")), default=-1); seg = text[a + 1: m.end() + 220]
        e = re.search(r"(?<=[a-z0-9)])\.\s+(?=[A-Z(])|\n\s*\n", seg[m.end() - a - 1:]); seg = re.sub(r"\s+", " ", seg[: m.end() - a - 1 + e.start() + 1] if e else seg).strip()
        tail = seg[re.search(SAYS, seg).start():] if re.search(SAYS, seg) else seg
        r = RANGE.search(tail); o = None if r else OVER.search(tail); hit = r or o
        if not hit or NOT_JOB.search(tail[:hit.start()]) or hit.start() > 130: continue
        return tail[:hit.end()][:300], "range" if r else "over"
    return None


def enrich(pub, text):
    """The reading handed to the matching engine, with the stated magnitude added when nothing else supplied one."""
    reqs = (pub or {}).get("requirements") or []
    if any(r.get("category") == "magnitude" for r in reqs): return pub, None
    m = magnitude(text)
    if not m: return pub, None
    return {**(pub or {}), "requirements": [*reqs, {"category": "magnitude", "text": m[0], "quote": m[0], "source": "notice"}]}, m


def label(rec, m):
    """It was read from the notice with fixed rules, so it must not carry the AI label."""
    if not m: return rec
    v = rec.get("value") or {}
    if v.get("source") == "ai":
        v["source"] = "notice_text"; v["quote"] = m[0]
        if m[1] == "over" and v.get("text"): v["text"] = "More than " + re.sub(r"^About ", "", v["text"])
    for f in rec.get("evidence") or []:
        if isinstance(f, dict) and f.get("source") == "ai" and re.search(r"^Estimated value|range is above|vehicle|Task orders", f.get("text") or ""):
            f["source"] = "notice_text"
            if m[1] == "over": f["text"] = f["text"].replace("of About ", "of more than ")
    return rec
