"""Does the finished proposal agree with itself, its price, its files and the solicitation? Fixed rules only: no AI, no outside call,
no guess written into the proposal. Every finding shows the words it came from, what it was compared with, and where to fix it.

Five kinds, kept apart on purpose:
  contradiction   two places can't both be right
  missing         the proposal promises, or the solicitation requires, something that isn't there
  confirm         only the contractor can say; asked once and remembered
  advisory        worth a look, never blocks
  unverifiable    can't be checked by rules, so it says so
The first three hold back the final files until they are fixed or the contractor says why they are right."""
import re
from app.consistency import _id, _days, W

KINDS = [("contradiction", "Two places disagree", True), ("missing", "Promised or required, but not there", True), ("confirm", "Only you can confirm", True),
         ("advisory", "Worth a look", False), ("unverifiable", "ConstructBid can't check this", False)]
NEEDS_REASON = {"contradiction", "missing"}
_FIL = {"beyond", "shows", "first", "week", "offer", "price", "prices", "priced", "pricing", "unit", "units", "rate", "rates", "include", "included", "includes", "listed", "shown", "provide", "provided", "give", "given", "already", "separate", "separately", "extra", "more", "than",
        "additional", "addition", "quantity", "quantities", "base", "found", "needed", "damaged", "damage", "replace", "replacement", "replacing", "remove", "removal", "install", "installation", "existing", "work", "project", "allowance", "alternate", "option", "optional", "complete", "drawings", "show",
        "proposal", "quote", "before", "after", "within", "during", "until", "where", "when", "with", "that", "this", "have", "will", "from", "area", "areas", "square", "foot", "feet", "linear", "each", "hidden", "our", "scan", "survey"}
def _dl(d):
    """2027-03-04 as Mar 4, 2027."""
    import datetime
    try: return datetime.date.fromisoformat(d).strftime("%b %-d, %Y")
    except ValueError: return d


def _stem(w): return re.sub(r"(ings?|ed|es|s)$", "", w)[:6]
def stems(t, drop=()): return {_stem(w) for w in re.findall(r"[a-z]{3,}", (t or "").lower()) if w not in _FIL and len(w) > 3 or w in ("tpo", "mil", "pvc")} - set(drop)
def _norm(t): return " ".join(re.sub(r"[^a-z0-9$.]+", " ", (t or "").lower()).split())
def _cut(t, n=170): t = " ".join((t or "").split()); return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + "\u2026"


def sentences(body, notice_n=""):
    """The contractor's own sentences. A condition line quotes the solicitation first, so only the part after 'Our plan:' is theirs."""
    from app.propgen import MARK
    out = []
    for raw in MARK.sub(" ", body or "").split("\n"):
        ln = re.sub(r"^\s*(?:[-*\u2022#]+|\d+[.)])\s*", "", raw).strip()
        if not ln or ln.startswith("|"): continue
        if " Our plan: " in ln: ln = ln.split(" Our plan: ", 1)[1]
        for s in re.split(r"(?<=[.;!?])\s+(?=[A-Z\"\u201c])", ln):
            s = s.strip()
            if len(s) < 8: continue
            n = _norm(s)
            if len(n) > 25 and n.rstrip(". ") in notice_n: continue                      # the solicitation's own words, repeated
            out.append(s)
    return out


# ---------------------------------------------------------------- what counts as a promise
PRICE_WORD = r"unit[- ]pric\w*|(?:priced|quoted|charged|billed) (?:per|by the) (?:square foot|linear foot|sf|lf|foot|yard|ton|each|unit)|unit rates?|per[- ](?:square[- ]foot|sf|linear[- ]foot|lf|each|ton|yard) (?:prices?|rates?)|allowances?|(?:add|deduct|bid|price) alternates?|(?:priced|quoted) separately|separate(?:ly)? pric\w+|(?:priced|quoted) as an? (?:option|alternate|separate)"
PRICE_HERE = r"\b(?:our|this|the) (?:offer|price|proposal|quote|quotation|bid|(?:unit|hourly|daily) (?:price|rate))s?\b|\bincluded?s?\b|\blisted\b|\bshown\b|\bwe (?:also |will |can )?(?:give|provide|offer|quote|price|include|carry|have)\b|\balready\b|\bcarr(?:y|ied)\b|\bpriced\b"
NOT = r"\b(?:no|not|without|isn't|aren't|won't|don't|doesn't|never|instead of|rather than)\b"
DOCS = [(r"resum\w+|r\u00e9sum\w+", "resumes", r"resum|r\u00e9sum|\bcv\b"), (r"certificates? of insurance|insurance certificates?|proof of insurance", "certificate of insurance", r"insur"), (r"(?:surety|bonding|bondability) letters?|letters? from our surety", "surety letter", r"suret|(?:bond\w*|capacity).{0,20}letter|letter.{0,20}bond"),
        (r"letters? of (?:commitment|intent)|commitment letters?|teaming agreements?|subcontract(?:or)? agreements?", "commitment letter", r"commit|intent|teaming|agreement"), (r"(?:product )?data sheets?|cut ?sheets?|product data|catalog\w*", "product data", r"data|cut ?sheet|catalog|product|spec"),
        (r"(?:site )?safety plan|accident prevention plan", "safety plan", r"safety|accident|\bapp\b"), (r"quality control plan|QC plan", "quality control plan", r"quality|\bqc"), (r"(?:gantt|bar|schedule) chart|(?:detailed |project |cpm )?schedule", "schedule", r"sched|gantt|cpm"),
        (r"cop(?:y|ies) of (?:our |the )?[\w' ]{0,30}licen[cs]es?|licen[cs]e cop(?:y|ies)", "license", r"licen"), (r"photos?|photographs?", "photos", r"photo|picture|image"), (r"reference letters?|letters? of (?:reference|recommendation)", "reference letters", r"refer\w* letter|letter\w* of re|recommend"), (r"reference (?:list|sheet)", "reference list", r"refer"), (r"organi[sz]ation(?:al)? chart|org chart", "organization chart", r"org"),
        (r"warrant(?:y|ies) (?:sample|form|certificate)s?|sample warrant(?:y|ies)", "warranty", r"warrant"), (r"(?:shop )?drawings?|sketch\w*|floor plan", "drawings", r"draw|sketch|plan"), (r"price (?:breakdown|backup|worksheet)", "price breakdown", r"price|cost|estimat"),
        (r"certifications?(?: letters?)?|certificates?", "certificate", r"certif|sdvosb|hubzone|wosb|8\(?a")]
ATTACH = re.compile(r"\b(?:(?:is|are|see|we(?: have)?|find|please find)\s+(?:the |our |an? )?(?:attach\w*|enclos\w*)|(?:attached|enclosed)\b(?! to| with (?:screws|fasteners|adhesive)|ly)|as (?:attached|enclosed)|included (?:with|in) (?:this|our|the) (?:offer|proposal|quote|package|submission)|see (?:attachment|appendix|exhibit|tab)\b|in (?:appendix|attachment|exhibit|tab) [A-Z0-9])", re.I)
MECH = re.compile(r"\b(?:mechanically|fully|securely|permanently)[- ]attached\b|\battached (?:to|garage|building|structure|wage)", re.I)


