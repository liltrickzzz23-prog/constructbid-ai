"""Central SAM.gov data sync, monitoring and alerts.

Source: SAM.gov's official public Contract Opportunities extract (Data Services), published daily and
downloadable without an account. Each public notice is stored once in public_notices and matched to each
company's profile. Company opportunities, statuses, notes and checklists stay private per account.

Every run is recorded in sync_runs. A run that works and finds nothing new is `success_zero`, never `failed`.
Credentials never appear in logs, errors or the interface (see redact()).
"""
import os, re, io, csv, uuid, json, asyncio, tempfile, time, threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, date
import httpx
import hashlib
from app.database import SessionLocal, PublicNotice, SyncRun, AdminAlert, Company, Opportunity, CompanySync

class _Ing:
    """Small helpers (the full versions live in the redesign's ingest module)."""
    SA_MAP = {"SBA":"Small Business","SBP":"Small Business","8A":"8(a)","8AN":"8(a)","HZC":"HUBZone","HZS":"HUBZone","SDVOSBC":"SDVOSB","SDVOSBS":"SDVOSB","VOSBC":"VOSB","VOSBS":"VOSB","WOSB":"WOSB","WOSBSS":"WOSB","EDWOSB":"EDWOSB","EDWOSBSS":"EDWOSB","NONE":"Full & Open","":"Full & Open"}
    @staticmethod
    def parse_deadline(raw):
        if not raw: return "", ""
        for f in ("%Y-%m-%d", "%m/%d/%Y"):
            try: return datetime.strptime(raw[:10], f).strftime("%Y-%m-%d"), raw
            except ValueError: pass
        return "", raw
    @staticmethod
    def content_hash(*parts):
        h = hashlib.sha256()
        for p in parts: h.update(str(p or "").encode("utf-8", "ignore")); h.update(b"\x00")
        return h.hexdigest()[:24]
    @staticmethod
    def group_key(o):
        sol = re.sub(r"[^A-Z0-9]", "", (o.get("sam_sol_number") or "").upper())
        return f"sol:{sol}" if sol else f"nid:{o.get('sam_notice_id')}"
ING = _Ing

EXTRACT_URL = os.environ.get("SAM_EXTRACT_URL",
    "https://sam.gov/api/prod/fileextractservices/v1/api/download/Contract%20Opportunities/datagov/ContractOpportunitiesFullCSV.csv?privacy=Public")
STALE_HOURS = float(os.environ.get("SYNC_STALE_HOURS", "30"))      # admin alert threshold
CUSTOMER_STALE_HOURS = float(os.environ.get("CUSTOMER_STALE_HOURS", "36"))
SOURCE_STALE_HOURS = float(os.environ.get("SOURCE_STALE_HOURS", "40"))          # SAM.gov's file itself not updated
CUSTOMER_SOURCE_STALE_HOURS = float(os.environ.get("CUSTOMER_SOURCE_STALE_HOURS", "50"))
KEY_ROTATE_DAYS = 90
# Store every notice (about 220 MB today) or only notices in NAICS codes some customer uses (default; about a fifth of that).
STORE_ALL = os.environ.get("STORE_ALL_NOTICES", "") == "1"
_extract_lock = asyncio.Lock()

# ---------------- Heavy work off the event loop ----------------
# Reading SAM.gov's file and matching a company take seconds of pure CPU. On the event loop that stops every page for
# every visitor, so both run in their own small thread pools. Rules that keep this safe:
#  - each job opens and closes its OWN database session inside the thread; a session is never used from two threads
#  - one import thread (imports are already one at a time) and a few matching threads, so connections stay bounded
#  - one match at a time for each company, so two can never add the same notice twice
_import_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="sam-import")
_match_pool = ThreadPoolExecutor(max_workers=int(os.environ.get("MATCH_THREADS", "3")), thread_name_prefix="match")
_match_locks = {}
_match_locks_guard = threading.Lock()

async def in_import_thread(fn, *args, **kw):
    """Run fn(session, ...) in the import thread with a session of its own."""
    def job():
        se = SessionLocal()
        try: return fn(se, *args, **kw)
        except BaseException: se.rollback(); raise
        finally: se.close()
    return await asyncio.get_running_loop().run_in_executor(_import_pool, job)

async def match_company_off_loop(cd, score):
    """match_company in a worker thread: own session, one at a time per company, committed before the next one starts."""
    with _match_locks_guard: lock = _match_locks.setdefault(cd["id"], threading.Lock())
    def job():
        with lock:
            se = SessionLocal()
            try: return match_company(se, cd, score)
            except BaseException: se.rollback(); raise
            finally: se.close()
    return await asyncio.get_running_loop().run_in_executor(_match_pool, job)

def redact(s):
    s = str(s or "")
    s = re.sub(r"(api_key|apikey|key|token|password)=([^&\s\"']+)", r"\1=[redacted]", s, flags=re.I)
    s = re.sub(r"SAM-[0-9a-f-]{20,}", "[redacted]", s, flags=re.I)
    return s[:400]

def env_label():
    """STAGING or PRODUCTION, shown in every alert so the two are never confused."""
    v = os.environ.get("ALERT_ENV", "").strip().upper()
    if v: return v
    return "STAGING" if os.environ.get("COPY_TARGET_IS_PREVIEW") == "1" else "PRODUCTION"

def classify(exc=None, status=None):
    if status in (401, 403): return "auth"
    if status == 429: return "rate_limit"
    if status and status >= 500: return "http"
    if isinstance(exc, (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError)): return "network"
    if isinstance(exc, (csv.Error, UnicodeError, ValueError, KeyError)): return "parse"
    return "other" if exc or status else None

def start_run(se, kind, trigger="scheduled"):
    r = SyncRun(id=uuid.uuid4().hex[:16], kind=kind, trigger=trigger, status="running", started_at=datetime.utcnow(), counts={})
    se.add(r); se.commit(); return r

def finish_run(se, run, ok, counts=None, error_kind=None, error_detail=None, new_count_key="new"):
    run.finished_at = datetime.utcnow(); run.counts = counts or {}
    if ok: run.status = "success" if (counts or {}).get(new_count_key, 0) or (counts or {}).get("updated", 0) else "success_zero"
    else: run.status = "failed"; run.error_kind = error_kind or "other"; run.error_detail = redact(error_detail)
    se.commit()

