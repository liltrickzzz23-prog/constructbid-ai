"""Washington, DC government solicitations, from the District's open dataset "Solicitations from PASS". Off unless DC_SOURCE=1.

Publisher   Office of Contracting and Procurement (OCP), on Open Data DC. Read through the District's public map service.
Licence     Creative Commons Attribution 4.0 on the dataset; the District's data terms allow commercial use. We credit it on every record.
Not here    General Services (DGS), DC Public Schools and independent agencies publish elsewhere, so this is not "all DC bids".

Kept apart from SAM.gov on purpose: its own table (local_notices), its own run log (sync_runs kind "dc_pass"), its own opportunity
source ("dc_pass"). Nothing here writes public_notices, and no federal rule is applied: no SAM.gov registration, NAICS, FAR form,
federal set-aside or wage rule is assumed. What DC doesn't publish is listed as missing, never guessed.

One solicitation is one record. The dataset repeats a solicitation once per commodity line, so lines are folded together by the
District's own number and the lines are kept. Two different numbers are never merged, however alike the titles look.
"""
import os, re, json, hashlib, uuid
from datetime import datetime, timezone, timedelta, date
from zoneinfo import ZoneInfo
import httpx

SOURCE = "dc_pass"; NAME = "DC open data"; ET = ZoneInfo("America/New_York")
URL = os.environ.get("DC_SOURCE_URL", "https://maps2.dcgis.dc.gov/dcgis/rest/services/DCGIS_DATA/Government_Operations/MapServer/19")
PAGE = "https://opendata.dc.gov/datasets/DCGIS::solicitations-from-pass"; PORTAL = "https://contracts.ocp.dc.gov/"; DDOT = "https://dtap.ddot.dc.gov/"
CREDIT = "Data: DC Office of Contracting and Procurement, Solicitations from PASS, Open Data DC, CC BY 4.0. Changed by ConstructBid: commodity lines combined and trades worked out."
EVERY_HOURS = 20; STALE_HOURS = 48; BACK_DAYS = 400
FIELDS_NEEDED = {"SOLICITATIONNUMBER", "SOLICITATIONTITLE", "CLOSEDATE", "EVENTDISPLAYSTATUS", "NIGPCODE", "NIGPCODEDESCRIPTION", "MARKETTYPE", "OPENDATE", "AGENCY_NAME"}

def on(): return os.environ.get("DC_SOURCE") == "1"


# ------------------------------------------------------------------ reading
def clean(v):
    """The feed loses dashes and quotes to a control character ('DCKA\\x1a2027\\x1aQ')."""
    if not isinstance(v, str): return v
    v = re.sub(r"(?<=\w)\x1as\b", "'s", v); v = re.sub(r"(?<=[A-Z0-9])\x1a(?=[A-Z0-9])", "-", v); v = re.sub(r"\s*\x1a\s*", " - ", v)
    return re.sub(r"[ \t\r\f\v]+", " ", re.sub(r"[\x00-\x08\x0b-\x1f]", " ", v.replace("\n", " "))).strip()


def _when(ms):
    """(date, 'YYYY-MM-DDTHH:MM' Eastern, offset text). The service stores the moment in UTC."""
    if not isinstance(ms, (int, float)) or ms <= 0: return "", ""
    t = datetime.fromtimestamp(ms / 1000, timezone.utc).astimezone(ET); off = t.strftime("%z"); return t.date().isoformat(), t.strftime("%Y-%m-%dT%H:%M:00") + off[:3] + ":" + off[3:]