def _lines(prop):
    out = []
    for n, l in enumerate(prop.get("price_lines") or []):
        d = str(l.get("description") or l.get("desc") or ""); u = str(l.get("unit") or "").strip().upper()
        def f(k):
            try: return float(str(l.get(k) if l.get(k) not in (None, "") else "x").replace(",", "").replace("$", ""))
            except ValueError: return None
        out.append({"n": n + 1, "item": str(l.get("item") or l.get("clin") or "").strip(), "desc": d, "unit": u, "qty": f("qty"), "price": f("unit_price"), "by_unit": u not in ("", "LS", "LOT", "JOB", "LUMP SUM", "LSUM", "L.S.") or bool(re.search(r"unit (?:price|rate)|\bper (?:sf|lf|each|square|linear)|allowance|alternate", d, re.I))})
    return out


def _subject(s):
    """What a price promise is about: 'Wet insulation beyond what shows: ... a unit price in our offer' is about wet insulation."""
    m = re.search(rf"(?:{PRICE_WORD})(?:\s+(?:no\.?\s*|#)?(?:\d+|[A-D])\b)?\s+(?:for|on|to|covering)\s+(?:any |extra |additional )?(?P<x>[^.;,:]+)", s, re.I)
    if m and stems(m.group("x")): return m.group("x")
    if ":" in s and stems(s.split(":", 1)[0]): return s.split(":", 1)[0]
    m = re.search(rf"^(?P<x>.*?)\b(?:{PRICE_WORD})", s, re.I); x = m.group("x") if m else s
    x = re.split(r"\s+(?:is|are|was|were|gets?|has|have|will|can|may|comes?|carr(?:y|ies)|goes|costs?|be)\b", x, maxsplit=1)[0] or x
    return x if stems(x) or _object(x) else ""


# ---------------------------------------------------------------- is this price line about the same thing as the promise?
# A price answers a promise only when the thing is the same AND nothing either side says sets them apart. Each group below holds words that
# separate one price from another for the same thing. Compound work covers its parts: a line to "replace" something includes taking it out and putting it in.
FACETS = {
 "act": {"remove": r"demol\w*|remov\w*|tear[- ]?(?:off|out)|strip\w*|abat\w*|dismantl\w*", "dispose": r"dispos\w*|dump(?:ing|ster)?\w*|landfill|recycling", "haul": r"transport\w*|haul\w*|freight|truck(?:ing|ed)?|deliver(?:y|ies|ing)|shipping|hoisting",
         "install": r"install\w*|erect\w*|setting|mounting|placement|placing|hang(?:ing)?", "supply": r"furnish\w*|suppl(?:y|ies|ied|ying)|purchas\w*|procur\w*|materials? only|equipment only", "replace": r"replac\w*|renew\w*|change[- ]?outs?|swap\w*", "repair": r"repair\w*|patch\w*|restor\w*|refinish\w*|seal(?:ing|er|ant)", "clean": r"clean\w*|wash\w*", "test": r"test(?:s|ing|ed)?\b|inspect\w*|commission\w*|survey\w*|scan\w*", "maintain": r"maintenance|servic(?:e|ing)\b"},
 "cost": {"labor": r"labou?r|man[- ]?hours?|hourly|crew[- ]hours?", "material": r"materials?\b"},
 "stay": {"temporary": r"temporar\w*|interim|protecti(?:on|ve)", "permanent": r"permanent\w*"},
 "part": {"base": r"\bbase (?:bid|price|quantit\w+|work|contract)", "option": r"\boption(?:al|s)?\b", "alternate": r"\b(?:bid |add |deduct |price )?alternates?\b"},
}
COVERS = {"replace": {"remove", "install", "supply", "dispose", "replace"}}
def facets(t):
    t = re.sub(r"\b(?:owner|government|customer|agency|buyer|others)[- ](?:furnished|supplied|provided)\b", " ", t or "", flags=re.I); o = {}
    for g, v in FACETS.items():
        f = {k for k, p in v.items() if re.search(r"\b(?:" + p + ")", t or "", re.I)}
        if g == "stay" and "permanent" in f: f.discard("temporary")
        if f: o[g] = f
    if {"install"} & o.get("act", set()) and "material" in o.get("cost", set()) and not o["act"] & {"supply"}: o.pop("cost")
    return o
_TAIL = r"\b(?:than|beyond|past|above|over|in excess|more than|not shown|that|which|where|if|when|found|discovered|encountered|per|as|at|in|on|from|under|behind|inside|during|due|needed|required|directed|for|with|by|outside)\b"
_OBJ_DROP = {"more", "extra", "additional", "further", "unit", "price", "prices", "rate", "rates", "allowance", "option", "optional", "alternate", "base", "quantity", "quantities", "bid", "work", "labor", "labour", "material", "materials", "only", "cost", "costs", "line", "item", "items", "complete", "areas", "area", "section", "sections", "the", "and", "any", "all", "our", "each", "existing", "new", "damaged", "rotten", "rusted", "hidden", "unforeseen", "temporary", "permanent"}
def _object(t):
    """The thing itself, last word first: 'additional wet insulation beyond the base quantity' is insulation (wet); 'replacement of rotted wood blocking' is blocking (wood, rotted)."""
    t = re.sub(r"\([^)]*\)", " ", (t or "").lower()); m = re.match(r"^\W*(?:[\w-]+\s+){0,3}?(?:of|for)\s+(.+)$", t); t = m.group(1) if m and facets(t[:m.start(1)]) else t
    t = re.sub(r"^\W*(?:\w+\s+){0,2}?(?:linear|square|cubic)\s+(?:feet|foot|yards?)\s+of\s+|\b(?:owner|government|customer|agency|buyer|others)[- ](?:furnished|supplied|provided)\b", " ", t)
    for p in FACETS["act"].values(): t = re.sub(r"\b(?:" + p + r")(?:\s+(?:and|or|of))?\b", " ", t)
    h = re.split(_TAIL, t.strip())[0]; w = [x for x in re.findall(r"[a-z]{3,}", h) if x not in _OBJ_DROP] or [x for x in re.findall(r"[a-z]{3,}", t) if x not in _OBJ_DROP and x not in _FIL]
    return [re.sub(r"(?:ings?|ers?|es|s)$", "", x) if len(x) > 5 else x.rstrip("s") for x in reversed(w)]
