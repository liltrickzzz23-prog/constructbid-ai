"""Contract intelligence: descriptions, attachments, public notice analysis and private bid recommendations.

Two layers, never mixed:
1. NoticeAnalysis (public): built only from the SAM.gov notice, its description and its attachments.
   Cached by notice id + a hash of that content, and reused by every account that sees the notice.
   Never receives company data. Rebuilt only when the notice content changes (amendments, new files).
2. CompanyAnalysis (private): the public analysis compared with one company's profile. Cached per
   company and opportunity, keyed by a hash of both inputs. Never shared between accounts.

Accuracy rules enforced in code, not only in prompts:
- Every extracted requirement must cite a reviewed source (the notice description or a document with
  page). Items without a valid source are dropped.
- Documents that were not retrieved or could not be read are listed as such, so a review is never
  presented as complete when it wasn't.
- Recommendations cannot contain win probabilities; any sentence that does is removed.
"""
import os, re, io, json, uuid, html, asyncio
from datetime import datetime, timedelta
import httpx
from app.database import SessionLocal, Opportunity, NoticeAnalysis, CompanyAnalysis, AIUsage
from app import ingest as ING

PUBLIC_MODEL = os.environ.get("AI_PUBLIC_MODEL", "claude-haiku-5-5")
PRIVATE_MODEL = os.environ.get("AI_PRIVATE_MODEL", "claude-sonnet-5-5")
# USD per million tokens (input, output), from the Claude pricing page. Haiku 5.5 is priced higher for prompts over 100K tokens.
PRICES = {"claude-haiku-5-5": ((0.10, 0.50), (0.50, 2.50)), "claude-sonnet-5-5": ((2.0, 10.0), (2.0, 10.0))}
MAX_DOCS = int(os.environ.get("AI_MAX_DOCS", "6"))
MAX_DOC_BYTES = 15 * 1024 * 1024
MAX_CHARS_PER_DOC = 60_000          # about 15K tokens
MAX_TOTAL_CHARS = 300_000           # about 75K tokens, keeps the public analysis under Haiku's 100K price tier
MONTHLY_BUDGET = float(os.environ.get("AI_MONTHLY_BUDGET_USD", "50"))
COMPANY_DAILY_ANALYSES = int(os.environ.get("AI_COMPANY_DAILY_LIMIT", "60"))

def cost_usd(model, tin, tout):
    tiers = PRICES.get(model, ((3.0, 15.0), (3.0, 15.0)))
    pin, pout = tiers[1] if tin > 100_000 else tiers[0]
    return round(tin / 1e6 * pin + tout / 1e6 * pout, 6)

class BudgetExceeded(Exception): pass

def month_spent(se):
    """This month's AI spend, including reservations for calls still in flight."""
    start = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    from sqlalchemy import func
    return se.query(func.coalesce(func.sum(AIUsage.cost_usd), 0)).filter(AIUsage.created_at >= start).scalar() or 0

def check_budget(se, company_id=None, extra=0.0):
    if os.environ.get("AI_ENABLED", "1") != "1": raise BudgetExceeded("AI features are turned off.")
    spent = month_spent(se)
    if spent >= MONTHLY_BUDGET or spent + extra > MONTHLY_BUDGET: raise BudgetExceeded(f"Monthly AI budget of ${MONTHLY_BUDGET:.0f} reached.")
    if company_id:
        n = se.query(AIUsage).filter(AIUsage.company_id == company_id, AIUsage.kind == "company_analysis",
                                     AIUsage.created_at >= datetime.utcnow() - timedelta(days=1)).count()
        if n >= COMPANY_DAILY_ANALYSES: raise BudgetExceeded("Daily analysis limit reached for this account. Try again tomorrow.")

def log_usage(se, company_id, kind, model, tin, tout):
    c = cost_usd(model, tin, tout)
    se.add(AIUsage(id=uuid.uuid4().hex[:16], company_id=company_id, kind=kind, model=model, input_tokens=tin, output_tokens=tout, cost_usd=c))
    return c

# ---- Budget guard: every model call in the app goes through ai_post.
# Before a call, its worst-case cost (prompt size + the full output allowance, at the higher price tier) is reserved
# as a row in ai_usage, under a lock: an asyncio lock in this process and a Postgres advisory lock across processes.
# A call is refused if this month's spend plus all reservations plus its own worst case would pass the cap, so
# simultaneous requests and background jobs cannot overrun it. After the call the row is set to the actual cost;
# a failed call removes it.
_BUDGET_LOCK = asyncio.Lock()
_ADVISORY_KEY = 724001