WORK = re.compile(r"\b(construct\w*|renovat\w*|rehabilitat(?!ive)\w*|roof(?!top garden)\w*|hvac|heating|air condition\w*|plumb\w*|electrical|demolition|paving|pavement|asphalt|concrete|masonry|carpentry|boiler\w*|chiller\w*|elevators?|abatement|general contract\w*|(?:building|facility|facilities|bridge|road\w*|street|sidewalk|alley|curb|fence|door|window|floor\w*|gate|pump|generator|sprinkler|fire (?:alarm|extinguisher|suppression)) (?:\w+[ ,]+){0,2}(?:repair\w*|replace\w*|install\w*|maintenance|upgrade\w*|improvement\w*)|painting|drywall|excavat\w*|sewer|storm ?water|streetlight\w*)\b", re.I)
NOTWORK = re.compile(r"\b(software|subscription|training|laborator\w*|staffing|temporary (?:services|professional)|clinical|treatment services|medical|consult\w*|feasibility|design services|engineering services|architect\w*|traffic analysis|supplies|furniture|vehicles?|uniforms?|credits|portable|workforce|residence|lumber|plywood|lab equipment)\b", re.I)
DESIGN = re.compile(r"\b(?:design|engineering|architect\w*|consult\w*|planning|inspection|testing|management|cm|construction management|relocation) services\b|\b(?:feasibility|traffic analysis|a/e)\b", re.I)
def is_work(title, lines):
    """Construction, installation or building repair, by what DC wrote. The commodity class alone isn't enough: DC files a
    pregnancy survey under the same class as building work."""
    cls = {str(l.get("code") or "")[:3] for l in lines}; txt = " ".join(l.get("text") or "" for l in lines)
    if DESIGN.search(title): return False
    if re.search(r"\bcredits\b|\bworkforce\b|\btraining\b|\bportable\b|\bplywood\b|\blumber\b|\bequipment and parts\b|rehabilitative residence", title, re.I): return False       # buying goods, classes or credits, whatever trade they mention
    if lines and all(DESIGN.search(l.get("text") or "") for l in lines) : return False
    if WORK.search(title): return not (NOTWORK.search(title) and not re.search(r"construct|repair|replace|install|renovat|rehabilit", title, re.I)) or bool(cls & {"909", "913", "914"} and WORK.search(txt))
    return bool(cls & {"909", "913", "914"}) and bool(WORK.search(txt)) and not NOTWORK.search(title)


def fold(rows):
    """{key: record}. key is the District's number with spacing evened out; the number as published is kept beside it."""
    by = {}
    for r in rows:
        raw = r.get("SOLICITATIONNUMBER") or ""; num = re.sub(r"\s*-\s*", "-", clean(raw) or "")
        if not num: continue
        by.setdefault(num.upper(), []).append((num, raw, r))
    out = {}
    for key, g in by.items():
        num, raw, r = max(g, key=lambda x: ((x[2].get("REC_LASTMODIFIED_DATE") or 0), sum(v not in (None, "", " ") for v in x[2].values())))
        f = lambda k: next((clean(x[2].get(k)) for x in [(num, raw, r)] + g if x[2].get(k) not in (None, "", " ")), "")
        lines = [{"code": c, "text": t} for c, t in dict.fromkeys((str(x[2].get("NIGPCODE") or ""), clean(x[2].get("NIGPCODEDESCRIPTION") or "")) for x in g) if c or t]
        due, raw_due = _when(r.get("CLOSEDATE") or r.get("DUE_DATE")); opened, _ = _when(r.get("ISSUANCEDATE") or r.get("OPENDATE")); mk = f("MARKETTYPE"); m = mk.lower()
        market = "set_aside" if "set" in m and "aside" in m or "sbe" in m or "cbe" in m else "open" if "open" in m else ""
        title = f("SOLICITATIONTITLE"); pick = f("PICKUPLOCATION"); syn = f("SYNOPSIS"); proj = f("SOLICITATIONPROJECTNUMBER")
        rec = {"number": num, "number_raw": raw if raw != num else "", "project": proj, "title": title, "agency": f("AGENCY_NAME") or f("AGENCYDESCRIPTION").title(), "status": f("EVENTDISPLAYSTATUS").upper(), "due_date": due, "due_raw": raw_due, "opened": opened, "market": market, "market_text": mk,
               "method": f("PROCUREMENTMETHOD"), "contract_type": f("CONTRACTTYPE"), "place": f("WORKSITELOCATION"), "synopsis": syn, "sbe": f("SUBCONTRACTING_REQ"), "pickup": pick, "lines": lines, "version": f("DOCUMENTVERSION"),
               "contacts": [{"name": a, "email": b, "phone": c} for a, b, c in ((f("CONTRACTINGOFFICER"), f("COEMAILADDRESS"), ""), (f("OWNER"), f("EMAIL"), f("PHONE"))) if a or b], "work": is_work(title, lines)}
        if re.search(r"\bcancel+ed\b|\bcancellation\b|\bwithdrawn\b", title + " " + syn[:300], re.I): rec["status"] = "CANCELLED"
        rec["missing"] = [n for n, v in (("a description", syn), ("where the work is", rec["place"]), ("whether it is set aside", market), ("a due date", due), ("how it will be bought", rec["method"]), ("a contact", rec["contacts"]), ("the opening date", opened)) if not v] + ["a contract value", "the solicitation documents"]
        out[key] = rec
    return out