def _same_word(a, b): n = min(len(a), len(b)); return n >= 3 and a[:max(3, min(n, 6))] == b[:max(3, min(n, 6))]
def covers(promise, line):
    """(yes | near | no, why). 'near': the same kind of thing, but something sets them apart or the words don't settle it, so the contractor is asked."""
    P, Q = _object(promise), _object(line); fp, fq = facets(promise), facets(line)
    if not P: return "yes", ""
    hit = [x for x in P if any(_same_word(x, y) for y in Q)]
    if not hit: return "no", ""
    for g in FACETS:
        a, b = fp.get(g), fq.get(g)
        if not a or not b: continue
        wide = set().union(*(COVERS.get(x, {x}) for x in b))
        if not a & wide and not (g == "act" and "replace" in a and b & {"install"}): return "near", f"{'/'.join(sorted(a))} is not {'/'.join(sorted(b))}"
    na, nb = re.search(r"alternate\s+(?:no\.?\s*|#)?(\d+|[a-d])\b", promise, re.I), re.search(r"alternate\s+(?:no\.?\s*|#)?(\d+|[a-d])\b", line, re.I)
    if na and nb and na.group(1).lower() != nb.group(1).lower(): return "near", "a different alternate"
    if not any(_same_word(P[0], y) for y in Q): return "near", "it shares a word, but not the thing itself"
    if len(P) > 1 and len(Q) > 1 and P[0] != "" and not any(_same_word(x, y) for x in P[1:] for y in Q[1:] if not _same_word(x, P[0])) and _same_word(P[0], Q[0]): return "near", "a different kind of the same thing"
    return "yes", ""


