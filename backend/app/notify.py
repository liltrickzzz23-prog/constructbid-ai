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
            "amendment": True, "deadline_moved": True, "cancelled": True, "changed": True, "doc_expiry": True, "doc_days": [30, 7], "tasks": True,
            "email": True}
ALLOWED_DAYS = (14, 7, 3, 1)
KIND_LABEL = {"new_match": "New strong match", "deadline": "Bid deadline", "questions": "Questions deadline", "site_visit": "Site visit",
              "amendment": "Amendment", "deadline_moved": "Deadline changed", "cancelled": "Cancelled", "changed": "Notice changed", "doc_expiry": "Document expiring", "task_due": "Task due"}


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
    from app import events as E
    zone = {"Eastern": "ET", "Central": "CT", "Mountain": "MT", "Pacific": "PT"}.get(E.zone_name(raw), E.zone_name(raw) + " time" if E.zone_name(raw) else "time zone not stated")
    return f"{h}:{mi} {ap} {zone}"


def _amend_count(o):
    return len(o.versions or []) if isinstance(o.versions, list) else 0


def _ohash(o):
    keep = [o.title, o.due_date, o.response_deadline_raw, o.sam_type, o.set_aside, o.sam_active, o.pop_state, o.pop_city, o.value, len(o.description_text or "")]
    return hashlib.sha256(json.dumps(keep, default=str).encode()).hexdigest()[:16]


def _cancelled(o):
    return bool(re.search(r"\bcancel+ed\b|\bcancellation\b", (o.title or "") + " " + (o.sam_type or ""), re.I))


def facts(o):
    """A small, comparable summary of what the solicitation requires, from its text and SAM.gov fields."""
    from app import propgen as G
    try: req = G.requirement_items({"due_date": o.due_date, "response_deadline_raw": o.response_deadline_raw, "set_aside": o.set_aside,
                                     "sam_type": o.sam_type, "title": o.title}, {}, None, o.description_text or o.scope or "")
    except Exception: return None
    pick = lambda cat: sorted({i["text"] for i in req["items"] if i["cat"] == cat and i["source"] != "missing"})
    return {"due": o.due_date or "", "time": _time(o.response_deadline_raw or ""), "set_aside": o.set_aside or "", "forms": pick("forms"),
            "amendments": sorted(i["id"][6:] for i in req["items"] if i["id"].startswith("amend_")), "site_visit": [i["quote"][:160] for i in req["items"] if i["cat"] == "site_visit" and i["source"] != "missing"],
            "page_limits": [i["quote"][:160] for i in req["items"] if i["cat"] == "page_limits" and i["source"] != "missing"],
            "technical": sorted({x[:220] for x in G._sentences(o.description_text or o.scope or "") if re.search(r"\b(contractor|vendor|work)\b[^.]{0,60}\b(shall|must|will|includes?)\b", x, re.I)
                                 and not re.search(r"amendment|set-?aside|site visit|proposals? shall|quotes? shall", x, re.I)}) [:60], "bonding": pick("bonding"), "evaluation": pick("evaluation"), "submission": pick("submission")}


def diff_facts(a, b):
    """Plain sentences for what changed between two snapshots. Empty when nothing comparable changed."""
    if not a or not b: return []
    out = []
    if a.get("due") != b.get("due"):
        out.append(f"Deadline: {_fmt(_d(a.get('due'))) or 'not published'} \u2192 {_fmt(_d(b.get('due'))) or 'not published'}" + (f" ({'later' if (b.get('due') or '') > (a.get('due') or '') else 'earlier'})" if a.get("due") and b.get("due") else ""))
    elif a.get("time") != b.get("time") and a.get("time") and b.get("time"): out.append(f"Deadline time: {a['time']} \u2192 {b['time']}")
    if a.get("set_aside") != b.get("set_aside"): out.append(f"Set-aside: {a.get('set_aside') or 'none'} \u2192 {b.get('set_aside') or 'none'}")
    new_am = [x for x in b.get("amendments") or [] if x not in (a.get("amendments") or [])]
    if new_am: out.append("New amendment" + ("s " if len(new_am) > 1 else " ") + ", ".join(new_am) + ": acknowledge " + ("them" if len(new_am) > 1 else "it") + " with your offer")
    for k, lab in (("forms", "Forms"), ("bonding", "Bonding and insurance"), ("evaluation", "Evaluation"), ("submission", "How to submit")):
        add_ = [x for x in b.get(k) or [] if x not in (a.get(k) or [])]; rem = [x for x in a.get(k) or [] if x not in (b.get(k) or [])]
        if add_: out.append(f"{lab} added: " + "; ".join(x.rstrip('.') for x in add_))
        if rem: out.append(f"{lab} no longer listed: " + "; ".join(x.rstrip('.') for x in rem))
    if "technical" in a and "technical" in b:                               # snapshots from before this was recorded are not compared
        new_t = [x for x in b["technical"] if x not in a["technical"]]; old_t = [x for x in a["technical"] if x not in b["technical"]]
        out += [f"Work requirement added or changed: \u201c{x[:200]}\u201d" for x in new_t[:3]]
        if old_t and not new_t: out.append(f"Work requirement no longer listed: \u201c{old_t[0][:160]}\u201d")
    for k, lab in (("site_visit", "Site visit"), ("page_limits", "Page limit")):
        if (a.get(k) or []) != (b.get(k) or []): out.append(f"{lab} wording changed: \u201c{((b.get(k) or ['removed'])[0])[:140]}\u201d")
    return out