def read(client=None, since=None):
    """Every row opened since `since`, plus rows with no opening date (some DDOT bids have none). Raises if the service
    answers with an error, changes shape, or stops part way, so a partial read is never taken for a full one."""
    since = since or date.today() - timedelta(days=BACK_DAYS); own = client is None; c = client or httpx.Client(timeout=60, headers={"user-agent": "ConstructBid AI, open data reader"})
    try:
        r = c.get(URL, params={"f": "json"}); r.raise_for_status(); info = r.json(); have = {f["name"] for f in info.get("fields") or []}; gone = FIELDS_NEEDED - have
        if gone: raise ValueError(f"The dataset changed: missing {', '.join(sorted(gone))}")
        oid = next(f["name"] for f in info["fields"] if f["type"].endswith("OID")); where = f"OPENDATE >= DATE '{since.isoformat()}' OR OPENDATE IS NULL"; q = lambda **k: c.get(URL + "/query", params={"where": where, "f": "json", **k})
        r = q(returnCountOnly="true"); r.raise_for_status(); n = r.json().get("count")
        if not isinstance(n, int): raise ValueError("The service didn't say how many rows it has")
        rows = []
        while len(rows) < n and len(rows) < 100000:
            r = q(outFields="*", returnGeometry="false", orderByFields=oid, resultOffset=len(rows), resultRecordCount=min(1000, info.get("maxRecordCount") or 1000)); r.raise_for_status(); d = r.json()
            if d.get("error"): raise ValueError(f"The service answered with an error: {str(d['error'])[:160]}")
            fs = [f["attributes"] for f in d.get("features") or []]
            if not fs: break
            rows += fs
        if len(rows) < n: raise ValueError(f"Only {len(rows)} of {n} rows arrived")
        return rows
    finally:
        if own: c.close()


# ------------------------------------------------------------------ storing
def store(se, recs, now=None):
    """Insert and update. A solicitation that leaves the feed is kept and marked, never deleted. Refuses a read that lost most
    of what was there yesterday."""
    from app.database import LocalNotice
    now = now or datetime.utcnow(); have = {n.number_key: n for n in se.query(LocalNotice).filter(LocalNotice.source == SOURCE).all()}; c = {"rows": len(recs), "new": 0, "updated": 0, "unchanged": 0, "gone": 0}
    live = sum(1 for n in have.values() if not n.gone_at)
    if live >= 50 and len(recs) < live * .5: raise ValueError(f"Only {len(recs)} solicitations, {live} last time. Nothing was changed")
    for k, r in recs.items():
        h = hashlib.sha256(json.dumps(r, sort_keys=True).encode()).hexdigest()[:24]; n = have.get(k)
        if not n: se.add(LocalNotice(id=f"{SOURCE}:{k}"[:120], source=SOURCE, number_key=k, data=r, content_hash=h, status=r["status"], due_date=r["due_date"], is_work=r["work"], first_seen_at=now, last_seen_at=now, last_changed_at=now)); c["new"] += 1; continue
        n.last_seen_at = now; n.gone_at = None
        if n.content_hash != h: n.data = r; n.content_hash = h; n.status = r["status"]; n.due_date = r["due_date"]; n.is_work = r["work"]; n.last_changed_at = now; c["updated"] += 1
        else: c["unchanged"] += 1
    for k, n in have.items():
        if k not in recs and not n.gone_at: n.gone_at = now; c["gone"] += 1
    se.flush(); return c


def is_open(r, today=None):
    from app import buckets as B
    return r["status"] == "OPEN" and (not r["due_date"] or r["due_date"] >= (today or B.today_et()))


