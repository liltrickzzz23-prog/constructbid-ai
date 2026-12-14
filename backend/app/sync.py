"""Central SAM.gov data sync, monitoring and alerts.

Source: SAM.gov's official public Contract Opportunities extract (Data Services), published daily and
downloadable without an account. Each public notice is stored once in public_notices and matched to each
company's profile. Company opportunities, statuses, notes and checklists stay private per account.

Every run is recorded in sync_runs. A run that works and finds nothing new is `success_zero`, never `failed`.
Credentials never appear in logs, errors or the interface (see redact()).
"""
import os, re, io, csv, uuid, json, asyncio, tempfile, time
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
KEY_ROTATE_DAYS = 90

def redact(s):
    s = str(s or "")
    s = re.sub(r"(api_key|apikey|key|token|password)=([^&\s\"']+)", r"\1=[redacted]", s, flags=re.I)
    s = re.sub(r"SAM-[0-9a-f-]{20,}", "[redacted]", s, flags=re.I)
    return s[:400]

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
    """Record an admin alert and email it if RESEND_API_KEY and ADMIN_ALERT_EMAIL are set. Deduplicated."""
    since = datetime.utcnow() - timedelta(hours=dedupe_hours)
    if se.query(AdminAlert).filter(AdminAlert.kind == kind, AdminAlert.created_at >= since).first(): return False
    a = AdminAlert(id=uuid.uuid4().hex[:16], kind=kind, message=redact(message), delivered="log")
    se.add(a); se.commit()
    print(f"[ALERT] {kind}: {a.message}")
    rk = os.environ.get("RESEND_API_KEY", ""); to = os.environ.get("ADMIN_ALERT_EMAIL", "")
    if rk and to:
        try:
            async with httpx.AsyncClient(timeout=20) as c:
                r = await c.post("https://api.resend.com/emails", headers={"Authorization": f"Bearer {rk}"},
                    json={"from": os.environ.get("ALERT_FROM", "ConstructBid Alerts <alerts@constructbidai.com>"), "to": [to],
                          "subject": f"ConstructBid data alert: {kind.replace('_', ' ')}", "text": a.message})
            a.delivered = "email" if r.status_code < 300 else "failed"
        except Exception:
            a.delivered = "failed"
        se.commit()
    return True

# ---------------- Extract download and parsing ----------------

async def download_extract(path, retries=3):
    """Stream the daily file to disk. Retries network errors and 5xx/429 with backoff."""
    last = None
    for attempt in range(1, retries + 1):
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(60, read=300), follow_redirects=True) as c:
                async with c.stream("GET", EXTRACT_URL) as r:
                    if r.status_code != 200:
                        last = ("http" if r.status_code != 429 else "rate_limit", f"HTTP {r.status_code}", r.status_code)
                        if r.status_code in (429,) or r.status_code >= 500: raise httpx.HTTPStatusError("retry", request=r.request, response=r)
                        return False, attempt, last
                    lm = r.headers.get("last-modified")
                    with open(path, "wb") as f:
                        async for chunk in r.aiter_bytes(1 << 20): f.write(chunk)
                    return True, attempt, {"last_modified": lm, "bytes": os.path.getsize(path)}
        except httpx.HTTPStatusError:
            pass
        except Exception as e:
            last = (classify(e) or "network", str(e), None)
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

def row_to_notice(r):
    """One extract row -> the same field shape ingest.parse_notice produces for API results."""
    g = lambda k: (r.get(k) or "").strip()
    nid = g("notice_id")
    if not nid: return None
    due, raw = ING.parse_deadline(g("deadline"))
    agency = ".".join(x for x in (g("dept"), g("subtier"), g("office")) if x)
    state = g("pop_state"); state = state.split("-")[0].strip() if "-" in state and len(state.split("-")[0].strip()) == 2 else state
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
        "psc_code": g("psc") or None, "resource_links": None,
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