WHY = {
    "deadline": "Late offers are almost never accepted.", "questions": "After this date the agency may not answer, and answers often change the price.",
    "site_visit": "Seeing the site is how you catch access, condition and quantity problems before you price the job.",
    "amendment": "An offer that doesn't acknowledge every amendment can be rejected.", "cancelled": "Time spent on this bid would be wasted unless the agency reissues it.",
    "changed": "Your checklist, price or proposal may rest on the old details.", "doc_expiry": "Agencies and sureties usually ask for a current copy.",
    "task_due": "You set this date to stay on track for the bid.", "new_match": "It matches your trade and service area, so it's worth an early look."}


def explain(kind, o, today, due=None, status="", extra=None):
    """What a notification is about, in four plain parts: which contract, why it matters, by when, and what to do next."""
    x = dict(extra or {}); dd = _d(due); left = (dd - today).days if dd else None
    when = "" if not dd else f"{_fmt(dd)}" + (" (today)" if left == 0 else " (tomorrow)" if left == 1 else f" ({left} days)" if left and left > 1 else " (passed)" if left is not None and left < 0 else "")
    prop = "Open your proposal" if status == "pursuing" else "Open the contract"
    nxt = {"deadline": f"{prop}, finish what's left on the checklist, and leave time to upload.", "questions": "Send your questions the way the notice says, today if you can.",
           "site_visit": "Put it on your calendar and check whether you need to sign up or get base access.", "amendment": "Read the amendment, acknowledge it with your offer, and update your checklist and price.",
           "deadline_moved": "Check your plan against the new date.", "cancelled": "Confirm on the notice, then mark it as passed.", "changed": "Compare the change with your checklist and proposal.",
           "doc_expiry": "Upload the renewed document in your Library.", "task_due": "Finish the task or mark it not applicable.", "new_match": "Open it, check the flagged items, and decide whether to pursue it."}[kind]
    if status == "submitted" and kind in ("amendment", "deadline_moved", "changed"):
        nxt = "Your offer is already in. Ask the contracting officer whether you need to acknowledge this or revise it."
    why = x.pop("why", "") or WHY.get(kind, "")
    c = "" if o is None else " · ".join(v for v in (o.title or "", (o.sam_sol_number or "")) if v)
    return {"contract": c[:260], "why": why, "when": x.pop("when", "") or when, "next": x.pop("next", "") or nxt}


def _match_line(r, d, cd):
    """One or two short sentences: why it matches and the first thing to check."""
    from app import focus as F, sources as SRC
    r = SRC.relabel(r, d); f = F.focus(r, d, cd); why = ". ".join(f["why"]) or r.get("label") or "Matches your profile"
    chk = f["gaps"][:1] or [((r.get("blocker") or {}).get("text") or "").split(". ")[0]]
    return why + "." + (f" Check first: {chk[0].rstrip('.')}." if chk and chk[0] else "")