# ------------------------------------------------------------------ matching and the contractor's own records
def as_row(r):
    """The opportunity fields. Nothing federal is filled in: no NAICS, no SAM.gov number, no federal set-aside."""
    sa = "DC Certified Business Enterprise (CBE) set-aside" if r["market"] == "set_aside" else ""
    d = [r["synopsis"]] if r["synopsis"] else ["DC published no description for this solicitation. The title and commodity lines below are all it gives."]
    d.append("What DC says it is buying: " + "; ".join(l["text"] for l in r["lines"][:12] if l["text"]) + ".") if r["lines"] else None
    for lab, v in (("How it will be bought", r["method"]), ("Contract type", r["contract_type"]), ("Market", r["market_text"]), ("Where the work is", r["place"]), ("CBE subcontracting", r["sbe"]), ("Get the documents", r["pickup"])):
        if v: d.append(f"{lab}: {v.rstrip('.')}.")
    ddot = "ddot" in (r["pickup"] or "").lower(); c = (r["contacts"] or [{}])[0]
    return {"title": r["title"], "agency": f"{r['agency'] or 'Agency not stated'}, Washington DC government", "naics": "", "location": "DC", "pop_state": "DC", "pop_city": "Washington" if r["place"] else "", "due_date": r["due_date"], "response_deadline_raw": r["due_raw"], "set_aside": sa, "scope": "\n\n".join(d)[:2000], "description_text": "\n\n".join(d),
            "sam_sol_number": r["number"], "sam_posted_date": r["opened"], "sam_type": f"DC solicitation{': ' + r['method'] if r['method'] else ''}", "sam_link": DDOT if ddot else PORTAL, "poc_name": c.get("name") or "", "poc_email": c.get("email") or "", "poc_phone": c.get("phone") or "", "contacts": [x for x in r["contacts"]], "value": 0}


def allowed(cid):
    """DC_COMPANIES limits which accounts a source run adds to: empty means all, "none" means none (staging, so a run never
    changes a saved demonstration company). An account still gets DC work when its own matching runs."""
    v = os.environ.get("DC_COMPANIES", "").strip(); return not v or cid in v.split(",")


CLOSED_LIST = re.compile(r"\b(?:BOA|qualified|pre-?qualified|approved)\s+(?:vendors?|contractors?)\b[^)]*\bonly\b|\bBOA\b", re.I)
def fits(r, cd):
    """Whether this company does this work, from its own trades and services against DC's title and commodity lines."""
    from app import trades as TR
    if CLOSED_LIST.search(r["title"] or ""): return False           # DC says only vendors already on its list may answer
    regs = [str(x).strip().upper() for x in cd.get("regions") or []]
    if not ({"DC", "NATIONWIDE", "DISTRICT OF COLUMBIA"} & set(regs)): return False
    prim = set(); T = TR.company_trades(cd)
    for t in [r["title"]] + [l["text"] for l in r["lines"][:12]]:
        p, _, src = TR.notice_scope({"title": t, "naics": ""}, "")
        if src.startswith("the title"): prim |= p
        if t == r["title"] and prim: break
    return bool(prim) and TR.title_covers(set(T), prim)