def worst_cost(model, body):
    chars = len(json.dumps(body.get("messages", []))) + len(body.get("system") or "")
    tin = chars // 3 + 50                                     # fewer than 3 characters per token is rare
    tiers = PRICES.get(model, ((3.0, 15.0), (3.0, 15.0)))
    pin, pout = max(tiers[0][0], tiers[1][0]), max(tiers[0][1], tiers[1][1])
    return round(tin / 1e6 * pin + int(body.get("max_tokens", 4096)) / 1e6 * pout, 6)

async def reserve(company_id, kind, model, worst, per_company=False, se_=None):
    async with _BUDGET_LOCK:
        se = se_ or SessionLocal()
        try:
            if se.bind.dialect.name == "postgresql":
                from sqlalchemy import text as _t
                se.execute(_t("SELECT pg_advisory_xact_lock(:k)"), {"k": _ADVISORY_KEY})
            check_budget(se, company_id if per_company else None, extra=worst)
            rid = "rsv" + uuid.uuid4().hex[:13]
            se.add(AIUsage(id=rid, company_id=company_id, kind="reserved:" + kind, model=model, input_tokens=0, output_tokens=0, cost_usd=worst,
                           created_at=datetime.utcnow()))
            se.commit()                                       # releases the advisory lock
            return rid
        finally:
            if se_ is None: se.close()

def settle(rid, kind, model, tin, tout, se_=None):
    se = se_ or SessionLocal()
    try:
        row = se.get(AIUsage, rid)
        if row is not None:
            if tin is None: se.delete(row)
            else: row.kind = kind; row.input_tokens = tin; row.output_tokens = tout; row.cost_usd = cost_usd(model, tin, tout)
            se.commit()
    finally:
        if se_ is None: se.close()

class _Resp:
    def __init__(self, status_code, data, text): self.status_code = status_code; self._d = data; self.text = text
    def json(self): return self._d

async def ai_post(body, company_id=None, kind="other", timeout=120, per_company=False, se=None):
    """The only way the app calls the model. Raises BudgetExceeded when the cap would be passed."""
    key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not key: raise RuntimeError("AI not configured")
    model = body.get("model", "")
    rid = await reserve(company_id, kind, model, worst_cost(model, body), per_company, se)
    try:
        async with httpx.AsyncClient(timeout=timeout) as c:
            r = await c.post("https://api.anthropic.com/v1/messages",
                             headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"}, json=body)
        d = r.json() if r.status_code == 200 else {}
        u = d.get("usage") or {}
        if r.status_code == 200: settle(rid, kind, model, int(u.get("input_tokens", 0)), int(u.get("output_tokens", 0)), se)
        else: settle(rid, kind, model, None, None, se)
        return _Resp(r.status_code, d, (getattr(r, "text", "") or "")[:500])
    except BaseException:
        settle(rid, kind, model, None, None, se); raise

async def call_claude(prompt, model, max_tokens=2000, system=None, company_id=None, kind="other", se=None):
    body = {"model": model, "max_tokens": max_tokens, "messages": [{"role": "user", "content": prompt}]}
    if system: body["system"] = system
    r = await ai_post(body, company_id, kind, per_company=kind == "company_analysis", se=se)
    if r.status_code != 200: raise RuntimeError(f"AI error {r.status_code}: {r.text[:200]}")
    d = r.json(); u = d.get("usage") or {}
    txt = "".join(b.get("text", "") for b in d.get("content", []) if b.get("type") == "text")
    return txt, int(u.get("input_tokens", 0)), int(u.get("output_tokens", 0))

def parse_json(txt):
    m = re.search(r"\{.*\}", txt or "", re.S)
    if not m: raise ValueError("No JSON in model output")
    return json.loads(m.group(0))

REPAIR_PROMPT = """The text below was meant to be one JSON object but it is not valid JSON (for example, an unescaped quote
inside a string, a missing comma, or a cut-off ending). Return the same content as one valid JSON object. Do not add,
remove or change any facts. Escape double quotes inside strings. Return only the JSON.

{broken}"""

async def call_claude_json(prompt, model, max_tokens=2000, company_id=None, kind="other", se=None):
    """Call the model and parse JSON. Real notice text sometimes produces malformed JSON (quotes inside quoted
    contract language); one repair pass fixes the format without changing content. Returns (data, tokens_in, tokens_out)."""
    txt, tin, tout = await call_claude(prompt, model, max_tokens, company_id=company_id, kind=kind, se=se)
    try:
        return parse_json(txt), tin, tout
    except (ValueError, json.JSONDecodeError):
        fixed, tin2, tout2 = await call_claude(REPAIR_PROMPT.format(broken=(txt or "")[:30000]), model, max_tokens, company_id=company_id, kind=kind, se=se)
        return parse_json(fixed), tin + tin2, tout + tout2

# ---------------- Retrieval ----------------

def html_to_text(s):
    s = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</div>|</tr>", "\n", s or "")
    s = re.sub(r"<[^>]+>", " ", s); s = html.unescape(s)
    s = re.sub(r"[ \t]+", " ", s); s = re.sub(r"\n\s*\n+", "\n\n", s)
    return s.strip()

async def fetch_description(client, url, api_key):
    """SAM.gov stores descriptions behind a link that needs an API key."""
    if not url.startswith("http"): return url, "fetched"
    if not api_key: return None, "no_key"
    try:
        r = await client.get(url, params={"api_key": api_key})
    except Exception as e:
        return None, f"error: {str(e)[:80]}"
    if r.status_code in (401, 403): return None, "key_rejected"
    if r.status_code == 404: return None, "unavailable"
    if r.status_code != 200: return None, f"error: HTTP {r.status_code}"
    try: body = r.json().get("description", "")
    except Exception: body = r.text
    text = html_to_text(body)
    return (text or None), ("fetched" if text else "empty")

def _filename(resp, url):
    cd = resp.headers.get("content-disposition", "")
    m = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)', cd)
    return (m.group(1) if m else url.rstrip("/").split("/")[-2 if url.endswith("download") else -1])[:120]