# ---------------- Alerts ----------------

async def alert(se, kind, message, dedupe_hours=12):
    """Record an admin alert and email it when ADMIN_ALERT_EMAIL and an email key are set. Deduplicated per kind.
    ALERT_RESEND_API_KEY (alerts only) is preferred so an environment can send alerts without enabling any other email."""
    since = datetime.utcnow() - timedelta(hours=dedupe_hours)
    if se.query(AdminAlert).filter(AdminAlert.kind == kind, AdminAlert.created_at >= since).first(): return False
    a = AdminAlert(id=uuid.uuid4().hex[:16], kind=kind, message=redact(message), delivered="log")
    se.add(a); se.commit()
    print(f"[ALERT] {kind}: {a.message}")
    rk = os.environ.get("ALERT_RESEND_API_KEY") or os.environ.get("RESEND_API_KEY", ""); to = os.environ.get("ADMIN_ALERT_EMAIL", "")
    if rk and to:
        try:
            async with httpx.AsyncClient(timeout=20) as c:
                r = await c.post("https://api.resend.com/emails", headers={"Authorization": f"Bearer {rk}"},
                    json={"from": os.environ.get("ALERT_FROM", "ConstructBid Alerts <onboarding@resend.dev>"), "to": [to],
                          "subject": f"[{env_label()}] ConstructBid data alert: {kind.replace('_', ' ')}",
                          "text": f"Environment: {env_label()}\n\n{a.message}"})
            a.delivered = "email" if r.status_code < 300 else f"failed ({r.status_code})"
        except Exception as e:
            a.delivered = f"failed ({classify(e) or 'other'})"
        se.commit()
    return True

# ---------------- Extract download and parsing ----------------

MIN_ROWS = int(os.environ.get("EXTRACT_MIN_ROWS", "20000"))          # SAM.gov's file has ~70,000+ active notices
REJECT_BELOW = 0.5      # fewer than half of the last good file's rows: reject the whole file
NO_DEACTIVATE_BELOW = 0.9   # between 50% and 90%: add and update, but don't mark anything inactive
MAX_PARSE_ERROR_RATE = 0.01
REQUIRED_COLUMNS = ("notice_id", "title", "naics", "deadline", "posted", "type", "active")

async def download_extract(path, retries=3):
    """Stream the daily file to disk. Retries network errors, 5xx and 429 with backoff.
    A download that ends early (fewer bytes than the server announced) counts as a failed attempt."""
    last = None
    for attempt in range(1, retries + 1):
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(60, read=300), follow_redirects=True) as c:
                async with c.stream("GET", EXTRACT_URL) as r:
                    if r.status_code != 200:
                        last = ("http" if r.status_code != 429 else "rate_limit", f"HTTP {r.status_code}", r.status_code)
                        if r.status_code in (429,) or r.status_code >= 500: raise httpx.HTTPStatusError("retry", request=r.request, response=r)
                        return False, attempt, last
                    lm = r.headers.get("last-modified"); cl = r.headers.get("content-length")
                    with open(path, "wb") as f:
                        async for chunk in r.aiter_bytes(1 << 20): f.write(chunk)
                    size = os.path.getsize(path)
                    if cl and cl.isdigit() and int(cl) != size:
                        last = ("network", f"Incomplete download: {size} of {cl} bytes", None)
                        raise httpx.ReadError("incomplete")
                    return True, attempt, {"last_modified": lm, "bytes": size}
        except httpx.HTTPStatusError:
            pass
        except Exception as e:
            if not (last and last[1].startswith("Incomplete")): last = (classify(e) or "network", str(e), None)
        await asyncio.sleep(min(60, 5 * 2 ** attempt))
    return False, retries, last

def _norm(h): return re.sub(r"[^a-z0-9]", "", (h or "").lower())

COLS = {"noticeid": "notice_id", "title": "title", "sol": "sol", "solicitationnumber": "sol", "departmentindagency": "dept", "department": "dept",
        "subtier": "subtier", "office": "office", "posteddate": "posted", "type": "type", "basetype": "base_type", "archivetype": "archive_type",
        "archivedate": "archive_date", "setasidecode": "sa_code", "setaside": "sa_desc", "responsedeadline": "deadline", "naicscode": "naics",
        "classificationcode": "psc", "popcity": "pop_city", "popstate": "pop_state", "popzip": "pop_zip", "popcountry": "pop_country",
        "active": "active", "award": "award_amount", "awardamount": "award_amount", "awardnumber": "award_number", "awarddate": "award_date",
        "awardee": "awardee", "primarycontacttitle": "pc_title", "primarycontactfullname": "pc_name", "primarycontactemail": "pc_email",
        "primarycontactphone": "pc_phone", "secondarycontacttitle": "sc_title", "secondarycontactfullname": "sc_name",
        "secondarycontactemail": "sc_email", "secondarycontactphone": "sc_phone", "link": "link", "additionalinfolink": "info_link",
        "description": "description"}

def open_text(path):
    with open(path, "rb") as f: head = f.read(1 << 20)
    try: head.decode("utf-8"); enc = "utf-8-sig"
    except UnicodeDecodeError: enc = "cp1252"
    return open(path, "r", encoding=enc, errors="replace", newline="")