def import_extract_file(se, path, batch=2000, naics_filter=None):
    """Upsert rows into public_notices. Only notices in NAICS codes some company uses are stored (naics_filter),
    which keeps storage small; widening it later only needs the next daily import. Notices that were active and are
    missing from today's file are marked inactive."""
    counts = {"rows": 0, "kept": 0, "new": 0, "updated": 0, "unchanged": 0, "skipped": 0, "deactivated": 0, "with_description": 0}
    naics_filter = list(naics_filter) if naics_filter is not None else None
    existing = {nid: h for nid, h in se.query(PublicNotice.notice_id, PublicNotice.content_hash).all()}
    seen = set(); now = datetime.utcnow(); pending_new = []
    with open_text(path) as f:
        rd = csv.DictReader(f)
        mapping = {h: COLS.get(_norm(h)) for h in (rd.fieldnames or [])}
        if "notice_id" not in mapping.values(): raise ValueError(f"Unexpected extract columns: {(rd.fieldnames or [])[:12]}")
        counts["columns"] = len(rd.fieldnames or [])
        for raw in rd:
            r = {mapping[k]: v for k, v in raw.items() if k in mapping and mapping[k]}
            n = row_to_notice(r); counts["rows"] += 1
            if not n: counts["skipped"] += 1; continue
            if naics_filter is not None and not _naics_match(n["naics"], naics_filter): continue
            counts["kept"] += 1
            nid = n["sam_notice_id"]; seen.add(nid)
            desc = n.pop("_description_full")
            if desc: n["scope"] = ""   # the full text lives in description_text; don't store it twice
            if desc: counts["with_description"] += 1
            h = ING.content_hash(*[n.get(k) for k in HASH_FIELDS], desc)
            if nid not in existing:
                pending_new.append(PublicNotice(notice_id=nid, group_key=ING.group_key(n), naics=n["naics"], posted_date=n["sam_posted_date"],
                    response_deadline=n["due_date"], active=n.get("sam_active"), data=n, description_text=desc, content_hash=h, source="extract",
                    first_seen_at=now, last_seen_at=now, last_changed_at=now))
                existing[nid] = h; counts["new"] += 1
                if len(pending_new) >= batch: se.add_all(pending_new); se.commit(); pending_new = []
            elif existing[nid] != h:
                pn = se.get(PublicNotice, nid)
                pn.data = n; pn.description_text = desc or pn.description_text; pn.content_hash = h; pn.response_deadline = n["due_date"]
                pn.active = n.get("sam_active"); pn.last_seen_at = now; pn.last_changed_at = now; pn.group_key = ING.group_key(n)
                counts["updated"] += 1
                if counts["updated"] % batch == 0: se.commit()
            else:
                counts["unchanged"] += 1
    if pending_new: se.add_all(pending_new)
    se.commit()
    # Seen today: refresh last_seen_at in bulk. Not in today's active file: mark inactive (kept for history).
    from sqlalchemy import update
    gone = [nid for nid in existing if nid not in seen]
    for i in range(0, len(gone), 1000):
        res = se.execute(update(PublicNotice).where(PublicNotice.notice_id.in_(gone[i:i+1000]), PublicNotice.active != "No").values(active="No", last_changed_at=now))
        counts["deactivated"] += res.rowcount or 0
    se.commit()
    return counts

async def run_extract_sync(trigger="scheduled"):
    se = SessionLocal()
    run = start_run(se, "extract", trigger)
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".csv"); tmp.close()
    try:
        ok, attempts, info = await download_extract(tmp.name)
        run.attempts = attempts
        if not ok:
            kind, detail, status = info if isinstance(info, tuple) else ("other", str(info), None)
            finish_run(se, run, False, {}, kind, f"Download failed after {attempts} attempts: {detail}")
            await alert(se, "extract_failed", f"Daily SAM.gov extract download failed ({kind}): {detail}")
            return {"id": run.id, "status": run.status}
        t0 = time.time()
        counts = import_extract_file(se, tmp.name, naics_filter=all_company_naics(se))
        counts.update(file_bytes=info.get("bytes"), file_last_modified=info.get("last_modified"), seconds=round(time.time() - t0, 1))
        finish_run(se, run, True, counts)
        return {"id": run.id, "status": run.status, "counts": counts}
    except Exception as e:
        se.rollback()
        finish_run(se, run, False, {}, classify(e) or "other", str(e))
        await alert(se, "extract_failed", f"Daily SAM.gov extract import failed: {e}")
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

def candidate_notices(se, cd, since=None, only_open=True, today=None):
    """Active public notices in the company's NAICS codes. since=None means all currently active (recovery)."""
    today = today or date.today()
    codes = [str(c).strip() for c in cd.get("naics", []) if re.fullmatch(r"\d{2,6}", str(c).strip())]
    if not codes: return []
    q = se.query(PublicNotice).filter(PublicNotice.active != "No")
    if since: q = q.filter(PublicNotice.last_changed_at >= since)
    out = []
    for pn in q.yield_per(2000):
        if not _naics_match(pn.naics, codes): continue
        d = dict(pn.data or {})
        if only_open and d.get("due_date"):
            try:
                if datetime.strptime(d["due_date"], "%Y-%m-%d").date() < today: continue
            except ValueError: pass
        d["description_text"] = pn.description_text
        out.append(d)
    return out