def review(prop, req, cd, notice="", rows=(), pps=(), sheets=()):
    """[{id, kind, text, a: {where, quote}, b: {where, quote}, go, go2}] in reading order. Findings the contractor has already answered are left out."""
    from app.propgen import base_key, price_total, price_str
    A = {k: str(v or "").strip() for k, v in (prop.get("answers") or {}).items()}; out = []; seen = set()
    secs = [s for s in prop.get("sections") or [] if s.get("included", True)]; notice = " ".join((notice or "").split()); nn = _norm(notice)
    base = {s["key"]: base_key(s["key"], s.get("title", "")) for s in secs}; key_of = lambda b: next((k for k, v in base.items() if v == b), None)
    S = {s["key"]: sentences(s.get("body"), nn) for s in secs}; title = {s["key"]: s["title"] for s in secs}
    def work(b, field=None): k = b if b in base else key_of(b); return {"tab": "work", **({"section": k} if k else {}), **({"field": field} if field else {})}
    PRICE_GO = work("pricing", "price_lines"); own = [k for k in S if base[k] not in ("compliance", "acknowledgments", "documents", "past_performance")]
    def add(kind, code, vals, text, a=None, b=None, go=None, go2=None):
        i = _id("x" + code, *vals)
        if i in seen: return
        seen.add(i); mk = lambda x: {"where": x[0], "quote": _cut(x[1])} if x else None
        out.append({"id": i, "kind": kind, "text": text, "a": mk(a), "b": mk(b), "go": go or work("technical"), "go2": go2})
    L = _lines(prop); T = [_stem(w) for w in re.findall(r"[a-z]{4,}", (prop.get("title") or "").lower())]
    total = price_total(prop.get("price_lines"))[0] if L else None; have = "; ".join(f"{l['item'] or l['n']} {l['desc']}" for l in L[:4])

    # ---- 1. a price the text promises
    for k in own:
        for s in S[k]:
            if base[k] == "pricing" or not re.search(PRICE_WORD, s, re.I) or not re.search(PRICE_HERE, s, re.I): continue
            m = re.search(PRICE_WORD, s, re.I)
            if re.search(NOT + r"[^.;,]{0,25}$", s[:m.start()], re.I) or re.search(r"\b(?:government|agency|solicitation|schedule) (?:asks|requires|requests)\b", s, re.I): continue
            sub = _subject(s); said = (sub + " " + s[m.start():m.end() + 9]) if sub else ""; unit = [l for l in L if l["by_unit"]]
            got = [(covers(said, l["desc"] + (" unit price" if l["by_unit"] else "")), l) for l in unit] if _object(said) else []
            if not _object(said) and unit or any(c[0] == "yes" for c, _ in got): continue
            near = next(((c[1], l) for c, l in got if c[0] == "near"), None)
            what = _cut(sub, 60).strip(" ,") if sub else ""; kind_ = "an allowance" if "allowance" in m.group(0).lower() else "an alternate price" if "altern" in m.group(0).lower() else "a unit price"
            if near: text = f"You promise {kind_}{' for \u201c' + what + '\u201d' if what else ''}. The closest price line is \u201c{_cut(near[1]['desc'], 70)}\u201d, which may be something else. Add the line, change the sentence, or say why that line covers it. ConstructBid won't fill in a price."
            else: text = f"You promise {kind_}{' for \u201c' + what + '\u201d' if what else ''}, but no price line covers it." + (" Your price lines cover something else." if L else " There are no price lines yet.") + " Add the line, or change the sentence. ConstructBid won't fill in a price."
            add("missing", "unit", (s, len(L)), text, (title[k], s), ("Price lines", near[1]["desc"] if near else have or "none"), PRICE_GO, work(k))

    # ---- 2. a file the text says is there, and 3. signed when nobody recorded a signature
    R = [r for r in rows or []]; there = " ".join(f"{r['name']} " + " ".join(str((f or {}).get("name") if isinstance(f, dict) else f) for f in (r.get("files") or [])) for r in R if r.get("in_package") or r.get("standing") in ("planned", "dispatched", "delivered"))
    for k in own:
        for s in S[k]:
            t = MECH.sub(" ", s)
            if ATTACH.search(t) and not re.search(NOT + r"[^.]{0,30}\b(?:attach|enclos|includ)", t, re.I) and not re.search(r"\btable\b|\bitemized\b|\bschedule (?:above|below)\b|wage determination|(?:attached|enclosed)(?: to| with| in)? (?:the )?(?:solicitation|notice)|attached (?:inside|on|at|near|above|below|after)\b", t, re.I):
                for pat, nm, look in DOCS:
                    m = re.search(r"\b(?:" + pat + r")", t, re.I)
                    if not m: continue
                    if nm == "schedule" and not re.search(r"attach|enclos|append|exhibit", t, re.I): break
                    if not re.search(look, there, re.I) and not (nm in ("reference list",) and key_of("past_performance")) :
                        add("missing", "file", (k, nm), f"This says the {nm} {'are' if nm.endswith('s') else 'is'} with the offer, but no such file is in the package. Add the file on the Package tab, or change the sentence.", (title[k], s), ("Package", ", ".join(r["name"].split(" (")[0] for r in R if r.get("in_package")) or "no files yet"), {"tab": "pack"}, work(k))
                    break
                else:                                                                       # any other named paper: "a letter from our bank is attached"
                    m = re.search(r"\b(?:our|an?|the)\s+((?:[\w'-]+\s+){0,4}?(?:plan|letter|list|form|report|statement|certificate|chart|sample|quote|brochure))\b[^.;]{0,30}\b(?:is|are) (?:attached|enclosed)\b", t, re.I); w = {x for x in re.findall(r"[a-z]{4,}", (m.group(0) if m else "").lower())} - {"attached", "enclosed", "from", "this", "with", "plan", "letter", "list", "form", "report", "statement"}
                    if m and w and not any(x[:6] in there.lower() for x in w): add("missing", "file", (k, m.group(1).lower()), f"This says the {m.group(1).lower()} is with the offer, but no such file is in the package. Add the file on the Package tab, or change the sentence.", (title[k], s), ("Package", ", ".join(r["name"].split(" (")[0] for r in R if r.get("in_package")) or "no files yet"), {"tab": "pack"}, work(k))
            m = re.search(r"\b(?:signed|executed|countersigned)\b\s+(?:\w+\s+){0,4}?(bond|guarantee|offer|form|SF[\s-]?\d+|letter|agreement|commitment|certificate|subcontract|contract|lease|acknowledg\w+)", s, re.I) or re.search(r"\b(bond|guarantee|SF[\s-]?\d+|letter|agreement|commitment|acknowledg\w+)s?\b[^.;]{0,30}\b(?:is|are|has been|have been) (?:signed|executed)", s, re.I)
            if m and not re.search(r"\bwill\b|\bto be\b|\bonce\b|\bwhen\b|\bbefore\b|\bafter\b|\bsince\b|master service|" + NOT, s, re.I):
                w = m.group(1).lower(); r = next((r for r in R if w[:6] in r["name"].lower()), None)
                if r and r.get("signed"): continue
                add("contradiction" if r else "confirm", "signed", (k, w), f"This says the {w} is signed, but " + ("you haven't marked it signed on the Package tab." if r else "nothing here records a signature. Confirm that you hold the signed copy."), (title[k], s), ("Package", r.get("label") or "not marked signed") if r else None, {"tab": "pack"} if r else work(k), work(k))

    # ---- 4. how long the work takes, said more than once
    dur = int(A["duration"]) if A.get("duration", "").isdigit() else None
    if dur:
        for k in own:
            for s in S[k]:
                m = re.search(r"\b(?:complete|finish|deliver|done|duration)\w*\b[^.\n]{0,45}?\b(?:within|in|of|is|takes?)\s+((?:\d+|" + "|".join(W) + r")\s+(?:calendar )?(week|month)s?)\b", s, re.I)
                m = m or re.search(r"\b(?:whole|entire|total|overall|full|all)\s+(?:the )?(?:job|project|work|contract|duration|schedule|time)\b[^.\n]{0,30}?\b(?:takes?|lasts?|runs?|is|in|within|requires?|needs?)\s+(?:about )?((?:\d+|" + "|".join(W) + r")\s+(?:calendar )?(week|month|day)s?)\b", s, re.I)
                if not m or re.search(r"\b(?:early|ahead|review|outage|section|phase|half|wing|floor|roof area)\b", s, re.I): continue
                d = _days(m.group(1)); slack = 3 if m.group(2).lower() == "week" else 0; d = int(re.match(r"\d+", m.group(1)).group(0)) if m.group(2).lower() == "day" and m.group(1)[0].isdigit() else d
                hi = (d / 30) * 31 if m.group(2).lower() == "month" else d
                if d and not (d - slack <= dur <= hi + slack): add("contradiction", "dur", (k, d, dur), f"This says {m.group(1)}, but your schedule says {dur} calendar days.", (title[k], s), ("Schedule answer", f"{dur} calendar days"), work(k), work("schedule", "duration"))

    # ---- 5. how long the offer stays good
    need = [int(m.group(1)) for m in re.finditer(r"(?:offers?|quot\w+|proposals?|bids?|prices?)\b[^.]{0,60}\b(?:valid|firm|held|good|open|acceptance)\b[^.]{0,40}?\b(\d{2,3})\s*(?:\(\d+\)\s*)?(?:calendar )?days", notice, re.I)]
    for k in own:
        for s in S[k]:
            m = re.search(r"\b(?:valid|firm|good|open)\b[^.]{0,30}?\b(\d{2,3})\s+(?:calendar )?days", s, re.I)
            if m and need and int(m.group(1)) < max(need): add("contradiction", "valid", (m.group(1), max(need)), f"Your offer is good for {m.group(1)} days. The solicitation asks for {max(need)}.", (title[k], s), ("Solicitation", next((x for x in re.split(r"(?<=[.])\s+", notice) if str(max(need)) in x and re.search("valid|firm|held|good|open|accept", x, re.I)), "")), work(k, "validity"))

    # ---- 6. warranty shorter than required, and 7. sizes or grades the solicitation gives differently
    KW = r"(manufacturer|workmanship|labor|installer|contractor|material|roof(?:ing)? system|parts|compressor)"
    def warr(t):
        t = re.sub(r"\b(12|24|36|60)[- ]months?\b", lambda m: f"{int(m.group(1)) // 12}-year", t, flags=re.I)
        t = re.sub(r"\b((?:\w+['\u2019]?s? )?warrant\w+)\s+(?:lasts?|runs?|is|of|for)\s+(?:for )?(\w+[- ]years?)\b", r"\2 \1", t, flags=re.I); return {((re.search(KW, m.group(0), re.I) or [""])[0].lower(), W.get(m.group(1).lower()) or int(m.group(1))): m.group(0) for m in re.finditer(r"\b(\d{1,2}|" + "|".join(W) + r")[- ]?(?:\(\d+\)[- ]?)?years?\b[^.;]{0,45}?\bwarrant\w+", t, re.I) if m.group(1).isdigit() or m.group(1).lower() in W}
    nw = warr(notice)
    for k in own:
        for s in S[k]:
            for (kind, y), q in warr(s).items():
                same = [(z, zq) for (zk, z), zq in nw.items() if zk == kind or (not zk or not kind) and len(nw) == 1]
                if same and y < min(z for z, _ in same): add("contradiction", "warr", (kind, y), f"You offer a {y}-year {kind + ' ' if kind else ''}warranty. The solicitation asks for {min(z for z, _ in same)} years.", (title[k], s), ("Solicitation", same[0][1]), work(k))
    UNIT = r"(\d[\d,]*(?:\.\d+)?)[- ]?(mil|gauge|ga|amp|ampere|volt|ton|psi)s?\b((?:\s+[a-zA-Z-]+){1,5})"; SKIP = {"fully", "adhered", "system", "systems", "membrane", "material", "materials", "thick", "minimum", "main", "packaged"}
    def sizes(t):
        o = {}
        for m in re.finditer(UNIT, t, re.I):
            for w in re.findall(r"[A-Za-z]{3,}", m.group(3)):
                if w.lower() in SKIP or w.lower() in _FIL or w.lower() in ("and", "the", "with", "for"): continue
                o.setdefault((m.group(2).lower().replace("ampere", "amp").replace("ga", "gauge") if m.group(2).lower() in ("ga", "ampere") else m.group(2).lower(), _stem(w.lower())), {}).setdefault(float(m.group(1).replace(",", "")), m.group(0).strip())
        return o
    ns = sizes(notice); done = set(); alone = {}                                        # a size the solicitation gives only one value for
    for m in re.finditer(r"(\d[\d,]*(?:\.\d+)?)[- ]?(mil|gauge|amp|volt|ton)s?\b", notice, re.I): alone.setdefault(m.group(2).lower(), {}).setdefault(float(m.group(1).replace(",", "")), m.group(0))
    for k in own:
        if base[k] in ("cover", "overview") or (base[k] == "quote_letter" and key_of("technical")): continue   # these describe the company and its earlier jobs
        for s in S[k]:
            if re.search(r"\b(?:we|crew|company)\b[^.]{0,25}\b(?:replaced|installed|completed|finished|renovated|have (?:done|installed|replaced))\b", s, re.I): continue   # an earlier job
            for (u, noun), vals in sizes(s).items():
                for v, q in vals.items():
                    want = ns.get((u, noun))
                    if want and v not in want: done.add((s, u)); add("confirm", "size", (u, noun, v), f"You say \u201c{q}\u201d. The solicitation says \u201c{next(iter(want.values()))}\u201d. Fix one, or confirm that this is something different.", (title[k], s), ("Solicitation", next(iter(want.values()))), work(k))
            for m in re.finditer(r"(\d[\d,]*(?:\.\d+)?)[- ]?(mil|gauge|amp|volt|ton)s?\b", s, re.I):
                u, v = m.group(2).lower(), float(m.group(1).replace(",", "")); w = alone.get(u) or {}
                if len(w) == 1 and v not in w and (s, u) not in done and re.search(r"\bnew\b|replacement|furnish|install|provide", s, re.I) and not re.search(r"temporar|existing|crane|rent|\bold\b|remov|generator|hoist|jack|truck|dumpster|feeder|control|refrigerant|receptacle|outlet|disconnect|circuit|meter|panelboard|lighting", s, re.I):
                    q = next(iter(w.values())); add("confirm", "size1", (u, v, s[:40]), f"You say \u201c{m.group(0)}\u201d. The only size of that kind in the solicitation is \u201c{q}\u201d. Fix one, or confirm that this is something different.", (title[k], s), ("Solicitation", q), work(k))
    MEM = r"\b(TPO|PVC|EPDM|modified bitumen|built-up|standing seam)\b"; nm_ = {x.lower() for x in re.findall(MEM, notice, re.I)}
    NUM = lambda x: int(x.replace(",", "")) if x[0].isdigit() else W.get(x.lower()); CNT = r"\b(\d[\d,]*|" + "|".join(W) + r")\s+(?:new |existing |interior |exterior |roof |hollow metal |wood |replacement )?(doors|drains|windows|units|boilers|pumps|pads|panels|fixtures|curbs|hatches|offices|restrooms|square feet)\b"
    nc = {}
    for m in re.finditer(CNT, notice, re.I):
        if NUM(m.group(1)): nc.setdefault(m.group(2).lower(), {}).setdefault(NUM(m.group(1)), m.group(0))
    for k in own:
        if base[k] in ("cover", "overview") or (base[k] == "quote_letter" and key_of("technical")): continue
        for s in S[k]:
            if not re.search(r"\bnew\b|install|hang|replace|remove|furnish|provide|demolish|renovate", s, re.I): continue
            for x in re.findall(MEM, s, re.I):
                if nm_ and x.lower() not in nm_ and re.search(r"\bnew\b|install|membrane is|furnish", s, re.I): add("confirm", "mem", (x.lower(),), f"You say {x}. The solicitation names {', '.join(sorted({m_ for m_ in re.findall(MEM, notice, re.I)}))}. Fix it, or confirm that the buyer allows it.", (title[k], s), ("Solicitation", next((q for q in re.split(r"(?<=[.])\s+", notice) if re.search(MEM, q, re.I)), "")), work(k))
            if re.search(r"\b(?:each|every|per|about|sections?|a day|daily|at a time|first|phase|half|wing|earlier|same day|test)\b", s, re.I): continue
            for m in re.finditer(CNT, s, re.I):
                v, w = NUM(m.group(1)), nc.get(m.group(2).lower()) or {}
                if v and len(w) == 1 and v not in w: q = next(iter(w.values())); add("confirm", "count", (m.group(2).lower(), v), f"You say \u201c{m.group(0)}\u201d. The solicitation says \u201c{q}\u201d. Fix one, or confirm that this is something different.", (title[k], s), ("Solicitation", q), work(k))

    # ---- 7b. people: who runs the site, and how many work for you
    sup, emp = A.get("super_name", ""), re.sub(r"\D", "", A.get("employees", "")[:6])
    for k in own:
        for s in S[k]:
            m = re.search(r"\b(?:[Ss]uperintendent|[Pp]roject [Mm]anager),?\s+(?:is |will be )?([A-Z][a-z]+ [A-Z][a-z]+)\b", s); who = sup if m and m.group(0)[0] in "sS" else A.get("pm_name", "")
            if m and who and _norm(m.group(1)) not in _norm(who): add("contradiction", "who", (m.group(1),), f"This names {m.group(1)}. Your answer names {_cut(who, 50)}.", (title[k], s), ("Your answer", who), work(k), work("staffing", "super_name" if m.group(0)[0] in "sS" else "pm_name"))
            m = re.search(r"\b(\d{1,4})\b[^.]{0,20}\b(?:our (?:own )?(?:employees|people|workers)|of our)\b|\bour (\d{1,4}) (?:employees|people|workers)", s, re.I)
            if m and emp and int(m.group(1) or m.group(2)) > int(emp): add("confirm", "emp", (m.group(0),), f"This counts {m.group(1) or m.group(2)} of your own people. Your answer says you employ {emp}.", (title[k], s), ("Your answer", f"{emp} employees"), work(k), work("overview", "employees"))

    # ---- 8. price lines on their own, and against the schedule the solicitation gives
    items = {}
    for l in L:
        lab = f"Line {l['item'] or l['n']}, \u201c{_cut(l['desc'], 60) or 'no description'}\u201d"
        if l["price"] in (None, 0) : add("missing", "zero", (l["n"], l["desc"]), f"{lab} has no price.", ("Price lines", l["desc"]), None, PRICE_GO)
        elif l["price"] < 0 and not re.search(r"credit|deduct|alternate", l["desc"], re.I): add("confirm", "neg", (l["n"], l["price"]), f"{lab} is a negative price. Confirm it's a credit.", ("Price lines", l["desc"]), None, PRICE_GO)
        if l["qty"] == 0: add("contradiction", "qty0", (l["n"], l["desc"]), f"{lab} has a quantity of zero, so it adds nothing to the total.", ("Price lines", l["desc"]), None, PRICE_GO)
        if l["unit"] in ("LS", "LOT", "JOB", "L.S.", "LUMP SUM") and l["qty"] not in (None, 1.0) and l["qty"]: add("confirm", "lsqty", (l["n"], l["qty"]), f"{lab} is a lump sum with a quantity of {l['qty']:g}, so the price is multiplied. Confirm that's what you mean.", ("Price lines", f"{l['qty']:g} {l['unit']} x {price_str(l['price'] or 0)}"), None, PRICE_GO)
        dn = _norm(l["desc"])
        if dn and any(_norm(x["desc"]) == dn and x["n"] < l["n"] for x in L): add("confirm", "same", (dn[:60],), f"{lab} has the same description as an earlier line. Confirm it isn't priced twice.", ("Price lines", l["desc"]), None, PRICE_GO)
        if l["item"]:
            if l["item"] in items: add("contradiction", "dup", (l["item"],), f"Item number {l['item']} is used twice in your price lines.", ("Price lines", items[l["item"]]), ("Price lines", l["desc"]), PRICE_GO)
            items.setdefault(l["item"], l["desc"])
    nit = lambda x: re.sub(r"^0+", "", re.sub(r"\W", "", str(x))).upper()
    mine = {nit(l["item"]) for l in L if l["item"]}; clins = {}
    for m in re.finditer(r"\b(?:CLIN|(?:bid |line |price |pay )item(?: no\.?| number)?)\s*#?\s*(\d{1,4}[A-Z]{0,2})\b\s*[:,\u2013-]?\s*([^.;]{0,80})", notice, re.I): clins.setdefault(nit(m.group(1)), (m.group(1), m.group(0)))
    if L:
        for c, (raw, q) in clins.items():
            if c not in mine: add("missing", "clin", (c,), f"The solicitation names price item {raw}. Your price lines don't have it.", ("Solicitation", q), ("Price lines", have), PRICE_GO)
        for sh in sheets or []:
            for x in (sh.get("lines") or [])[:60]:
                d = str(x.get("description") or x.get("desc") or ""); it = nit(x.get("item") or ""); qx = x.get("qty")
                l = next((l for l in L if it and nit(l["item"]) == it), None) or next((l for l in L if len(stems(d) & stems(l["desc"])) >= max(1, len(stems(d)) * .6)), None)
                if not l: add("missing", "sheet", (sh.get("name"), it, d), f"The buyer's price schedule has \u201c{_cut(d, 70)}\u201d. Your price lines don't.", (sh.get("name") or "Price schedule", f"{x.get('item') or ''} {d}"), ("Price lines", have), PRICE_GO)
                else:
                    try: q0 = float(str(qx).replace(",", ""))
                    except (TypeError, ValueError): q0 = None
                    if q0 and l["qty"] and abs(q0 - l["qty"]) > .001: add("contradiction", "qty", (it, d, q0, l["qty"]), f"The buyer's schedule asks for {q0:g} {x.get('unit') or ''} of \u201c{_cut(d, 60)}\u201d. You priced {l['qty']:g}.".replace("  ", " "), (sh.get("name") or "Price schedule", f"{x.get('item') or ''} {d}, {q0:g}"), ("Price lines", f"{l['item']} {l['desc']}, {l['qty']:g} {l['unit']}"), PRICE_GO)

    # ---- 9. names and numbers that identify the offer
    from app.propgen import MARK
    uei, cage = str(cd.get("uei") or "").upper(), str(cd.get("cage") or cd.get("cage_code") or "").upper(); sol = re.sub(r"\W", "", str(prop.get("_sol") or "")).upper(); co = " ".join(str(cd.get("name") or "").split())
    for s_ in secs:
        k = s_["key"]; b = MARK.sub(" ", s_.get("body") or "")
        for m in re.finditer(r"\bUEI(?: number)?:?\s+(?:is\s+)?([A-Z0-9]{12})\b", b):
            if uei and m.group(1) != uei: add("contradiction", "uei", (m.group(1),), f"This gives UEI {m.group(1)}. Your company profile has {uei}.", (title[k], m.group(0)), ("Company profile", uei), work(k), {"view": "company"})
        for m in re.finditer(r"\bCAGE(?: [Cc]ode)?:?\s+(?:is\s+)?([A-Z0-9]{5})\b", b):
            if cage and m.group(1) != cage: add("contradiction", "cage", (m.group(1),), f"This gives CAGE code {m.group(1)}. Your company profile has {cage}.", (title[k], m.group(0)), ("Company profile", cage), work(k), {"view": "company"})
        if base[k] == "past_performance" or not sol: continue
        for m in re.finditer(r"\b(?:[Ss]olicitation|SOLICITATION|IFB|RFP|RFQ|[Nn]otice)\s*(?:[Nn][Oo]\.?|[Nn]umber|#)?\s*[:#]?\s*([A-Z0-9][A-Z0-9-]{6,24})\b", b):
            n = re.sub(r"\W", "", m.group(1)).upper()
            if re.search(r"\d", n) and n != sol and n not in re.sub(r"\W", "", notice).upper(): add("contradiction", "sol", (n,), f"This names solicitation {m.group(1)}, but this proposal is for {prop.get('_sol')}. It may be left over from another offer.", (title[k], m.group(0)), ("Solicitation", str(prop.get("_sol"))), work(k))
    if co:
        for k in own:
            for s in S[k]:
                m = re.match(r"(.{3,90}?) (?:submits|is pleased to submit|proposes|offers) (?:this|its|the following) (?:offer|quotation|quote|proposal|bid)", s)
                if m and _norm(m.group(1)) != _norm(co) and not re.match(r"we$|our (?:company|team)", m.group(1), re.I): add("contradiction", "name", (m.group(1),), f"This names the company \u201c{m.group(1)}\u201d. Your profile says \u201c{co}\u201d. It must match your SAM.gov registration.", (title[k], s), ("Company profile", co), work(k), {"view": "company"})

    # ---- 10. hours the solicitation limits
    lim = re.search(r"[^.]*\b(?:work(?:ing)? hours|hours of work|work shall be (?:performed|limited)|shall be performed)\b[^.]*?\b(\d{1,2})(?::(\d\d))?\s*([ap])\.?m\.?\s*(?:to|and|-|\u2013|until|through)\s*(\d{1,2})(?::(\d\d))?\s*([ap])\.?m\b[^.]*", notice, re.I)
    off = r"\bnights?\b|\bovernight\b|\bweekends?\b|\bsaturdays?\b|\bsundays?\b|\bafter[- ]hours\b|\bevening shift\b|\bsecond shift\b"
    if lim and not re.search(off, notice, re.I):
        for k in own:
            if base[k] in ("cover", "quote_letter", "overview"): continue
            for s in S[k]:
                m = re.search(off, s, re.I)
                if m and not re.search(NOT, s, re.I) and not re.search(r"watertight|dry|secure|clean|lock|barricad|storm|weather|rain", s, re.I): add("confirm", "hours", (s,), f"You plan work outside the hours the solicitation gives ({m.group(0).lower()}). Confirm the buyer allows it, or change the plan.", (title[k], s), ("Solicitation", lim.group(0).strip()), work(k))

    # ---- 10b. a condition of the contractor's own, which can get an offer rejected
    for k in own:
        for s in S[k]:
            m = re.search(r"\b(?:do(?:es)? not|don't|cannot|can't|won't|will not) (?:accept|agree to)\b[^.;]{0,60}|\b(?:take|takes|taking) exceptions?\b[^.;]{0,60}|\b(?:price|offer|quote|bid|proposal) (?:excludes?|does not include|doesn't include)\b[^.;]{0,60}|\brequires? (?:an? )?(?:\d+\s?(?:%|percent) )?(?:deposit|down payment|payment up front|advance payment)\b[^.;]{0,40}|\b(?:subject to|conditioned on|contingent (?:up)?on)\b[^.;]{0,60}", s, re.I)
            if m and not re.search(r"\b(?:no|without|zero) (?:exceptions?|exclusions?)\b|substitut|deliver|subject to (?:the )?(?:davis|service contract|buy american|[\w ]{0,20}\b(?:act|FAR|law|code|regulations?|wage)\b)", s, re.I): add("confirm", "cond", (m.group(0)[:40],), f"\u201c{_cut(m.group(0), 80)}\u201d puts a condition on your offer. Some buyers reject an offer that changes their terms. Ask before the question deadline, take it out, or confirm that you mean it.", (title[k], s), None, work(k))

    # ---- 11. a date or an approval the plan can't rest on
    due = str(prop.get("due_date") or "")[:10]
    from datetime import date
    for k in own:
        for s in S[k]:
            m = re.search(r"\b(?:start|begin|mobilize|commence)\w*\b[^.]{0,30}?\b(?:(?:on|by|the week of)\s+)?(january|february|march|april|may|june|july|august|september|october|november|december)\s+(\d{1,2}),?\s+(\d{4})", s, re.I)
            if m and due:
                try: d = date(int(m.group(3)), "january february march april may june july august september october november december".split().index(m.group(1).lower()) + 1, int(m.group(2))).isoformat()
                except ValueError: d = ""
                if d and d <= due: add("contradiction", "start", (d, due), "This start date is on or before the day offers are due, so there can't be a contract yet.", (title[k], s), ("Deadline", due), work(k))
            if re.search(r"\b(?:start|begin|mobilize|commence)\w*\b[^.]{0,40}\b(?:immediately (?:up)?on|the day (?:of|after)|on) (?:contract )?award\b", s, re.I) and A.get("before_work"):
                add("contradiction", "award", (s,), "This starts work at award, but you also list things that must be in place first.", (title[k], s), ("Before work can start", A["before_work"]), work(k), work("schedule", "before_work"))
    from app import schedule as SC
    for r in SC.analyze(A, notice)["items"]:
        m = re.search(r"\b(?:by |on )?day (\d+)\b|\b(first|second) week\b|\bweek (one|two|\d)\b", A.get("lead_plan", ""), re.I); by = r.get("approval_by"); given = str(A.get("submittal_day") or "")
        send = int(given) if given.isdigit() else int(m.group(1)) if m and m.group(1) else {"first": 7, "second": 14, "one": 7, "two": 14}.get((m.group(2) or m.group(3)).lower(), 7) if m else None
        if by and send and r["basis"] == "approval" and 1 <= by and by - send < 7 and not A.get("review_days"):
            add("confirm", "review", (r["name"], by, send), f"{r['name']} must be approved by about day {by}, and your plan sends submittals about day {send}. That leaves {max(0, by - send)} day{'s' if by - send != 1 else ''} for the government's review. Confirm it's agreed, or move the phase.", ("Schedule", A.get("lead_plan") or r["name"]), ("Schedule", f"\u201c{r['needed_for']}\u201d starts on day {r['needed_day']}"), work("schedule", "review_days"), work("schedule", "phases"))

    # ---- 12. amendments named in the text against the ones that exist
    need_am = {i["id"][6:] for i in req.get("items") or [] if str(i.get("id", "")).startswith("amend_")}
    for k in S:
        m = next((re.search(r"\backnowledge\w*\s+(?:receipt of\s+)?amendments?\s+([\d, and]+)", s, re.I) for s in S[k] if re.search(r"\backnowledge\w*\s+(?:receipt of\s+)?amendments?\s+\d", s, re.I)), None)
        if m and need_am:
            said = {f"{int(x):04d}" for x in re.findall(r"\d+", m.group(1))}
            if need_am - said: add("contradiction", "amend", (k, sorted(need_am - said)), f"This acknowledges amendment{'s' if len(said) > 1 else ''} {', '.join(sorted(said))}, but the solicitation also has {', '.join(sorted(need_am - said))}.", (title[k], m.group(0)), ("Solicitation", "Amendments " + ", ".join(sorted(need_am))), work(k), {"tab": "pack"})

    # ---- 13. the letter's claims about earlier jobs, against the records
    recs = " ".join(f"{p.get('project_name') or ''} {p.get('scope') or ''} {p.get('outcome') or ''} {p.get('work_performed') or ''}" for p in pps or []); one = [f"{p.get('scope') or ''} {p.get('outcome') or ''}" for p in pps or []]
    CLAIM = [(r"no change orders?|without (?:a )?change orders?", r"no change orders?|without (?:a )?change orders?"), (r"\b(?:on time|on schedule|ahead of schedule|days early|weeks early|finished early|on the promised date|early or on)\b", r"on time|on schedule|ahead of|early|before the (?:contract )?completion|before the first"),
             (r"no leaks?|without a leak", r"no leaks?"), (r"no (?:lost[- ]time |safety |recordable )?(?:injur|incident|accident)\w*", r"no (?:lost|safety|record|injur|incident|accident)"), (r"no unplanned outages?", r"no unplanned outages?"), (r"(?:within|under|on) (?:the )?(?:original )?(?:budget|contract value)", r"budget|contract value")]
    for k in own:
        if base[k] not in ("cover", "quote_letter"): continue
        for s in S[k]:
            if not re.search(r"\b(?:replaced|renovated|completed|finished|installed|repaired|built|restored|both|every|all|each)\b", s, re.I): continue
            # "renovated 7,400 square feet in 2024 and finished two weeks early", when the record for that job ends in January 2025
            for y in re.finditer(r"\bin (20\d\d) and (?:finished|completed|closed)\b", s, re.I):
                nums = set(re.findall(r"\b\d{1,3}(?:,\d{3})+\b|\b\d{4,}\b", s)) - {y.group(1)}
                job = next((p for p in pps or [] if nums & set(re.findall(r"\b\d{1,3}(?:,\d{3})+\b|\b\d{4,}\b", p.get("scope") or ""))), None); end = str((job or {}).get("end_date") or "")[:7]
                if job and re.match(r"20\d\d", end) and end[:4] != y.group(1): add("contradiction", "jobyear", (s, end), f"Your letter says this job finished in {y.group(1)}. Its project record ends in {end[:4]}.", (title[k], s), (job.get("project_name") or "Project record", f"Ends {end}"), work(k))
            many = bool(re.search(r"\b(?:both|all|every|each|always|never)\b", s, re.I)); hit = [(c.search(s).group(0), p) for c, p in ((re.compile(c, re.I), p) for c, p in CLAIM) if c.search(s)]
            for q, p in hit:
                n = sum(bool(re.search(p, x, re.I)) for x in one)
                if (many and one and n < (len(one) if re.search(r"\b(?:all|every|each|always|never)\b", s, re.I) else min(len(one), 2))) or (not many and n == 0): add("confirm", "record", (s, q), f"Your letter says \u201c{q}\u201d" + (f" about more than one job, but {'only ' + str(n) + ' of' if n else 'none of'} the project records you chose says{'s' if False else ''} so." if many and one else ", but no project record in this proposal says so.") + " Confirm it's true and you can back it up, or change it.", (title[k], s), ("Past projects", "; ".join(_cut(p_.get("outcome") or "no outcome recorded", 90) for p_ in (pps or [])[:3]) or "no project records chosen"), work(k, "why_us"), work("past_performance") if key_of("past_performance") else {"view": "library"})

    # ---- 14. price against the bonding the proposal states
    cap = float(cd.get("bonding_capacity") or 0)
    if total and cap and total > cap and re.search(r"\b(?:bid|performance|payment) (?:bond|guarantee)", notice, re.I): add("contradiction", "bond", (total, cap), f"Your price is {price_str(total)}, but your profile says you can bond {price_str(cap)} on one project.", ("Price Proposal", price_str(total)), ("Company profile", price_str(cap)), PRICE_GO, {"view": "company"})

    # ---- 14b. the answers against what the contractor said controls among the buyer's documents
    C = prop.get("_controls") or {}; ival = lambda k: int(re.match(r"\d+", C[k]["value"]).group(0)) if k in C and re.match(r"\d+", C[k]["value"]) else None
    p_, v_ = ival("pop"), ival("validity")
    if p_ and dur and dur > p_: add("contradiction", "ctlpop", (dur, p_), f"Your schedule takes {dur} calendar days. {C['pop']['label']} allows {p_}, and you said it controls.", ("Schedule answer", f"{dur} calendar days"), (C["pop"]["label"], C["pop"]["value"]), work("schedule", "duration"))
    if v_ and A.get("validity_days", "").isdigit() and int(A["validity_days"]) < v_: add("contradiction", "ctlval", (A["validity_days"], v_), f"Your offer is good for {A['validity_days']} days. {C['validity']['label']} asks for {v_}, and you said it controls.", ("Your answer", f"{A['validity_days']} days"), (C["validity"]["label"], C["validity"]["value"]), work("cover" if key_of("cover") else "quote_letter", "validity_days"))
    if "bid_deadline" in C and due:
        m = re.search(r"([A-Z][a-z]{2}) (\d{1,2}), (\d{4})", C["bid_deadline"]["value"]); from datetime import datetime as _dt
        d_ = _dt.strptime(m.group(0), "%b %d, %Y").date().isoformat() if m else ""
        if d_ and d_ != due: add("confirm", "ctldue", (d_, due), f"{C['bid_deadline']['label']} says offers are due {C['bid_deadline']['value']}, and you said it controls. " + (f"SAM.gov\u2019s response date in ConstructBid is still {_dl(due)}. It changes when SAM.gov does, and until then your reminders use the earlier record. Check the notice on SAM.gov." if prop.get("_sam") else f"ConstructBid still shows {_dl(due)}. Change the date on the opportunity so your reminders follow it."), (C["bid_deadline"]["label"], C["bid_deadline"]["value"]), ("Deadline shown", due), {"tab": "req", "opp_docs": True})

    # attended a visit that hasn't happened yet
    if A.get("site_visit_done", "").lower() in ("yes", "y", "true"):
        from app import events as _E2; from datetime import date as _dt2
        v = next((x["date"] for x in _E2.from_text(notice) if x["kind"] in ("site_visit", "pre_bid") and not x.get("cancelled")), "")
        if v and v > _dt2.today().isoformat(): add("contradiction", "visit", (v,), f"You answered that you attended the site visit, but the notice sets it for {_dl(v)}, which hasn't come yet.", ("Your answer", "Yes"), ("Notice", v), work("understanding", "site_visit_done"))

    elif key_of("compliance") or secs:                                # a mandatory visit nobody has said they attended can get the whole offer thrown out, so "ready" waits for an answer
        mv = next((i for i in req.get("items") or [] if i.get("cat") == "site_visit" and i.get("level") == "required"), None)
        if mv: add("confirm", "visitneed", (mv.get("quote") or "",), "The site visit is mandatory, and you haven't said you attended. An offer from a firm that wasn't there can be rejected.", ("Notice", mv.get("quote") or ""), None, work("understanding", "site_visit_done"))

    # a date the contractor has said no longer controls, still in the text or an answer
    from app import events as _E
    for t_ in ("bid_deadline", "site_visit", "finish_by", "questions"):
        if t_ not in C: continue
        iso = lambda v: (_E.p_date((re.search(_E.DPAT, v, re.I) or re.match("", "")).group(0)) if re.search(_E.DPAT, v, re.I) else None)
        old = {iso(v) for v in C[t_].get("others") or []} - {None, iso(C[t_]["value"])}
        for where, words_, go_ in [(title[k], " ".join(S[k]), work(k)) for k in S if base[k] not in ("compliance", "acknowledgments", "documents")] + [("Your answers", v, work("technical", k)) for k, v in A.items()]:
            for m in re.finditer(_E.DPAT, words_, re.I):
                if _E.p_date(m.group(0)) in old: add("contradiction", "ctlold", (t_, where, m.group(0)), f"{where} still says {m.group(0)}. {C[t_]['label']} changed that date to {C[t_]['value']}, and you said it controls.", (where, words_[max(0, m.start() - 90):m.end() + 40]), (C[t_]["label"], C[t_]["value"]), go_)

    # ---- 14c. the contractor's words against the solicitation's requirements and the contractor's own answers
    from app import against as AG
    AG.check(add, work, S, base, own, title, notice, A, cd, L, pps, nn, covers, PRICE_GO)

    # ---- 15. worth a look, never blocks
    nd = {}
    for k in own:
        for s in S[k]:
            for m in re.finditer(r"\b(\d{1,2})[- ](?:calendar |business )?days?'?\s+(?:written |advance |prior )*notice\b|\bnotice\s+(\d{1,2})\s+days\s+(?:before|in advance|ahead)", s, re.I): nd.setdefault(int(m.group(1) or m.group(2)), (title[k], s, k))
    if len(nd) > 1:
        lo, hi = min(nd), max(nd); add("advisory", "notice", (lo, hi), f"One place gives {lo} days' notice and another gives {hi}. Pick one.", nd[lo][:2], nd[hi][:2], work(nd[lo][2]), work(nd[hi][2]))
    st = next(((title[k], s, k) for k in own for s in S[k] if re.search(r"superintendent[^.]{0,40}on site at all times", s, re.I)), None); sh = next(((title[k], s) for k in own for s in S[k] if re.search(r"\b(?:evening|night|second|two) shifts?\b", s, re.I)), None)
    if st and sh and not re.search(r"\bshifts?\b|\bevenings?\b|\bnights?\b|\balternate\b|\bassistant\b", A.get("super_name", ""), re.I): add("confirm", "shift", (sh[1],), "You promise a superintendent on site at all times and also plan a second shift. Say who covers it.", st[:2], sh, work(st[2]))
    ok = set((prop.get("acks") or {}).get("checked") or []); why = (prop.get("acks") or {}).get("reasons") or {}
    for f in out: f["reason"] = why.get(f["id"]) or ""; f["answered"] = f["id"] in ok and (f["kind"] not in NEEDS_REASON or len(f["reason"].strip()) >= 8)
    return out


def cannot_check(rows=(), docs=()):
    """What these rules don't cover, said once and plainly."""
    out = [{"id": "u_sense", "kind": "unverifiable", "text": "Whether your method, crew and price would work on this site.", "a": None, "b": None, "go": None, "go2": None},
           {"id": "u_docs", "kind": "unverifiable", "text": "What is inside the files you uploaded: whether a form is filled in correctly, or a signature is valid.", "a": None, "b": None, "go": {"tab": "pack"}, "go2": None}]
    return out