# First three digits of a ZIP code -> state (USPS prefix allocation). Used only when SAM.gov leaves the place-of-performance
# state blank but gives the ZIP code, which is how most notices without a state arrive. Military (AA/AE/AP) prefixes map to nothing.
_ZIP3 = [(5, 5, "NY"), (6, 7, "PR"), (8, 8, "VI"), (9, 9, "PR"), (10, 27, "MA"), (28, 29, "RI"), (30, 38, "NH"), (39, 49, "ME"),
         (50, 54, "VT"), (55, 55, "MA"), (56, 59, "VT"), (60, 69, "CT"), (70, 89, "NJ"), (100, 149, "NY"), (150, 196, "PA"),
         (197, 199, "DE"), (200, 200, "DC"), (201, 201, "VA"), (202, 205, "DC"), (206, 219, "MD"), (220, 246, "VA"), (247, 268, "WV"),
         (270, 289, "NC"), (290, 299, "SC"), (300, 319, "GA"), (320, 339, "FL"), (341, 349, "FL"), (350, 369, "AL"), (370, 385, "TN"),
         (386, 397, "MS"), (398, 399, "GA"), (400, 427, "KY"), (430, 459, "OH"), (460, 479, "IN"), (480, 499, "MI"), (500, 528, "IA"),
         (530, 549, "WI"), (550, 567, "MN"), (569, 569, "DC"), (570, 577, "SD"), (580, 588, "ND"), (590, 599, "MT"), (600, 629, "IL"),
         (630, 658, "MO"), (660, 679, "KS"), (680, 693, "NE"), (700, 714, "LA"), (716, 729, "AR"), (730, 732, "OK"), (733, 733, "TX"),
         (734, 749, "OK"), (750, 799, "TX"), (800, 816, "CO"), (820, 831, "WY"), (832, 838, "ID"), (840, 847, "UT"), (850, 865, "AZ"),
         (870, 884, "NM"), (885, 885, "TX"), (889, 898, "NV"), (900, 961, "CA"), (967, 968, "HI"), (969, 969, "GU"), (970, 979, "OR"),
         (980, 994, "WA"), (995, 999, "AK")]

def state_from_zip(z):
    d = re.sub(r"[^0-9]", "", z or "")
    if len(d) < 5: return ""
    p = int(d[:3])
    for lo, hi, st in _ZIP3:
        if lo <= p <= hi: return st
    return ""

def row_to_notice(r):
    """One extract row -> the same field shape ingest.parse_notice produces for API results."""
    g = lambda k: (r.get(k) or "").strip()
    nid = g("notice_id")
    if not nid: return None
    due, raw = ING.parse_deadline(g("deadline"))
    agency = ".".join(x for x in (g("dept"), g("subtier"), g("office")) if x)
    state = g("pop_state"); state = state.split("-")[0].strip() if "-" in state and len(state.split("-")[0].strip()) == 2 else state
    if len(state) != 2 and g("pop_country").upper() in ("", "USA", "US", "UNITED STATES"):
        state = state_from_zip(g("pop_zip")) or state           # SAM.gov often leaves the state blank but gives the ZIP code
    try: amount = float(re.sub(r"[^0-9.]", "", g("award_amount")) or 0)
    except ValueError: amount = 0
    contacts = []
    for p in ("pc", "sc"):
        if g(f"{p}_name") or g(f"{p}_email"):
            contacts.append({"type": "primary" if p == "pc" else "secondary", "fullName": g(f"{p}_name"), "title": g(f"{p}_title"), "email": g(f"{p}_email"), "phone": g(f"{p}_phone")})
    primary = next((c for c in contacts if c["email"]), contacts[0] if contacts else {})
    desc = g("description")
    sa_code = g("sa_code")
    return {
        "title": g("title") or "Untitled", "agency": agency, "naics": g("naics"), "location": state if len(state) == 2 else "",
        "due_date": due, "response_deadline_raw": raw or None, "value": amount,
        "set_aside": ING.SA_MAP.get(sa_code, g("sa_desc") or sa_code or "Full & Open"),
        "scope": desc[:2000] if desc else "", "status": "new", "source": "sam.gov",
        "sam_notice_id": nid, "sam_sol_number": g("sol"), "sam_posted_date": g("posted"), "sam_type": g("type"),
        "sam_base_type": g("base_type") or None, "sam_active": g("active") or None, "sam_archive_date": g("archive_date") or None,
        "sam_link": g("link") or f"https://sam.gov/opp/{nid}/view",
        "poc_name": primary.get("fullName", ""), "poc_email": primary.get("email", ""), "poc_phone": primary.get("phone", ""),
        "contacts": contacts or None, "pop_city": g("pop_city") or None, "pop_state": (state if len(state) == 2 else None), "pop_zip": g("pop_zip") or None,
        "psc_code": g("psc") or None, "resource_links": None, "pop_country": g("pop_country") or None,
        "_description_full": desc or None,
    }

HASH_FIELDS = ("title", "due_date", "response_deadline_raw", "sam_type", "set_aside", "sam_active", "sam_archive_date", "pop_city", "pop_state", "value", "sam_sol_number")

def all_company_naics(se):
    codes = set()
    for (n,) in se.query(Company.naics).all():
        for c in (n or []):
            c = str(c).strip()
            if re.fullmatch(r"\d{2,6}", c): codes.add(c)
    return codes

class ImportRejected(Exception):
    def __init__(self, kind, detail): super().__init__(detail); self.kind = kind; self.detail = detail

def last_good_import(se):
    return se.query(SyncRun).filter(SyncRun.kind == "extract", SyncRun.status.in_(["success", "success_zero"])).order_by(SyncRun.started_at.desc()).first()

def _mapped_rows(path):
    f = open_text(path)
    rd = csv.DictReader(f)
    mapping = {h: COLS.get(_norm(h)) for h in (rd.fieldnames or [])}
    missing = [c for c in REQUIRED_COLUMNS if c not in mapping.values()]
    return f, rd, mapping, missing