OPP_COLS = ("title", "agency", "naics", "location", "due_date", "value", "set_aside", "scope", "status", "source", "sam_notice_id",
            "sam_sol_number", "sam_posted_date", "sam_type", "sam_link", "poc_name", "poc_email", "poc_phone")
SCOPE_MAX = 8000

def match_company(se, cd, score, min_score=40, since=None):
    """Add this company's new matching notices. Never deletes or edits existing rows, so statuses, notes and
    pins are untouched. Dedupes on notice id and on title+agency, the same rules as the existing refresh.
    The first match for a company is a recovery: it adds the missed notices but sends no notifications."""
    st = se.get(CompanySync, cd["id"])
    recovery = not (st and st.first_matched_at)
    if not st: st = CompanySync(company_id=cd["id"], last_counts={}); se.add(st)
    st.last_attempt_at = datetime.utcnow()
    notices = candidate_notices(se, cd, since=None if recovery else (st.last_success_at - timedelta(hours=2) if st.last_success_at else None))
    existing = se.query(Opportunity.sam_notice_id, Opportunity.title, Opportunity.agency).filter(Opportunity.company_id == cd["id"]).all()
    seen_ids = {e[0] for e in existing if e[0]}
    seen_keys = {(e[1] or "").strip().lower() + "|" + (e[2] or "").strip().lower() for e in existing}
    added = 0; skipped = 0; nfy = []
    for n in sorted(notices, key=lambda x: x.get("sam_posted_date") or ""):
        key = (n.get("title") or "").strip().lower() + "|" + (n.get("agency") or "").strip().lower()
        if n["sam_notice_id"] in seen_ids or key in seen_keys: skipped += 1; continue
        t = (n.get("sam_type") or "").lower()
        if not ("presol" in t or "solicitation" in t or "combined" in t): continue   # same notice types the API search used (p, o, k)
        row = {k: n.get(k) for k in OPP_COLS}
        row["scope"] = (n.get("description_text") or n.get("title") or "")[:SCOPE_MAX]
        row["location"] = row["location"] or ""
        sc = score(row, cd)
        if sc["score"] < min_score: continue
        se.add(Opportunity(id=f"sam-{uuid.uuid4().hex[:8]}", company_id=cd["id"], **row))
        seen_ids.add(n["sam_notice_id"]); seen_keys.add(key); added += 1
        nfy.append({**row, **sc})
    now = datetime.utcnow()
    st.last_success_at = now; st.last_error = None
    if recovery: st.first_matched_at = now
    st.last_counts = {"candidates": len(notices), "added": added, "skipped_existing": skipped, "recovery": recovery}
    se.commit()
    return st.last_counts, ([] if recovery else nfy)

def health(se):
    """Data-integration health for the admin view and for customer-facing freshness."""
    def last(kind, statuses):
        return se.query(SyncRun).filter(SyncRun.kind == kind, SyncRun.status.in_(statuses)).order_by(SyncRun.started_at.desc()).first()
    ok = last("extract", ["success", "success_zero"]); att = last("extract", ["success", "success_zero", "failed", "running"])
    now = datetime.utcnow()
    age_h = (now - ok.finished_at).total_seconds() / 3600 if ok and ok.finished_at else None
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
        "stale_for_admin": age_h is None or age_h > STALE_HOURS,
        "stale_for_customers": age_h is None or age_h > CUSTOMER_STALE_HOURS,
        "system_key": {"configured": bool(os.environ.get("SAM_SYSTEM_API_KEY")), "age_days": key_age,
                       "rotate_by_days_left": (KEY_ROTATE_DAYS - key_age) if key_age is not None else None},
    }

async def watchdog(se):
    """Alert when syncs stop or a key is due. Safe to call often; alerts are deduplicated."""
    h = health(se)
    if h["stale_for_admin"]:
        await alert(se, "sync_stale", f"No successful SAM.gov sync for {h['hours_since_success'] or 'unknown'} hours. Last attempt: {h['last_attempt_status']} {h['last_error'] or ''}")
    k = h["system_key"]
    if k["configured"] and k["rotate_by_days_left"] is not None and k["rotate_by_days_left"] <= 15:
        await alert(se, "key_rotation", f"SAM.gov system API key must be renewed in {k['rotate_by_days_left']} days.", dedupe_hours=72)
    return h
