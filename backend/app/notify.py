"""Deadline, date and change notifications. In-app first; email only through email_out's mode (off on staging and
production until Mac approves), so while customer email is off every email is recorded as suppressed, never sent.

Safeguards:
- one notification per event: a dedupe key per company, opportunity, kind, the date it is about, and the threshold;
- no historical backlog: the first scan for a company sends no email and raises no change alerts (it records what it
  sees); upcoming dates for tracked work still appear in the app. Emails are never sent for notifications older than 48 hours;
- out-of-order and stale data: a record older than the snapshot already seen is ignored; merged duplicates and
  closed notices don't get reminders; a changed deadline gets fresh reminders keyed to the new date;
- rejected work (passed, not a fit) never gets date reminders; pursued, submitted and saved work comes first;
- dates are compared as calendar dates in US Eastern time; notice deadline times are shown as the notice states them.
"""
import os, re, json, uuid, hashlib
from datetime import datetime, date, timedelta

DEFAULTS = {"new_strong": True, "deadline": True, "deadline_days": [7, 3, 1], "questions": True, "site_visit": True,
            "amendment": True, "deadline_moved": True, "cancelled": True, "changed": True, "doc_expiry": True, "doc_days": [30, 7],
            "email": True}
ALLOWED_DAYS = (14, 7, 3, 1)
KIND_LABEL = {"new_match": "New strong match", "deadline": "Bid deadline", "questions": "Questions deadline", "site_visit": "Site visit",
              "amendment": "Amendment", "deadline_moved": "Deadline changed", "cancelled": "Cancelled", "changed": "Notice changed", "doc_expiry": "Document expiring"}


def prefs(st):
    p = dict(DEFAULTS)
    raw = (getattr(st, "notify_prefs", None) or {}) if st else {}
    for k, v in raw.items():
        if k in DEFAULTS: p[k] = v
    p["deadline_days"] = sorted({int(x) for x in p.get("deadline_days") or [] if int(x) in ALLOWED_DAYS}, reverse=True)
    p["doc_days"] = sorted({int(x) for x in p.get("doc_days") or [] if int(x) in (60, 30, 14, 7)}, reverse=True)
    for k in ("saved_ids", "last_scan_at", "initialized"):
        if k in raw: p[k] = raw[k]
    return p


def clean_prefs(d, old):
    out = dict(old or {})
    for k, v in (d or {}).items():
        if k in ("deadline_days", "doc_days"):
            ok = ALLOWED_DAYS if k == "deadline_days" else (60, 30, 14, 7)
            out[k] = sorted({int(x) for x in v if int(x) in ok}, reverse=True)
        elif k in DEFAULTS: out[k] = bool(v)
    return out


def today_et():
    from app import buckets as B
    return datetime.now(B.ET).date()


def _d(s):
    try: return date.fromisoformat(str(s)[:10])
    except Exception: return None


def _fmt(d): return d.strftime("%a, %b %-d") if d else ""


def _time(raw):
    m = re.search(r"T(\d{2}):(\d{2})", raw or "")
    if not m: return ""
    h, mi = int(m.group(1)), m.group(2); ap = "PM" if h >= 12 else "AM"; h = h % 12 or 12
    tz = re.search(r"([+-]\d{2}):?(\d{2})$", raw or "")
    zone = {"-05": "ET", "-04": "ET", "-06": "CT", "-07": "MT", "-08": "PT"}.get(tz.group(1) if tz else "", "time zone as the notice states")
    return f"{h}:{mi} {ap} {zone}"


def _amend_count(o):
    return len(o.versions or []) if isinstance(o.versions, list) else 0


def _ohash(o):
    keep = [o.title, o.due_date, o.response_deadline_raw, o.sam_type, o.set_aside, o.sam_active, o.pop_state, o.pop_city, o.value, len(o.description_text or "")]
    return hashlib.sha256(json.dumps(keep, default=str).encode()).hexdigest()[:16]


def _cancelled(o):
    return bool(re.search(r"\bcancel+ed\b|\bcancellation\b", (o.title or "") + " " + (o.sam_type or ""), re.I))