def validate_extract(se, path, last_modified=None):
    """Pass 1: read the whole file without changing anything. Raises ImportRejected if it looks wrong."""
    f, rd, mapping, missing = _mapped_rows(path)
    with f:
        if missing: raise ImportRejected("format_changed", f"SAM.gov file is missing expected columns: {missing}. Header: {(rd.fieldnames or [])[:15]}")
        rows = errors = 0; ids = set(); dup = 0
        try:
            for raw in rd:
                rows += 1
                r = {mapping[k]: v for k, v in raw.items() if k in mapping and mapping[k]}
                try: n = row_to_notice(r)
                except Exception: errors += 1; continue
                if not n: errors += 1; continue
                if n["sam_notice_id"] in ids: dup += 1
                ids.add(n["sam_notice_id"])
        except csv.Error as e:
            raise ImportRejected("corrupt", f"SAM.gov file could not be read past row {rows}: {e}")
    prev = last_good_import(se)
    prev_rows = ((prev.counts or {}).get("rows") or 0) if prev else 0
    info = {"rows": rows, "parse_errors": errors, "duplicate_ids": dup, "previous_rows": prev_rows, "unique_ids": len(ids)}
    if rows < MIN_ROWS: raise ImportRejected("incomplete", f"SAM.gov file has only {rows} rows (expected at least {MIN_ROWS}). Nothing was changed.")
    if errors > rows * MAX_PARSE_ERROR_RATE: raise ImportRejected("corrupt", f"{errors} of {rows} rows could not be read. Nothing was changed.")
    if prev_rows and rows < prev_rows * REJECT_BELOW: raise ImportRejected("incomplete", f"SAM.gov file has {rows} rows, under half of the last good file ({prev_rows}). Nothing was changed.")
    info["deactivate"] = not prev_rows or rows >= prev_rows * NO_DEACTIVATE_BELOW
    info["same_file"] = bool(prev and last_modified and (prev.counts or {}).get("file_last_modified") == last_modified)
    return info

def import_extract_file(se, path, batch=2000, naics_filter=None, deactivate=True):
    """Pass 2: upsert rows into public_notices in ONE transaction; any error rolls everything back.
    All notices are stored (naics_filter only for tests), so a new customer's NAICS codes match immediately.
    Notices that were active and are missing from today's file are marked inactive only when deactivate=True."""
    counts = {"rows": 0, "kept": 0, "new": 0, "updated": 0, "unchanged": 0, "skipped": 0, "deactivated": 0, "with_description": 0}
    naics_filter = list(naics_filter) if naics_filter is not None else None
    existing = {nid: h for nid, h in se.query(PublicNotice.notice_id, PublicNotice.content_hash).all()}
    seen = set(); now = datetime.utcnow(); pending_new = []
    try:
        f, rd, mapping, missing = _mapped_rows(path)
        with f:
            if missing: raise ImportRejected("format_changed", f"Unexpected extract columns: {(rd.fieldnames or [])[:12]}")
            counts["columns"] = len(rd.fieldnames or [])
            for raw in rd:
                r = {mapping[k]: v for k, v in raw.items() if k in mapping and mapping[k]}
                n = row_to_notice(r); counts["rows"] += 1
                if not n: counts["skipped"] += 1; continue
                if naics_filter is not None and not _naics_match(n["naics"], naics_filter): continue
                counts["kept"] += 1
                nid = n["sam_notice_id"]
                if nid in seen: continue
                seen.add(nid)
                desc = n.pop("_description_full")
                if desc: counts["with_description"] += 1; n["scope"] = ""
                h = ING.content_hash(*[n.get(k) for k in HASH_FIELDS], desc)
                if nid not in existing:
                    pending_new.append(PublicNotice(notice_id=nid, group_key=ING.group_key(n), naics=n["naics"], posted_date=n["sam_posted_date"],
                        response_deadline=n["due_date"], active=n.get("sam_active"), data=n, description_text=desc, content_hash=h, source="extract",
                        first_seen_at=now, last_seen_at=now, last_changed_at=now))
                    existing[nid] = h; counts["new"] += 1
                    if len(pending_new) >= batch: se.add_all(pending_new); se.flush(); pending_new = []
                elif existing[nid] != h:
                    pn = se.get(PublicNotice, nid)
                    pn.data = n; pn.description_text = desc or pn.description_text; pn.content_hash = h; pn.response_deadline = n["due_date"]
                    pn.active = n.get("sam_active"); pn.last_seen_at = now; pn.last_changed_at = now; pn.group_key = ING.group_key(n)
                    counts["updated"] += 1
                    if counts["updated"] % batch == 0: se.flush()
                else:
                    counts["unchanged"] += 1
        if pending_new: se.add_all(pending_new); se.flush()
        from sqlalchemy import update
        if deactivate:
            gone = [nid for nid in existing if nid not in seen]
            for i in range(0, len(gone), 1000):
                res = se.execute(update(PublicNotice).where(PublicNotice.notice_id.in_(gone[i:i+1000]), PublicNotice.active != "No").values(active="No", last_changed_at=now))
                counts["deactivated"] += res.rowcount or 0
        else:
            counts["deactivation_skipped"] = True
        se.commit()
    except Exception:
        se.rollback(); raise
    return counts

def prune_inactive(se, days=int(os.environ.get("PRUNE_INACTIVE_DAYS", "14"))):
    """Delete central copies of notices inactive for a long time. Company opportunities are separate rows and are never touched."""
    cutoff = datetime.utcnow() - timedelta(days=days)
    n = 0
    for pn in se.query(PublicNotice).filter(PublicNotice.active == "No", PublicNotice.last_changed_at < cutoff, PublicNotice.description_text.isnot(None)).all():
        d = pn.data or {}
        pn.data = {k: d.get(k) for k in ("title", "due_date", "sam_type", "sam_sol_number", "pop_state", "pop_country")}   # stub: still recognised as archived
        pn.description_text = None; n += 1
    se.commit(); return n

def covered_naics(se):
    """NAICS codes the stored notices cover: from full imports and targeted imports in the last 48 hours."""
    if STORE_ALL: return None
    cov = set()
    for r in se.query(SyncRun).filter(SyncRun.kind == "extract", SyncRun.status.in_(["success", "success_zero"]),
                                      SyncRun.started_at >= datetime.utcnow() - timedelta(hours=48)).all():
        cov |= set((r.counts or {}).get("naics_filter") or [])
    return cov

def uncovered_naics(se, codes):
    cov = covered_naics(se)
    if cov is None: return []
    return [c for c in codes if re.fullmatch(r"\d{2,6}", str(c).strip()) and not _naics_match(str(c).strip(), cov) and str(c).strip() not in cov]

async def run_extract_sync(trigger="scheduled", add_naics=None):
    """Download, validate, then apply. A file that fails validation changes nothing and keeps the last good data.
    add_naics: a targeted import for newly added NAICS codes (nothing is marked inactive). Only one import runs at a time."""
    if _extract_lock.locked(): return {"id": None, "status": "skipped_running"}
    async with _extract_lock:
        se = SessionLocal()
        try:
            busy = se.query(SyncRun).filter(SyncRun.kind == "extract", SyncRun.status == "running", SyncRun.started_at >= datetime.utcnow() - timedelta(minutes=30)).first()
        finally: se.close()
        if busy: return {"id": None, "status": "skipped_running"}
        return await _run_extract_sync(trigger, add_naics)