def _quote(q, pat):
    """The one sentence of a quoted passage that is about this date, without the scraps around it."""
    parts = [x.strip(" ;,.\u201c\u201d\"") for x in re.split(r"(?<=[a-z0-9)]\.)\s+(?=[A-Z])|;\s+", q or "") if x.strip(" ;,.")]
    hit = [x for x in parts if re.search(pat, x, re.I) and re.search(r"\d", x)] or [x for x in parts if re.search(pat, x, re.I)]
    return re.sub(r"(\d) ([ap])$", r"\1 \2.m", (hit or parts or [""])[0][:220])      # "10:00 a.m." cut at the first dot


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
    def add(kind, o, title, body, key, due=None, **ex):
        k = hashlib.sha256(f"{company_id}|{key}".encode()).hexdigest()[:40]
        if k in have: return
        have.add(k)
        act = ex.pop("act", due)
        n = Notification(detail=explain(kind, o, today, act, (o.status or "") if o is not None else "", ex), id=uuid.uuid4().hex[:16], company_id=company_id, opportunity_id=o.id if o is not None else None, kind=kind, title=title[:240],
                         body=body[:2000], link=f"#/opps?open={o.id}" if o is not None else "#/library", dedupe_key=k, due_at=due, created_at=now,
                         delivery="pending")
        if first:                                                   # first scan: no email backlog; current dates still show in the app
            n.delivery = "skipped"; n.last_error = "first check: shown in the app only"
            if kind not in ("deadline", "questions", "site_visit", "doc_expiry"): n.read_at = now
        se.add(n); new.append(n)
    watches = {w.opportunity_id: w for w in se.query(NoticeWatch).filter(NoticeWatch.company_id == company_id)}
    opps = se.query(Opportunity).filter(Opportunity.company_id == company_id).all()
    texts = M.notice_texts(se, opps)
    for o in opps:
        where = "on SAM.gov" if (o.source or "") == "sam.gov" else "with the buyer"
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
                    f"moved:{o.id}:{w.due_date}->{o.due_date}", o.due_date,
                    why="You have more time to sharpen the price and gather documents." if later else f"You have {(old_due - due).days} fewer day{'s' if (old_due - due).days != 1 else ''} than you planned for.",
                    next="Update your schedule. Look for an amendment too: extensions usually come with one." if later else "Finish the required items first and move any internal dates forward.")
            fnow = facts(o); ch = diff_facts(w.facts, fnow)
            new_am = [x for x in (fnow or {}).get("amendments") or [] if x not in ((w.facts or {}).get("amendments") or [])]
            if p["amendment"] and (_amend_count(o) > len(w.amendments or []) or new_am):
                what = [c for c in ch if not c.startswith("Deadline")] if (old_due and due and old_due != due) else ch
                add("amendment", o, f"Amendment{(' ' + ', '.join(new_am)) if new_am else ''} posted: {o.title[:120]}",
                    ("What changed, from the notice text:\n- " + "\n- ".join(what) + "\nYour checklist and proposal were not changed; review them." if what
                     else "A new version of this notice was posted. The text available here doesn't show what changed; read the amendment " + where + " and check your checklist and proposal."),
                    f"amend:{o.id}:{_amend_count(o)}:{','.join(new_am)}", o.due_date)
            if p["cancelled"] and _cancelled(o) and not re.search(r"cancel", (w.sam_type or "") + " ", re.I) and "cancel" not in (w.content_hash or ""):
                add("cancelled", o, f"Appears cancelled: {o.title[:120]}", ("SAM.gov now shows" if where == "on SAM.gov" else "Your record now shows") + " this notice as cancelled. Check the notice before spending more time on it.", f"cancel:{o.id}", None, when="Now, before you spend more on it")
            elif p["changed"] and w.content_hash and w.content_hash.split('|')[0] != _ohash(o) and not (old_due and due and old_due != due) and _amend_count(o) == len(w.amendments or []) and not new_am:
                add("changed", o, f"Notice updated: {o.title[:120]}", ("What changed:\n- " + "\n- ".join(ch)) if ch else "The contract's details changed. Open it to see the current version.", f"changed:{o.id}:{_ohash(o)}", o.due_date)
        # --- snapshot (also for untracked, so tracking later doesn't alert about history)
        if not w:
            w = NoticeWatch(id=f"{company_id}:{o.id}", company_id=company_id, opportunity_id=o.id); se.add(w)
        w.due_date = o.due_date or ""; w.deadline_raw = raw; w.sam_type = o.sam_type or ""; w.active = o.sam_active or ""
        w.amendments = list(range(_amend_count(o))); w.content_hash = _ohash(o) + ("|cancel" if _cancelled(o) else ""); w.seen_at = now
        if tracked: w.facts = facts(o)
        if not tracked or _cancelled(o): continue
        if status == "submitted": continue          # offer is in: no more date reminders (change alerts above still come)
        # --- your own tasks with a due date (pursued work)
        if p.get("tasks", True) and status == "pursuing":
            from app.database import BidChecklist
            bc = se.get(BidChecklist, f"{company_id}:{o.id}")
            for it in (bc.items if bc and bc.items else []):
                td = _d(it.get("due")); stt = it.get("state") or ("done" if it.get("done") else "open")
                if not it.get("custom"): continue          # dates from the notice already have their own reminders
                if not td or stt != "open" or td < today or (td - today).days > 3: continue
                left = (td - today).days
                add("task_due", o, f"Task due {'today' if left == 0 else 'tomorrow' if left == 1 else f'in {left} days'}: {it.get('text', '')[:100]}",
                    f"For {o.title[:120]}. Due {_fmt(td)}. Mark it done or not applicable in the checklist when it's handled.",
                    f"task:{o.id}:{(it.get('key') or it.get('text', ''))[:60]}:{it.get('due')}:{0 if left == 0 else 1 if left == 1 else 3}", it.get("due"))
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
                rec = M.rec_for(d, cd, None, None, text=texts.get(o.id) or "")
                for x in ((rec.get("assess") or {}).get("dates") or []):
                    xd = _d(x["date"])
                    if not xd or xd < today or (xd - today).days > 7: continue
                    if x["kind"] == "questions" and p["questions"]:
                        add("questions", o, f"Questions due {_fmt(xd)}: {o.title[:120]}", f"Questions are due {_fmt(xd)}{(' at ' + x['when']) if x.get('when') else ''}. {(x.get('confirm') + ' ') if x.get('confirm') else ''}Notice wording: \u201c{_quote(x.get('quote'), 'question|inquir|RFI')}.\u201d", f"q:{o.id}:{x['date']}", x["date"])
                    if x["kind"] in ("site_visit", "pre_bid") and p["site_visit"] and not x.get("cancelled"):
                        add("site_visit", o, f"{('Mandatory ' + x['label'][0].lower() + x['label'][1:]) if x.get('mandatory') else x['label']} {_fmt(xd)}: {o.title[:120]}",
                            f"{_fmt(xd)}{(' at ' + x['when']) if x.get('when') else ', no time stated'}. " + ("Attendance is required by the notice. " if x.get("mandatory") else "") + ((x["confirm"] + " ") if x.get("confirm") else "") + f"Notice wording: \u201c{_quote(x.get('quote'), 'site|visit|walk|conference')}.\u201d", f"sv:{o.id}:{x['date']}", x["date"], why="The notice says you must attend. Offers from firms that didn't can be rejected." if x.get("mandatory") else "")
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
                d = M.o2d(o); d["stage"] = M.stage_info(d); r = M.rec_for(d, cd, None, None, text=texts.get(o.id) or "")
            except Exception: continue
            if r.get("key") == "strong":
                add("new_match", o, f"New strong match: {o.title[:120]}", _match_line(r, d, cd), f"new:{o.id}", o.due_date)
    # --- documents expiring
    if p["doc_expiry"]:
        for doc in se.query(Document).filter(Document.company_id == company_id).all():
            ex = _d(doc.expires_on)
            if not ex: continue
            left = (ex - today).days
            hit = [x for x in p["doc_days"] if left <= x]
            if left < 0: add("doc_expiry", None, f"Expired: {doc.name[:120]}", f"{doc.name} expired {_fmt(ex)}. Upload the renewed document in the Library.", f"docx:{doc.id}:{doc.expires_on}", doc.expires_on, when="Now")
            elif hit: add("doc_expiry", None, f"Expires in {left} days: {doc.name[:120]}", f"{doc.name} expires {_fmt(ex)}. Renew it before a bid asks for it.", f"doc:{doc.id}:{doc.expires_on}:{min(hit)}", doc.expires_on)
    raw = dict(getattr(st, "notify_prefs", None) or {}); raw["initialized"] = True; raw["last_scan_at"] = now.isoformat(timespec="seconds")
    st.notify_prefs = raw
    se.commit()
    return new