def scan(se, company_id, now=None, force=False):
    """Create the notifications due for one company. Returns the new Notification rows."""
    from app.database import Opportunity, Notification, NoticeWatch, CompanySetting, Document, Company
    import app.main as M
    now = now or datetime.utcnow(); today = today_et()
    st = se.get(CompanySetting, company_id)
    if not st: st = CompanySetting(company_id=company_id); se.add(st); se.flush()
    p = prefs(st)
    first = not p.get("initialized")
    saved = set(p.get("saved_ids") or [])
    co = se.query(Company).filter(Company.id == company_id).first(); cd = M.c2d(co) if co else {}
    new = []
    have = {k for (k,) in se.query(Notification.dedupe_key).filter(Notification.company_id == company_id)}
    def add(kind, o, title, body, key, due=None):
        k = hashlib.sha256(f"{company_id}|{key}".encode()).hexdigest()[:40]
        if k in have: return
        have.add(k)
        n = Notification(id=uuid.uuid4().hex[:16], company_id=company_id, opportunity_id=o.id if o is not None else None, kind=kind, title=title[:240],
                         body=body[:2000], link=f"#/opps?open={o.id}" if o is not None else "#/library", dedupe_key=k, due_at=due, created_at=now,
                         delivery="pending")
        if first:                                                   # first scan: no email backlog; current dates still show in the app
            n.delivery = "skipped"; n.last_error = "first check: shown in the app only"
            if kind not in ("deadline", "questions", "site_visit", "doc_expiry"): n.read_at = now
        se.add(n); new.append(n)
    watches = {w.opportunity_id: w for w in se.query(NoticeWatch).filter(NoticeWatch.company_id == company_id)}
    opps = se.query(Opportunity).filter(Opportunity.company_id == company_id).all()
    for o in opps:
        if getattr(o, "superseded_by", None): continue                       # merged duplicate: its survivor carries the alerts
        status = o.status or "new"
        if status in ("passed", "won", "lost"): continue
        tracked = status in ("pursuing", "submitted") or o.id in saved
        due = _d(o.due_date); raw = o.response_deadline_raw or ""
        w = watches.get(o.id)
        changed_at = getattr(o, "last_changed_at", None)
        if w and changed_at and w.seen_at and changed_at < w.seen_at - timedelta(days=30):
            continue                                                         # stale record older than what we already saw
        # --- changes since last seen (tracked work only)
        if w and tracked:
            old_due = _d(w.due_date)
            if p["deadline_moved"] and old_due and due and old_due != due:
                later = due > old_due
                add("deadline_moved", o, f"Deadline {'extended' if later else 'moved earlier'}: {o.title[:120]}",
                    f"The deadline moved from {_fmt(old_due)} to {_fmt(due)}{(' at ' + _time(raw)) if _time(raw) else ''}." + ("" if later else " You have less time than before."),
                    f"moved:{o.id}:{w.due_date}->{o.due_date}", o.due_date)
            if p["amendment"] and _amend_count(o) > len(w.amendments or []):
                add("amendment", o, f"Amendment posted: {o.title[:120]}", "A new version of this notice was posted. Read the amendment on SAM.gov and check your checklist and proposal for anything it changes.",
                    f"amend:{o.id}:{_amend_count(o)}", o.due_date)
            if p["cancelled"] and _cancelled(o) and not re.search(r"cancel", (w.sam_type or "") + " ", re.I) and "cancel" not in (w.content_hash or ""):
                add("cancelled", o, f"Appears cancelled: {o.title[:120]}", "SAM.gov now shows this notice as cancelled. Check the notice before spending more time on it.", f"cancel:{o.id}", o.due_date)
            elif p["changed"] and w.content_hash and w.content_hash.split('|')[0] != _ohash(o) and not (old_due and due and old_due != due) and _amend_count(o) == len(w.amendments or []):
                add("changed", o, f"Notice updated: {o.title[:120]}", "The notice's details changed on SAM.gov. Open it to see the current version.", f"changed:{o.id}:{_ohash(o)}", o.due_date)
        # --- snapshot (also for untracked, so tracking later doesn't alert about history)
        if not w:
            w = NoticeWatch(id=f"{company_id}:{o.id}", company_id=company_id, opportunity_id=o.id); se.add(w)
        w.due_date = o.due_date or ""; w.deadline_raw = raw; w.sam_type = o.sam_type or ""; w.active = o.sam_active or ""
        w.amendments = list(range(_amend_count(o))); w.content_hash = _ohash(o) + ("|cancel" if _cancelled(o) else ""); w.seen_at = now
        if not tracked or _cancelled(o): continue
        if status == "submitted": continue          # offer is in: no more date reminders (change alerts above still come)
        # --- date reminders for tracked, open work
        if p["deadline"] and due and due >= today:
            left = (due - today).days
            hit = [x for x in p["deadline_days"] if left <= x]
            if hit:
                th = min(hit)
                add("deadline", o, f"Due {'today' if left == 0 else 'tomorrow' if left == 1 else f'in {left} days'}: {o.title[:120]}",
                    f"Offers are due {_fmt(due)}{(' at ' + _time(raw)) if _time(raw) else ''}. " + ("Check your checklist and proposal." if status == "pursuing" else ""),
                    f"due:{o.id}:{o.due_date}:{th}", o.due_date)
        if p["questions"] or p["site_visit"]:
            try:
                d = M.o2d(o); d["stage"] = M.stage_info(d)
                rec = M.rec_for(d, cd, None, None, text=o.description_text or "")
                for x in ((rec.get("assess") or {}).get("dates") or []):
                    xd = _d(x["date"])
                    if not xd or xd < today or (xd - today).days > 7: continue
                    if x["kind"] == "questions" and p["questions"]:
                        add("questions", o, f"Questions due {_fmt(xd)}: {o.title[:120]}", f"The notice says questions are due {_fmt(xd)}. Notice wording: \"{x.get('quote', '')[:200]}\"", f"q:{o.id}:{x['date']}", x["date"])
                    if x["kind"] == "site_visit" and p["site_visit"]:
                        add("site_visit", o, f"{'Mandatory site visit' if x.get('mandatory') else 'Site visit'} {_fmt(xd)}: {o.title[:120]}",
                            ("Attendance is required by the notice. " if x.get("mandatory") else "") + f"Notice wording: \"{x.get('quote', '')[:200]}\"", f"sv:{o.id}:{x['date']}", x["date"])
            except Exception as e:
                print("[NOTIFY] dates skipped", type(e).__name__, str(e)[:100], flush=True)
    # --- new strong matches since the last scan
    last = p.get("last_scan_at")
    if p["new_strong"] and last and not first:
        since = datetime.fromisoformat(last)
        for o in opps:
            if (o.status or "new") != "new" or getattr(o, "superseded_by", None) or not o.created_at or o.created_at <= since: continue
            due = _d(o.due_date)
            if due and due < today: continue
            try:
                d = M.o2d(o); d["stage"] = M.stage_info(d); r = M.rec_for(d, cd, None, None, text=o.description_text or "")
            except Exception: continue
            if r.get("key") == "strong":
                add("new_match", o, f"New strong match: {o.title[:120]}", (r.get("headline") or "")[:400], f"new:{o.id}", o.due_date)
    # --- documents expiring
    if p["doc_expiry"]:
        for doc in se.query(Document).filter(Document.company_id == company_id).all():
            ex = _d(doc.expires_on)
            if not ex: continue
            left = (ex - today).days
            hit = [x for x in p["doc_days"] if left <= x]
            if left < 0: add("doc_expiry", None, f"Expired: {doc.name[:120]}", f"{doc.name} expired {_fmt(ex)}. Upload the renewed document in the Library.", f"docx:{doc.id}:{doc.expires_on}", doc.expires_on)
            elif hit: add("doc_expiry", None, f"Expires in {left} days: {doc.name[:120]}", f"{doc.name} expires {_fmt(ex)}. Renew it before a bid asks for it.", f"doc:{doc.id}:{doc.expires_on}:{min(hit)}", doc.expires_on)
    raw = dict(getattr(st, "notify_prefs", None) or {}); raw["initialized"] = True; raw["last_scan_at"] = now.isoformat(timespec="seconds")
    st.notify_prefs = raw
    se.commit()
    return new