async def _run_extract_sync(trigger, add_naics):
    se = SessionLocal()
    run = start_run(se, "extract", trigger)
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".csv"); tmp.close()
    try:
        ok, attempts, info = await download_extract(tmp.name)
        run.attempts = attempts
        if not ok:
            kind, detail, status = info if isinstance(info, tuple) else ("other", str(info), None)
            finish_run(se, run, False, {}, kind, f"Download failed after {attempts} attempts: {detail}. Existing data kept.")
            await alert(se, "extract_failed", f"Daily SAM.gov file download failed ({kind}): {detail}. Customers still see the last good data.")
            return {"id": run.id, "status": run.status}
        t0 = time.time()
        v = await in_import_thread(validate_extract, tmp.name, info.get("last_modified"))
        nf = None if STORE_ALL else (set(add_naics) if add_naics else all_company_naics(se))
        se.commit()                     # give this connection back while the import thread uses its own
        counts = await in_import_thread(import_extract_file, tmp.name, naics_filter=nf, deactivate=v["deactivate"] and not add_naics)
        if nf is not None: counts["naics_filter"] = sorted(nf)
        counts.update(file_bytes=info.get("bytes"), file_last_modified=info.get("last_modified"), seconds=round(time.time() - t0, 1),
                      parse_errors=v["parse_errors"], previous_rows=v["previous_rows"], same_file_as_last=v["same_file"])
        try: counts["pruned"] = await in_import_thread(prune_inactive)
        except Exception: se.rollback()
        prev_ok = se.query(SyncRun).filter(SyncRun.kind == "extract", SyncRun.status.in_(["success", "success_zero"]), SyncRun.id != run.id).order_by(SyncRun.started_at.desc()).first()
        failed_since = se.query(SyncRun).filter(SyncRun.kind == "extract", SyncRun.status == "failed",
                                                SyncRun.started_at > (prev_ok.started_at if prev_ok else datetime(2000, 1, 1))).count()
        finish_run(se, run, True, counts)
        if failed_since:
            await alert(se, "sync_recovered", f"SAM.gov sync is working again after {failed_since} failed attempt{'s' if failed_since != 1 else ''}"
                        + (f" since the last good import at {prev_ok.finished_at:%Y-%m-%d %H:%M} UTC" if prev_ok and prev_ok.finished_at else "")
                        + f". Today's file: {counts.get('rows')} notices, {counts.get('new', 0)} new, {counts.get('updated', 0)} changed.", dedupe_hours=0)
        if not v["deactivate"]:
            await alert(se, "extract_small", f"Today's SAM.gov file has {counts['rows']} rows versus {v['previous_rows']} last time. New and changed notices were added, but nothing was marked inactive.")
        return {"id": run.id, "status": run.status, "counts": counts}
    except ImportRejected as e:
        se.rollback()
        finish_run(se, run, False, {}, e.kind, e.detail)
        await alert(se, "extract_rejected", f"Today's SAM.gov file was rejected ({e.kind}): {e.detail}")
        return {"id": run.id, "status": run.status}
    except Exception as e:
        se.rollback()
        finish_run(se, run, False, {}, classify(e) or "other", f"{e}. Existing data kept.")
        await alert(se, "extract_failed", f"Daily SAM.gov import failed and was rolled back: {e}")
        return {"id": run.id, "status": run.status}
    finally:
        try: os.unlink(tmp.name)
        except Exception: pass
        se.close()

# ---------------- Matching public notices to companies ----------------

def _naics_match(code, company_codes):
    code = (code or "").strip()
    for c in company_codes:
        c = str(c).strip()
        if not c: continue
        if len(c) >= 6 and code == c: return True
        if len(c) < 6 and code.startswith(c): return True
    return False

def candidate_notices(se, cd, since=None, only_open=True, today=None, include_ids=None):
    """Active public notices in the company's NAICS codes. since=None means all currently active (recovery).
    include_ids: notice IDs the company already holds. These come back whatever their deadline, active flag or NAICS
    code, so corrections to an existing opportunity (a deadline moved into the past, an archive, a re-coded NAICS)
    always reach it. only_open filters expired deadlines from everything else."""
    today = today or date.today()
    codes = [str(c).strip() for c in cd.get("naics", []) if re.fullmatch(r"\d{2,6}", str(c).strip())]
    out = []; got = set()
    def _add(pn, check_open):
        d = dict(pn.data or {})
        if check_open and only_open and d.get("due_date"):
            try:
                if datetime.strptime(d["due_date"], "%Y-%m-%d").date() < today: return
            except ValueError: pass
        d["description_text"] = pn.description_text
        d.setdefault("sam_notice_id", pn.notice_id)
        out.append(d); got.add(pn.notice_id)
    ids = [i for i in (include_ids or []) if i]
    for i in range(0, len(ids), 900):
        q = se.query(PublicNotice).filter(PublicNotice.notice_id.in_(ids[i:i + 900]))
        if since: q = q.filter(PublicNotice.last_changed_at >= since)
        for pn in q: _add(pn, False)
    if not codes: return out
    from sqlalchemy import or_
    six = [c for c in codes if len(c) == 6]; pre = [c for c in codes if len(c) < 6]
    conds = ([PublicNotice.naics.in_(six)] if six else []) + [PublicNotice.naics.like(c + "%") for c in pre]
    q = se.query(PublicNotice).filter(PublicNotice.active != "No", or_(*conds))   # NAICS filtered in the database (indexed)
    if since: q = q.filter(PublicNotice.last_changed_at >= since)
    for pn in q.yield_per(2000):
        if pn.notice_id in got or not _naics_match(pn.naics, codes): continue
        _add(pn, False)                                  # deadline checked by the caller: open for new rows, any for updates
    return out