def extract_text(name, data, ctype):
    """Returns (pages, note). pages = list of page texts. Unsupported formats return ([], reason)."""
    low = name.lower()
    try:
        if low.endswith(".pdf") or "pdf" in ctype:
            from pypdf import PdfReader
            rd = PdfReader(io.BytesIO(data))
            pages = [(p.extract_text() or "") for p in rd.pages]
            if not any(t.strip() for t in pages): return [], "scanned PDF with no text layer (needs OCR)"
            return pages, ""
        if low.endswith(".docx") or "wordprocessingml" in ctype:
            import docx
            d = docx.Document(io.BytesIO(data))
            paras = [p.text for p in d.paragraphs]
            for t in d.tables:
                for row in t.rows: paras.append(" | ".join(c.text for c in row.cells))
            text = "\n".join(paras)
            return [text[i:i + 3000] for i in range(0, len(text), 3000)] or [""], "Word file, page numbers approximated by section"
        if low.endswith((".txt", ".csv")) or ctype.startswith("text/"):
            text = data.decode("utf-8", "ignore")
            return [text[i:i + 3000] for i in range(0, len(text), 3000)], ""
    except Exception as e:
        return [], f"could not read file: {str(e)[:80]}"
    return [], "file type not supported yet (" + (low.rsplit(".", 1)[-1] if "." in low else ctype or "unknown") + ")"

async def fetch_documents(client, links, api_key):
    docs = []
    for i, url in enumerate(links or []):
        if i >= MAX_DOCS:
            docs.append({"name": f"Attachment {i+1}", "url": url, "status": "not_reviewed", "note": f"Only the first {MAX_DOCS} attachments are reviewed"}); continue
        entry = {"name": f"Attachment {i+1}", "url": url}
        if not re.match(r"^https://(sam\.gov|api\.sam\.gov|beta\.sam\.gov)/", url or ""):
            docs.append({**entry, "status": "not_reviewed", "note": "not a SAM.gov file link"}); continue
        try:
            r = await client.get(url, follow_redirects=True)
            if r.status_code in (401, 403) and api_key:
                r = await client.get(url, params={"api_key": api_key}, follow_redirects=True)
        except Exception as e:
            docs.append({**entry, "status": "failed", "note": str(e)[:80]}); continue
        if r.status_code != 200:
            docs.append({**entry, "status": "failed", "note": f"HTTP {r.status_code}"}); continue
        entry["name"] = _filename(r, url)
        if len(r.content) > MAX_DOC_BYTES:
            docs.append({**entry, "status": "not_reviewed", "note": "file larger than 15 MB"}); continue
        pages, note = extract_text(entry["name"], r.content, r.headers.get("content-type", ""))
        if not pages:
            docs.append({**entry, "status": "unreadable", "note": note}); continue
        docs.append({**entry, "status": "reviewed", "pages": pages, "page_count": len(pages), "note": note})
    return docs