def render_email(n, company_name, company_id, opp=None):
    from app import email_templates as T, links as LINKS
    from html import escape
    url = LINKS.opp_link(company_id, {"id": opp.id, "sam_notice_id": opp.sam_notice_id, "due_date": opp.due_date}) if opp is not None else LINKS.dashboard_url() + "?view=library"
    d = getattr(n, "detail", None) or {}; L = (n.body or "").split("\n"); items = [x[2:] for x in L if x.startswith("- ")]; head = " ".join(x for x in L if not x.startswith("- "))
    rows = [(k, d.get(f)) for k, f in (("Contract", "contract"), ("Why it matters", "why"), ("By when", "when"), ("Do next", "next")) if d.get(f)]
    inner = T._p(escape(head)) + ("<ul style='margin:0 0 14px;padding-left:20px;font-size:15px;line-height:1.5'>" + "".join(f"<li>{escape(x)}</li>" for x in items) + "</ul>" if items else "")
    inner += "".join(f"<p style='margin:0 0 10px;font-size:15px;line-height:1.5'><b>{k}:</b> {escape(v)}</p>" for k, v in rows)
    html = T.layout(n.title, inner, "", cta_label="Open this opportunity" if opp is not None else "Open your Library", cta_url=url,
                    why=f"You get this because of your alert settings for {company_name}.", preheader=head[:90], cid=company_id)
    text = f"{n.title}\n\n{n.body}\n\n" + "".join(f"{k}: {v}\n" for k, v in rows) + f"\n{url}\n"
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