def _is_past(n, today=None):
    d = n.get("due_date") or ""
    try: return bool(d) and datetime.strptime(d, "%Y-%m-%d").date() < (today or date.today())
    except ValueError: return False

def _rank(t):
    """Procurement stage order: a later notice of an earlier stage never moves a row backwards."""
    t = (t or "").lower()
    return 2 if ("combined" in t or ("solicitation" in t and "presol" not in t)) else 1 if "presol" in t else 0

def _sol(x): return re.sub(r"[^A-Z0-9]", "", (x or "").upper())

_PIID13 = re.compile(r"^[A-Z0-9]{6}\d{2}[A-Z]\d{4}$")      # uniform federal PIID: office code(6) + FY(2) + type(1) + serial(4)
_AMEND_TAIL = re.compile(r"^(.{8,}?)(AMENDMENT|AMEND|AMD|MODIFICATION|MOD|QUESTIONSANDANSWERS|QANDA)\d{0,4}$")
_TITLE_STOP = {"the", "of", "and", "for", "at", "to", "in", "on", "a", "an", "amendment", "amd", "mod", "notice", "solicitation",
               "presolicitation", "combined", "synopsis", "rfq", "rfp", "ifb", "sources", "sought"}

def _sol_base(sol):
    """Procurement number without a recognised amendment suffix. Only two forms are recognised:
    a word suffix (AMENDMENT1, MOD2, QUESTIONSANDANSWERS2) and a 4-digit modification number appended to a
    standard 13-character federal number (36C24227B0005 + 0001). Anything else is left as is."""
    s = _sol(sol)
    m = _AMEND_TAIL.match(s)
    if m: return m.group(1)
    if len(s) == 17 and _PIID13.match(s[:13]) and s[13:].isdigit(): return s[:13]
    if 14 <= len(s) <= 16 and _PIID13.match(s[:13]) and re.fullmatch(r"QA\d{1,2}", s[13:]): return s[:13]   # State Dept Q&A: 19SP5027Q0002QA2
    return s

def _agency_top(a):
    return re.sub(r"[^A-Z0-9]", "", (a or "").split(".")[0].upper())

def _agency_parts(a):
    return [re.sub(r"[^A-Z0-9]", "", p.upper()) for p in (a or "").split(".") if p.strip()]

def _same_office(a, b):
    """Same contracting office. Department must match; where both name an office (department.sub-tier.office)
    the offices must match, otherwise the sub-tiers must. Different offices of one agency are different buyers."""
    A, B = _agency_parts(a), _agency_parts(b)
    if not A or not B or A[0] != B[0]: return False
    if len(A) >= 3 and len(B) >= 3: return A[-1] == B[-1]
    if len(A) >= 2 and len(B) >= 2: return A[1] == B[1]
    return False                                          # department alone is not enough to call it one procurement

def _title_tokens(t):
    return {w for w in re.findall(r"[a-z0-9]+", (t or "").lower()) if len(w) > 1 and w not in _TITLE_STOP}

def _titles_agree(a, b):
    A, B = _title_tokens(a), _title_tokens(b)
    if not A or not B: return False
    inter = len(A & B)
    return inter / len(A | B) >= 0.5 or (inter >= 2 and (A <= B or B <= A))

def _same_procurement(row_agency, row_sol, row_title, n):
    """Conservative: the same contracting office, the same procurement number (or a recognised amendment of it),
    and titles that agree. An identical number is not enough on its own: offices reuse numbers for unrelated work.
    When in doubt the notices stay separate."""
    if not _same_office(row_agency, n.get("agency")): return False
    a, b = _sol(row_sol), _sol(n.get("sam_sol_number"))
    if not a or not b or _sol_base(a) != _sol_base(b): return False
    return _titles_agree(row_title, n.get("title"))

SOURCE_FIELDS = ("title", "due_date", "sam_type", "sam_posted_date", "sam_link", "poc_name", "poc_email", "poc_phone", "location", "set_aside", "naics")

OPP_COLS = ("title", "agency", "naics", "location", "due_date", "value", "set_aside", "scope", "status", "source", "sam_notice_id",
            "sam_sol_number", "sam_posted_date", "sam_type", "sam_link", "poc_name", "poc_email", "poc_phone")
SCOPE_MAX = 8000

