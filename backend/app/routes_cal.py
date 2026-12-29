"""Calendar: the same dated events on screen and in the .ics file, built from app/events.py. Scoped to the signed-in company."""
import re
from datetime import date
from fastapi import APIRouter, Request
from fastapi.responses import Response
from pydantic import BaseModel
from app import events as E

router = APIRouter()
def _M():
    import app.main as M
    return M
SRC = {"notice_field": "SAM.gov", "notice_text": "Notice text", "your_record": "Your record", "description": "The description you provided", "ai": "AI reading of the notice", "checklist": "Your checklist",
       "library": "Your Library", "attachment": "Attached document", "award": "Award records (USAspending.gov)"}


def company_events(se, company_id, ids=None):
    """Every event for this company's tracked work: bids being pursued or submitted, saved, or asked for by id."""
    from app.database import Opportunity, BidChecklist, Document, CompanySetting, NoticeAnalysis, Company, OppDocument
    from app import links as LINKS
    M = _M(); st = se.get(CompanySetting, company_id); saved = set(((getattr(st, "notify_prefs", None) or {}) if st else {}).get("saved_ids") or [])
    want = set(ids or []) | saved; out = []
    ops = [o for o in se.query(Opportunity).filter(Opportunity.company_id == company_id, Opportunity.superseded_by.is_(None)).all() if (o.status or "new") in ("pursuing", "submitted") or o.id in want]
    ops = [o for o in ops if (o.status or "new") not in ("passed", "won", "lost")]
    texts = M.notice_texts(se, ops)
    ai = {}
    nids = {o.sam_notice_id for o in ops if o.sam_notice_id}
    for a in se.query(NoticeAnalysis).filter(NoticeAnalysis.notice_id.in_(nids or {"-"})).order_by(NoticeAnalysis.created_at).all(): ai[a.notice_id] = (a.data or {}).get("key_dates") or []
    docs = {}
    for d in se.query(OppDocument.opportunity_id, OppDocument.name, OppDocument.events).filter(OppDocument.company_id == company_id).all(): docs.setdefault(d[0], []).append((d[1], d[2] or []))
    checks = {b.opportunity_id: b.items or [] for b in se.query(BidChecklist).filter(BidChecklist.company_id == company_id).all()}
    for o in ops:
        d = M.o2d(o); d["stage"] = M.stage_info(d); sam = o.source == "sam.gov"; gone = bool(d["stage"].get("cancelled") or re.search(r"cancel", o.sam_type or "", re.I))
        if o.status == "submitted":
            evs = [e for e in [E.deadline(d)] if e]
            for e in evs: e["label"] = "Bid submitted, due"; e["done"] = True
        else: evs = E.for_notice(d, texts.get(o.id) or "", bid=d["stage"].get("accepting") or not o.sam_notice_id)
        have = {(e["kind"], e["date"]) for e in evs}; old = {x["date"] for e in evs for x in e["superseded"]}
        for name, xs in docs.get(o.id, []):
            for n, e in enumerate(xs, 1):
                if (e.get("kind"), e.get("date")) not in have and e.get("date"): evs.append({**e, "source": "attachment", "source_label": f"{name}" + (f", page {e['page']}" if e.get("page") else ""), "key": f"doc{n}"}); have.add((e["kind"], e["date"]))
        if o.status != "submitted":
            for n, k in enumerate(ai.get(o.sam_notice_id) or [], 1):
                dd = E.p_date((re.search(E.DPAT, str(k.get("date") or ""), re.I) or [None])[0] or "")
                if dd and dd.isoformat() not in {x[1] for x in have} | old: evs.append(E.make("other", dd, quote=str(k.get("source") or ""), source="ai", label=str(k.get("label") or "Date in the notice")[:80], key=f"ai{n}"))
            for it in checks.get(o.id) or [] if o.status == "pursuing" else []:
                s = it.get("state") or ("done" if it.get("done") else "open")
                if it.get("due") and s == "open" and (it.get("custom") or it.get("key") not in ("submit", "site", "questions")):
                    try: evs.append(E.make("task", date.fromisoformat(it["due"][:10]), source="checklist", label=("Your task: " if it.get("custom") else "Checklist: ") + str(it.get("text") or "")[:120], key=re.sub(r"\W+", "_", str(it.get("key") or it.get("text") or ""))[:40]))
                    except ValueError: pass
        for e in evs:
            if e["source"] == "notice_text" and not sam: e["source"] = "description"
            e.setdefault("source_label", SRC.get(e["source"], "Your record"))
            e.update(owner=o.id, id=o.id, title=(o.title or "")[:160], status_opp=o.status or "new", cancelled=e["cancelled"] or gone, url=LINKS.opp_link(company_id, {"id": o.id, "sam_notice_id": o.sam_notice_id, "due_date": o.due_date}))
            out.append(e)
    for x in se.query(Document.id, Document.name, Document.expires_on).filter(Document.company_id == company_id).all():
        try: e = E.make("doc_expiry", date.fromisoformat((x[2] or "")[:10]), source="library")
        except ValueError: continue
        e.update(owner=x[0], id="", title=x[1] or "Document", status_opp="", source_label=SRC["library"]); out.append(e)
    from app.database import WatchedRecompete
    for w in se.query(WatchedRecompete).filter(WatchedRecompete.company_id == company_id).all():
        x = w.data or {}
        try: e = E.make("other", date.fromisoformat((x.get("end_date") or "")[:10]), source="award", label="Contract ends, watch for the follow-on")
        except ValueError: continue
        e.update(owner=w.award_id, id="", go="recomp", title=" held by ".join(v for v in ((x.get("sub_agency") or x.get("agency") or "Agency").title(), (x.get("incumbent") or "").title()) if v), status_opp="", source_label=SRC["award"]); out.append(e)
    return sorted(out, key=E.sort_key)


class CalReq(BaseModel):
    ids: list[str] = []


@router.post("/api/calendar")
def calendar(d: CalReq, request: Request):
    u = _M().gu(request); se = _M().SessionLocal()
    try: return {"events": company_events(se, u["company_id"], d.ids[:500])}
    finally: se.close()


@router.post("/api/calendar.ics")
def calendar_ics(d: CalReq, request: Request):
    """Upcoming dates as an .ics file. Every entry keeps the time and wording the source gives."""
    u = _M().gu(request); se = _M().SessionLocal(); today = _M().BUCKETS.today_et()
    try:
        ev = [e for e in company_events(se, u["company_id"], d.ids[:500]) if e["date"] >= today]
        return Response(E.ics(ev), media_type="text/calendar; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="constructbid-dates.ics"', "X-Event-Count": str(len(ev)), "Cache-Control": "no-store"})
    finally: se.close()