def build_source_text(description, docs):
    """Concatenate sources with markers the model must cite. Truncation is recorded per document."""
    parts = []; total = 0
    if description:
        d = description[:MAX_CHARS_PER_DOC]
        parts.append(f"=== SOURCE: Notice description ===\n{d}"); total += len(d)
    for doc in docs:
        if doc.get("status") != "reviewed": continue
        used = 0; out = [f"=== SOURCE: {doc['name']} ==="]
        for i, p in enumerate(doc["pages"], 1):
            if used + len(p) > MAX_CHARS_PER_DOC or total + len(p) > MAX_TOTAL_CHARS:
                doc["status"] = "partially_reviewed"; doc["note"] = (doc.get("note") + "; " if doc.get("note") else "") + f"reviewed pages 1 to {i-1} of {doc['page_count']}"
                break
            out.append(f"[Page {i}]\n{p}"); used += len(p); total += len(p)
        doc["pages_reviewed"] = sum(1 for x in out if x.startswith("[Page"))
        parts.append("\n".join(out))
    return "\n\n".join(parts)

REQ_CATEGORIES = ["magnitude", "bonding", "site_visit", "registration_deadline", "questions_deadline", "submission_instructions",
                  "certifications", "past_performance", "duration", "wage_determination", "insurance", "evaluation_criteria", "other"]

PUBLIC_PROMPT = """You are extracting facts from a U.S. federal contract notice for small construction contractors.
Use ONLY the sources below. Do not use outside knowledge, do not guess, do not fill gaps.

Notice fields from SAM.gov:
{fields}

Sources:
{sources}

Return only JSON with this shape:
{{
 "display_title": "Short plain-English title, max 70 characters, no solicitation numbers or internal codes. Keep the facility and work type.",
 "summary": {{
   "what": "1-2 sentences: what the government wants done",
   "where": "Place of work as stated in the sources, or null",
   "scope": "2-4 sentences on the scope of work, as stated",
   "next_step": "One sentence on what a contractor should do next, consistent with the procurement stage"
 }},
 "key_dates": [{{"label": "...", "date": "as written in the source", "source": "..."}}],
 "requirements": [{{"category": one of {cats}, "text": "the requirement in plain English, faithful to the source", "quote": "short exact quote from the source, max 25 words", "source": "Notice description" or the exact document name, "page": page number or null}}],
 "not_found": [categories from the list above that you looked for but the sources do not state]
}}
Rules: Every requirement and date must have a source and a quote from that source. If the sources state an estimated value or magnitude range, put it under category "magnitude" exactly as written. If something is not stated, list its category in not_found instead of guessing."""

def _norm_quote(t):
    """Compare quotes ignoring case, spacing, curly vs straight quotes and dash style; nothing else."""
    t = str(t or "").replace("\u2018", "'").replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"')
    t = re.sub(r"[\u2010-\u2015]", "-", t)
    return " ".join(t.lower().split())

def verify_quote(item, description, docs):
    """True only if the quote appears in the cited source (on the cited page, when one is given)."""
    q = _norm_quote(item.get("quote"))
    if not q: return False
    src = item.get("source")
    if src == "Notice description": return q in _norm_quote(description)
    for d in docs:
        if d.get("name") != src: continue
        pages = d.get("pages") or []
        if item.get("page") not in (None, ""):
            try: return q in _norm_quote(pages[int(item["page"]) - 1])
            except Exception: return False
        return any(q in _norm_quote(p) for p in pages)
    return False