def match_company(se, cd, score, min_score=40, since=None):
    """Add this company's new matching notices. Never deletes or edits existing rows, so statuses, notes and
    pins are untouched. Dedupes on notice id and on title+agency, the same rules as the existing refresh.
    The first match for a company is a recovery: it adds the missed notices but sends no notifications."""
    st = se.get(CompanySync, cd["id"])
    recovery = not (st and st.first_matched_at) or bool(st and st.paused_since)   # first match, or access just returned
    if not st: st = CompanySync(company_id=cd["id"], last_counts={}); se.add(st)
    st.last_attempt_at = datetime.utcnow()
    rows = se.query(Opportunity).filter(Opportunity.company_id == cd["id"]).all()
    held_ids = [r.sam_notice_id for r in rows if r.sam_notice_id and r.source == "sam.gov"]
    notices = candidate_notices(se, cd, since=None if recovery else (st.last_success_at - timedelta(hours=2) if st.last_success_at else None),
                                include_ids=held_ids)
    today = date.today()
    by_nid = {}      # notice id -> every row holding it (older duplicates can share one notice id; all get corrections)
    for r in rows:
        if r.sam_notice_id and r.source == "sam.gov": by_nid.setdefault(r.sam_notice_id, []).append(r)
    seen_keys = {}   # title|agency -> procurement numbers already held under that title
    for r in rows: seen_keys.setdefault((r.title or "").strip().lower() + "|" + (r.agency or "").strip().lower(), set()).add(_sol(r.sam_sol_number))
    by_proc = {}     # (agency, base number) -> rows, oldest first
    for r in sorted((r for r in rows if r.source == "sam.gov" and r.sam_sol_number), key=lambda r: (r.sam_posted_date or "")[:10]):
        by_proc.setdefault((_agency_top(r.agency), _sol_base(r.sam_sol_number)), []).append(r)
    added = 0; updated = 0; unchanged = 0; skipped = 0; nfy = []
    for n in sorted(notices, key=lambda x: x.get("sam_posted_date") or ""):
        t = (n.get("sam_type") or "").lower()
        if not ("presol" in t or "solicitation" in t or "combined" in t): continue   # same notice types the API search used (p, o, k)
        sol = _sol(n.get("sam_sol_number"))
        holders = by_nid.get(n["sam_notice_id"])
        if holders:
            # The same SAM.gov notice, possibly edited in place. Copy SAM.gov's own fields that changed; an empty
            # source value never erases what the row has. Status, notes, outcome and value are never touched.
            desc = (n.get("description_text") or "")[:SCOPE_MAX]
            for row in holders:
                changed = False
                for k in SOURCE_FIELDS:
                    v = n.get(k)
                    if v not in (None, "") and getattr(row, k) != v: setattr(row, k, v); changed = True
                if desc and row.scope != desc: row.scope = desc; changed = True
                if changed: updated += 1
                else: unchanged += 1
            continue
        row = None
        for r in reversed(by_proc.get((_agency_top(n.get("agency")), _sol_base(sol)), []) if sol else []):
            if _same_procurement(r.agency, r.sam_sol_number, r.title, n): row = r; break
        if row is not None:
            # A newer notice for a procurement this company already has (amendment, deadline change, solicitation
            # following a presolicitation). Refresh SAM.gov's facts; never touch status, notes, outcome or value.
            # Full timestamps, strictly newer: two notices posted the same day must not swap places on every run.
            if (n.get("sam_posted_date") or "") > (row.sam_posted_date or "") and _rank(n.get("sam_type")) >= _rank(row.sam_type):
                # Deadline belongs to the notice it came from. Moving from presolicitation to solicitation, an old
                # presolicitation date is not the solicitation's deadline: it becomes unknown until SAM.gov lists one.
                # Within the same stage (an amendment that doesn't restate the date) the existing deadline stands.
                old_nid = row.sam_notice_id
                if n.get("due_date"): row.due_date = n["due_date"]
                elif _rank(n.get("sam_type")) > _rank(row.sam_type): row.due_date = ""
                for k in ("title", "sam_type", "sam_notice_id", "sam_sol_number", "sam_posted_date", "sam_link", "poc_name", "poc_email", "poc_phone", "location", "set_aside"):
                    if n.get(k): setattr(row, k, n[k])
                if n.get("description_text"): row.scope = n["description_text"][:SCOPE_MAX]
                old = by_nid.get(old_nid) or []
                if row in old: old.remove(row)
                by_nid.setdefault(n["sam_notice_id"], []).append(row)
                updated += 1
            else:
                skipped += 1
            continue
        if _is_past(n, today) or (n.get("sam_active") or "").lower() == "no": continue   # closed: never a new discovery or alert
        key = (n.get("title") or "").strip().lower() + "|" + (n.get("agency") or "").strip().lower()
        held = seen_keys.get(key)
        # Same title and agency is only a duplicate when the solicitation numbers agree or one is missing.
        # Different solicitation numbers are separate procurements (e.g. a recurring "Grounds Maintenance" contract).
        if held is not None and (not sol or "" in held or any(_sol_base(h) == _sol_base(sol) for h in held)): skipped += 1; continue
        row = {k: n.get(k) for k in OPP_COLS}
        row["scope"] = (n.get("description_text") or n.get("title") or "")[:SCOPE_MAX]
        row["location"] = row["location"] or ""
        sc = score(row, cd)
        if sc["score"] < min_score: continue
        o = Opportunity(id=f"sam-{uuid.uuid4().hex[:16]}", company_id=cd["id"], **row); se.add(o)
        seen_keys.setdefault(key, set()).add(sol); added += 1; by_nid.setdefault(n["sam_notice_id"], []).append(o)
        if sol: by_proc.setdefault((_agency_top(o.agency), _sol_base(sol)), []).append(o)
        nfy.append({**row, **sc, "pop_country": n.get("pop_country") or "", "pop_state": n.get("pop_state") or ""})
    now = datetime.utcnow()
    st.last_success_at = now; st.last_error = None; st.paused_since = None
    if recovery:
        se.flush()                                   # rows get their created_at first, so they fall before the marker
        st.last_backfill_at = datetime.utcnow()
    if not st.first_matched_at: st.first_matched_at = now
    st.last_counts = {"candidates": len(notices), "added": added, "updated": updated, "unchanged": unchanged, "skipped_existing": skipped, "recovery": recovery}
    se.commit()
    return st.last_counts, ([] if recovery else nfy)

def health(se):
    """Data-integration health for the admin view and for customer-facing freshness."""
    def last(kind, statuses):
        return se.query(SyncRun).filter(SyncRun.kind == kind, SyncRun.status.in_(statuses)).order_by(SyncRun.started_at.desc()).first()
    ok = last("extract", ["success", "success_zero"]); att = last("extract", ["success", "success_zero", "failed", "running"])
    now = datetime.utcnow()
    age_h = (now - ok.finished_at).total_seconds() / 3600 if ok and ok.finished_at else None
    # How old SAM.gov's own file is (it is regenerated once a day). Catches a file SAM.gov stopped updating.
    src_h = None; src_at = None
    lm = (ok.counts or {}).get("file_last_modified") if ok else None
    if lm:
        try:
            from email.utils import parsedate_to_datetime
            src_at = parsedate_to_datetime(lm).replace(tzinfo=None); src_h = (now - src_at).total_seconds() / 3600
        except Exception: pass
    m_ok = last("match", ["success", "success_zero"])
    match_h = (now - m_ok.finished_at).total_seconds() / 3600 if m_ok and m_ok.finished_at else None
    key_issued = os.environ.get("SAM_SYSTEM_KEY_ISSUED_AT")
    key_age = None
    if key_issued:
        try: key_age = (now.date() - datetime.strptime(key_issued[:10], "%Y-%m-%d").date()).days
        except ValueError: key_age = None
    return {
        "last_success_at": ok.finished_at.isoformat() if ok and ok.finished_at else None,
        "last_attempt_at": att.started_at.isoformat() if att else None,
        "last_attempt_status": att.status if att else None,
        "last_error": (att.error_kind + ": " + (att.error_detail or "")) if att and att.status == "failed" else None,
        "hours_since_success": round(age_h, 1) if age_h is not None else None,
        "sam_file_published_at": src_at.isoformat() if src_at else None,
        "sam_file_age_hours": round(src_h, 1) if src_h is not None else None,
        "hours_since_match": round(match_h, 1) if match_h is not None else None,
        "stale_for_admin": age_h is None or age_h > STALE_HOURS or (src_h is not None and src_h > SOURCE_STALE_HOURS) or (match_h is not None and match_h > STALE_HOURS),
        "stale_for_customers": age_h is None or age_h > CUSTOMER_STALE_HOURS or (src_h is not None and src_h > CUSTOMER_SOURCE_STALE_HOURS),
        "system_key": {"configured": bool(os.environ.get("SAM_SYSTEM_API_KEY")), "age_days": key_age,
                       "rotate_by_days_left": (KEY_ROTATE_DAYS - key_age) if key_age is not None else None},
    }