def render_email(n, company_name, company_id, opp=None):
    from app import email_templates as T, links as LINKS
    from html import escape
    url = LINKS.opp_link(company_id, {"id": opp.id, "sam_notice_id": opp.sam_notice_id, "due_date": opp.due_date}) if opp is not None else LINKS.dashboard_url() + "?view=library"
    html = T.layout(n.title, T._p(escape(n.body)), "", cta_label="Open this opportunity" if opp is not None else "Open your Library", cta_url=url,
                    why=f"You get this because of your alert settings for {company_name}.", preheader=n.body[:90], cid=company_id)
    text = f"{n.title}\n\n{n.body}\n\n{url}\n"
    return {"subject": n.title, "html": html, "text": text, "url": url}


def deliver(se, company_id, to, now=None):
    """Decide email delivery for pending notifications. Never sends while customer email is off. In tests
    NOTIFY_CAPTURE=1 records the rendered email instead (delivery='captured')."""
    from app.database import Notification, Opportunity, Company, CompanySetting
    from app import email_out as E
    now = now or datetime.utcnow()
    st = se.get(CompanySetting, company_id); p = prefs(st)
    co = se.query(Company).filter(Company.id == company_id).first()
    out = []
    for n in se.query(Notification).filter(Notification.company_id == company_id, Notification.delivery.in_(("pending", "failed"))).all():
        if n.attempts and n.attempts >= 3: n.delivery = "failed"; continue
        if not p.get("email"): n.delivery = "skipped"; n.last_error = "email alerts turned off"; continue
        if n.created_at and n.created_at < now - timedelta(hours=48): n.delivery = "skipped"; n.last_error = "older than 48 hours"; continue
        opp = se.query(Opportunity).filter(Opportunity.id == n.opportunity_id, Opportunity.company_id == company_id).first() if n.opportunity_id else None
        msg = render_email(n, co.name if co else "", company_id, opp)
        if os.environ.get("NOTIFY_CAPTURE") == "1":
            n.delivery = "captured"; n.last_error = json.dumps({"to": E.mask(to), "subject": msg["subject"], "url": msg["url"]}); out.append((n, msg)); continue
        why = E.decide(to)
        if why: n.delivery = "suppressed"; n.last_error = why; continue
        n.attempts = (n.attempts or 0) + 1
        try:
            import asyncio
            res = asyncio.run(E.send_customer("notification", to, msg["subject"], msg["html"], msg["text"], company_id=company_id))
            n.delivery = "sent" if res == "sent" else "failed"; n.last_error = "" if res == "sent" else str(res)[:200]
        except Exception as e:
            n.delivery = "failed"; n.last_error = type(e).__name__
    se.commit()
    return out