def validate_public(data, docs, has_description, description=""):
    names = {d["name"]: d for d in docs if d.get("status") in ("reviewed", "partially_reviewed")}
    ok_sources = set(names) | ({"Notice description"} if has_description else set())
    def valid(item):
        src = item.get("source")
        if src not in ok_sources: return False
        if src in names and item.get("page") not in (None, ""):
            try: return 1 <= int(item["page"]) <= names[src].get("pages_reviewed", 0)
            except Exception: return False
        return True
    reqs = [r for r in data.get("requirements", []) if isinstance(r, dict) and r.get("text") and r.get("category") in REQ_CATEGORIES and valid(r)]
    unverified = 0
    for r in reqs:
        # A quote is shown as a quote only if it is found word for word in its cited source. Otherwise it is kept as
        # a labeled summary (the plain-English "text" already says what the source says) and the quote is removed.
        if r.get("quote") and not verify_quote(r, description, docs):
            r.pop("quote"); r["quote_status"] = "summary"; unverified += 1
        elif r.get("quote"):
            r["quote_status"] = "verified"
    data["unverified_quotes"] = unverified
    dates = [d for d in data.get("key_dates", []) if isinstance(d, dict) and d.get("date") and valid(d)]
    dropped = len(data.get("requirements", [])) - len(reqs) + len(data.get("key_dates", [])) - len(dates)
    data["requirements"] = reqs; data["key_dates"] = dates; data["dropped_unsourced"] = dropped
    t = (data.get("display_title") or "").strip()
    data["display_title"] = t[:80] if t else None
    data["not_found"] = [c for c in data.get("not_found", []) if c in REQ_CATEGORIES]
    return data

def notice_fields(o):
    st = ING.STAGES[ING.stage_key(o.sam_type, o.title)]
    return json.dumps({"title": o.title, "type": o.sam_type, "stage_meaning": st["means"], "agency": o.agency,
        "solicitation_number": o.sam_sol_number, "posted": o.sam_posted_date, "response_deadline": o.response_deadline_raw or o.due_date or None,
        "set_aside": o.set_aside, "naics": o.naics, "psc": o.psc_code, "place_of_performance": {"city": o.pop_city, "state": o.pop_state or o.location, "zip": o.pop_zip},
        "award_amount_listed": o.value or None}, indent=1)

async def ensure_public_analysis(se, opp, api_key, force=False):
    """Fetch description and attachments if needed, then build or reuse the shared notice analysis."""
    if not opp.description_text and opp.sam_notice_id:
        # The daily SAM.gov file already carries the full description for most notices; use that before asking the API.
        from app.database import PublicNotice
        pn = se.get(PublicNotice, opp.sam_notice_id)
        if pn and (pn.description_text or "").strip():
            opp.description_text = pn.description_text; opp.description_status = "fetched"
    async with httpx.AsyncClient(timeout=60) as client:
        if not opp.description_text and (opp.description_status in (None, "pending", "no_key", "key_rejected") or force):
            text, status = await fetch_description(client, opp.scope or "", api_key)
            opp.description_text = text; opp.description_status = status
        h = ING.content_hash(opp.sam_notice_id, opp.description_text, json.dumps(opp.resource_links or []), opp.due_date, opp.sam_type)
        aid = f"{opp.sam_notice_id or opp.id}:{h}"
        cached = se.query(NoticeAnalysis).filter(NoticeAnalysis.id == aid).first()
        if cached and cached.status in ("done", "partial") and not force: return cached
        check_budget(se)
        docs = await fetch_documents(client, opp.resource_links or [], api_key)
    sources = build_source_text(opp.description_text, docs)
    doc_report = [{k: d.get(k) for k in ("name", "url", "status", "note", "page_count", "pages_reviewed")} for d in docs]
    if not sources.strip():
        data = {"summary": None, "requirements": [], "key_dates": [], "documents": doc_report, "description_status": opp.description_status,
                "not_found": [], "reason": "No description or readable documents were available, so no summary was generated."}
        na = cached or NoticeAnalysis(id=aid, notice_id=opp.sam_notice_id, content_hash=h)
        na.status = "failed"; na.data = data; na.model = ""
        if not cached: se.add(na)
        return na
    prompt = PUBLIC_PROMPT.format(fields=notice_fields(opp), sources=sources, cats=json.dumps(REQ_CATEGORIES))
    raw, tin, tout = await call_claude_json(prompt, PUBLIC_MODEL, 4000, kind="notice_analysis", se=se)
    data = validate_public(raw, docs, bool(opp.description_text), opp.description_text or "")
    data["documents"] = doc_report; data["description_status"] = opp.description_status
    attachments_known = opp.resource_links is not None   # None: the notice came from the daily file, which has no attachment list
    if not attachments_known:
        data["attachments_note"] = "Attachments on SAM.gov were not reviewed. This summary is based on the notice description only. Open the notice on SAM.gov to check its attachments."
    complete = attachments_known and all(d["status"] == "reviewed" for d in doc_report) and opp.description_status == "fetched"
    c = cost_usd(PUBLIC_MODEL, tin, tout)          # already recorded by ai_post
    na = cached or NoticeAnalysis(id=aid, notice_id=opp.sam_notice_id, content_hash=h)
    na.status = "done" if complete else "partial"; na.data = data; na.model = PUBLIC_MODEL
    na.input_tokens = tin; na.output_tokens = tout; na.cost_usd = c; na.created_at = datetime.utcnow()
    if not cached: se.add(na)
    return na