CERT_ALERT_DAYS = 21          # Railway renews around 30 days before expiry; under 21 means renewal has stalled

def cert_days_left(host, port=443, timeout=10):
    import ssl, socket
    ctx = ssl.create_default_context()
    with socket.create_connection((host, port), timeout=timeout) as sock, ctx.wrap_socket(sock, server_hostname=host) as t:
        exp = datetime.strptime(t.getpeercert()["notAfter"], "%b %d %H:%M:%S %Y %Z")
    return (exp - datetime.utcnow()).days

_cert_checked = {"at": None, "result": {}}

async def check_certificates(se, hosts=None, now=None):
    """Once a day: alert if a website certificate is close to expiry or can't be read."""
    now = now or datetime.utcnow()
    if _cert_checked["at"] and now - _cert_checked["at"] < timedelta(hours=23): return _cert_checked["result"]
    hosts = hosts or [h.strip() for h in os.environ.get("CERT_MONITOR_HOSTS", "constructbidai.com,www.constructbidai.com").split(",") if h.strip()]
    res = {}
    for h in hosts:
        try: res[h] = cert_days_left(h)
        except Exception as e: res[h] = f"error: {type(e).__name__}"
    bad = {h: v for h, v in res.items() if not isinstance(v, int) or v < CERT_ALERT_DAYS}
    if bad:
        await alert(se, "certificate", "Website certificate needs attention: " + "; ".join(
            f"{h} {'expires in ' + str(v) + ' days' if isinstance(v, int) else 'could not be checked (' + v + ')'}" for h, v in bad.items()) +
            ". Railway normally renews automatically; check the domain in Railway if this persists.")
    _cert_checked.update(at=now, result=res)
    return res

class job_lock:
    """Database-wide lock so only one app instance runs the scheduled import, matching and emails at a time
    (Railway briefly runs the old and new instance together during a deploy). Postgres advisory lock; no-op on SQLite."""
    def __init__(self, name):
        self.key = int(hashlib.sha256(name.encode()).hexdigest()[:15], 16); self.conn = None
    def acquire(self):
        from app.database import engine
        if engine is None or engine.dialect.name != "postgresql": return True
        try:
            from sqlalchemy import text
            self.conn = engine.connect()
            got = self.conn.execute(text("select pg_try_advisory_lock(:k)"), {"k": self.key}).scalar()
            if not got: self.conn.close(); self.conn = None
            return bool(got)
        except Exception as e:
            print(f"[LOCK] could not check the job lock ({type(e).__name__}); running anyway"); self.conn = None; return True
    def release(self):
        if not self.conn: return
        try:
            from sqlalchemy import text
            self.conn.execute(text("select pg_advisory_unlock(:k)"), {"k": self.key}); self.conn.commit()
        except Exception: pass
        finally:
            try: self.conn.close()
            except Exception: pass
            self.conn = None

async def watchdog(se):
    """Alert when syncs stop or a key is due. Safe to call often; alerts are deduplicated."""
    if os.environ.get("CERT_MONITOR", "1") == "1" and os.environ.get("DISABLE_BACKGROUND_JOBS") != "1":
        try: await check_certificates(se)
        except Exception as e: print(f"[CERT] check failed: {type(e).__name__}")
    h = health(se)
    if h["stale_for_admin"]:
        why = []
        if h["hours_since_success"] is None or h["hours_since_success"] > STALE_HOURS: why.append(f"no successful import for {h['hours_since_success'] or 'unknown'} hours (last attempt: {h['last_attempt_status']} {h['last_error'] or ''})")
        if h["sam_file_age_hours"] is not None and h["sam_file_age_hours"] > SOURCE_STALE_HOURS: why.append(f"SAM.gov's own file hasn't been updated for {h['sam_file_age_hours']} hours")
        if h["hours_since_match"] is not None and h["hours_since_match"] > STALE_HOURS: why.append(f"matching to customers hasn't run for {h['hours_since_match']} hours")
        await alert(se, "sync_stale", "SAM.gov data is out of date: " + "; ".join(why or ["unknown"]))
    try:
        from app.database import CompanyAccess, Company as _Co
        soon = datetime.utcnow() + timedelta(days=7)
        ending = [ca for ca in se.query(CompanyAccess).filter(CompanyAccess.complimentary == True, CompanyAccess.expires_at.isnot(None),
                                                               CompanyAccess.expires_at > datetime.utcnow(), CompanyAccess.expires_at <= soon).all()]
        if ending:
            names = [f"{((se.get(_Co, ca.company_id) or _Co()).name or ca.company_id).strip()} ({ca.expires_at:%b %d})" for ca in ending]
            await alert(se, "complimentary_ending", "Complimentary access ends within 7 days for: " + ", ".join(names) + ". Customers keep their data; matching pauses unless they subscribe.", dedupe_hours=72)
    except Exception as e:
        print(f"[WATCHDOG] complimentary check skipped: {redact(e)}")
    k = h["system_key"]
    if k["configured"] and k["rotate_by_days_left"] is not None and k["rotate_by_days_left"] <= 15:
        await alert(se, "key_rotation", f"SAM.gov system API key must be renewed in {k['rotate_by_days_left']} days.", dedupe_hours=72)
    return h