KEEP = ("title", "agency", "due_date", "response_deadline_raw", "set_aside", "scope", "description_text", "sam_posted_date", "sam_type", "sam_link", "poc_name", "poc_email", "poc_phone", "contacts", "pop_city")
def match(se, cd, today=None):
    """Adds DC solicitations this company does and keeps the ones it has up to date. One record per DC number. Status, notes and
    anything the contractor typed over stay as they are. A closed or cancelled one is never a new lead."""
    from app.database import LocalNotice, Opportunity
    mine = {(o.sam_sol_number or "").upper(): o for o in se.query(Opportunity).filter(Opportunity.company_id == cd["id"], Opportunity.source == SOURCE).all()}; other = {(o or "").strip().upper() for (o,) in se.query(Opportunity.sam_sol_number).filter(Opportunity.company_id == cd["id"], Opportunity.source != SOURCE).all()}
    c = {"added": 0, "updated": 0, "already_had": 0}
    for n in se.query(LocalNotice).filter(LocalNotice.source == SOURCE, LocalNotice.is_work == True).all():
        r = n.data; o = mine.get(n.number_key); row = as_row(r)
        if o:
            own = o.field_sources or {}; ch = {}
            if r["status"] == "CANCELLED" and "cancel" not in row["title"].lower(): row["title"] = "CANCELLED: " + row["title"]
            for k in KEEP:
                if k in own or (k == "response_deadline_raw" and "due_date" in own): continue
                if row[k] not in (None, "", []) and getattr(o, k) != row[k]: ch[k] = (getattr(o, k), row[k])
            if ch:
                if "due_date" in ch or "description_text" in ch: o.versions = (o.versions or []) + [{"sam_type": o.sam_type, "sam_posted_date": datetime.utcnow().date().isoformat(), "due_date": o.due_date or "", "title": o.title}]
                for k, (_, v) in ch.items(): setattr(o, k, v)
                o.last_changed_at = datetime.utcnow(); c["updated"] += 1
            continue
        if not is_open(r, today) or not fits(r, cd): continue
        if n.number_key in other: c["already_had"] += 1; continue                    # they imported or typed it already
        se.add(Opportunity(id=f"dc-{uuid.uuid4().hex[:8]}", company_id=cd["id"], source=SOURCE, status="new", description_status="fetched", versions=[], **row)); c["added"] += 1
    return c


# ------------------------------------------------------------------ the run, its log and its freshness
def run(se, trigger="scheduled", client=None):
    """Read, check, store, then match, all recorded. When the source fails, yesterday's records stay exactly as they were."""
    from app import sync as SYNC
    from app.database import Company, SyncRun
    import app.main as M
    if se.get_bind().dialect.name == "postgresql":              # two servers during a deployment must not read at the same moment
        from sqlalchemy import text
        if se.query(SyncRun).filter(SyncRun.kind == SOURCE, SyncRun.status == "running", SyncRun.started_at > datetime.utcnow() - timedelta(minutes=15)).first(): return {"status": "skipped_running"}
        if not se.execute(text("select pg_try_advisory_xact_lock(74120261)")).scalar(): return {"status": "skipped_running"}
    r = SYNC.start_run(se, SOURCE, trigger)
    try: c = store(se, fold(read(client))); se.commit()
    except Exception as e:
        se.rollback(); SYNC.finish_run(se, r, False, {}, SYNC.classify(e) or "other", f"{str(e)[:300]}. Existing DC records kept."); return {"status": "failed", "error": SYNC.redact(e)}
    c.update(added=0, matched_updated=0)
    for co in se.query(Company).all():
        cd = M.c2d(co)
        if not M.check_sub(co) or not allowed(co.id): continue
        try: k = match(se, cd); se.commit(); c["added"] += k["added"]; c["matched_updated"] += k["updated"]
        except Exception as e: se.rollback(); print(f"[DC] match failed for {co.id}: {SYNC.redact(e)}")
    SYNC.finish_run(se, r, True, c); return {"status": r.status, **c}


def due(se):
    from app.database import SyncRun
    x = se.query(SyncRun).filter(SyncRun.kind == SOURCE, SyncRun.status.in_(["success", "success_zero"])).order_by(SyncRun.started_at.desc()).first()
    return on() and (not x or x.started_at < datetime.utcnow() - timedelta(hours=EVERY_HOURS))


def status(se):
    from app.database import SyncRun, LocalNotice
    if not on(): return {"on": False}
    q = se.query(SyncRun).filter(SyncRun.kind == SOURCE).order_by(SyncRun.started_at.desc()); last = q.first(); good = q.filter(SyncRun.status.in_(["success", "success_zero"])).first(); hrs = (datetime.utcnow() - good.finished_at).total_seconds() / 3600 if good and good.finished_at else None
    n = se.query(LocalNotice).filter(LocalNotice.source == SOURCE, LocalNotice.is_work == True, LocalNotice.status == "OPEN").count()
    return {"on": True, "name": NAME, "credit": CREDIT, "page": PAGE, "last_success": good.finished_at.isoformat() if good and good.finished_at else None, "stale": hrs is None or hrs > STALE_HOURS, "last_failed": bool(last and last.status == "failed"), "open_work": n,
            "covers": "Solicitations the District's Office of Contracting and Procurement publishes. Not General Services, DC Public Schools or independent agencies."}