PRIVATE_PROMPT = """You advise a small construction contractor on whether a federal opportunity deserves a closer look.
Use only the company profile and the verified notice analysis below. Do not invent requirements, values or qualifications.
Never estimate a chance, probability or odds of winning.

Company profile:
{profile}

Rule-based Fit Score: {score}/100 (a profile match, not a win probability). Score reasons: {reasons}

Verified notice analysis (from SAM.gov and its documents):
{public}

Return only JSON:
{{
 "verdict": one of "Worth a closer look", "Possible, with gaps to check", "Probably not a fit",
 "headline": "One sentence a busy owner can read in 5 seconds",
 "why_it_matches": ["specific reasons tied to the company's services, NAICS, certifications or location"],
 "strengths": ["..."],
 "eligibility_concerns": ["set-aside, size, certification or registration issues stated in the sources"],
 "missing_qualifications": ["requirements in the sources the profile does not show"],
 "geography": "one sentence",
 "bonding": "one sentence; say if bonding or value is not stated",
 "risks": ["..."],
 "to_verify": ["facts the sources don't settle"],
 "next_action": "one concrete next step"
}}
If the profile doesn't mention something, say it's unknown rather than assuming the company lacks it."""

PROB_RE = re.compile(r"\d{1,3}\s?%\s*(chance|probab|likel|odds)|(chance|chances|probability|odds|likelihood)\s+(of|to)\s+(winning|win|being awarded|award)\s+(is|are|at|around|about|of|looks?)\b|\b(good|high|strong|low|decent|solid)\s+(odds|chance|chances)\s+(of|to)\s+win|\blikely to win\b", re.I)

def scrub_probabilities(obj):
    if isinstance(obj, str):
        sents = re.split(r"(?<=[.!?])\s+", obj)
        kept = [s for s in sents if not PROB_RE.search(s)]
        return " ".join(kept)
    if isinstance(obj, list): return [x for x in (scrub_probabilities(i) for i in obj) if x]
    if isinstance(obj, dict): return {k: scrub_probabilities(v) for k, v in obj.items()}
    return obj

VERDICTS = ("Worth a closer look", "Possible, with gaps to check", "Probably not a fit")

async def ensure_company_analysis(se, company, opp, public, score, force=False):
    profile = {k: company.get(k) for k in ("name", "services", "certifications", "naics", "regions", "bonding_capacity")}
    pub = {k: public.data.get(k) for k in ("summary", "requirements", "key_dates", "not_found")} if public and public.data else {}
    h = ING.content_hash(json.dumps(profile, sort_keys=True), json.dumps(pub, sort_keys=True), score.get("score"))
    cid = company["id"]
    cached = se.query(CompanyAnalysis).filter(CompanyAnalysis.company_id == cid, CompanyAnalysis.opportunity_id == opp.id).first()
    if cached and cached.input_hash == h and not force: return cached
    check_budget(se, cid)
    prompt = PRIVATE_PROMPT.format(profile=json.dumps(profile), score=score.get("score"), reasons="; ".join(score.get("reasons", [])),
                                   public=json.dumps(pub)[:40000] if pub else "No document analysis available. Only the notice fields are known: " + notice_fields(opp))
    raw, tin, tout = await call_claude_json(prompt, PRIVATE_MODEL, 2000, company_id=cid, kind="company_analysis", se=se)
    data = scrub_probabilities(raw)
    if data.get("verdict") not in VERDICTS: data["verdict"] = "Possible, with gaps to check"
    c = cost_usd(PRIVATE_MODEL, tin, tout)          # already recorded by ai_post
    ca = cached or CompanyAnalysis(id=uuid.uuid4().hex[:16], company_id=cid, opportunity_id=opp.id)
    ca.input_hash = h; ca.data = data; ca.model = PRIVATE_MODEL; ca.input_tokens = tin; ca.output_tokens = tout; ca.cost_usd = c
    ca.created_at = datetime.utcnow()
    if not cached: se.add(ca)
    return ca
