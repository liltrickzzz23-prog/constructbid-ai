"""Phase 5 (Dec 26): populated notification scenarios with fictional data. Every kind, what an amendment changed,
Eastern time and daylight saving, duplicates, completed tasks, passed dates, won and lost work, preferences, read
counts, deep links, missing dates, stale data, no backlog and email disabled. When SHOT_DIR is set, the in-app list
and every rendered email preview are written there as evidence."""
import os, uuid, json
os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/cb_v3.db")
os.environ.setdefault("DISABLE_SCHEDULER", "1")
from datetime import date, timedelta, datetime
import pytest
from fastapi.testclient import TestClient
import app.main as m
import app.database as D
from app import notify as N
D.init_db()
client = TestClient(m.app)
T = N.today_et()
OUT = os.environ.get("SHOT_DIR")
BASE = ("This is a Request for Quotes. Quotes shall be emailed to bids@example.mil. Offerors shall complete the SF 1449. "
        "A site visit will be held on {sv} at 10:00 a.m. Questions must be submitted no later than {q}. Award will be made to the lowest price technically acceptable quote.")


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("SKIP_BACKGROUND_MATCH", "1"); monkeypatch.delenv("NOTIFY_CAPTURE", raising=False)


def _acct():
    tok = client.post("/api/signup", json={"email": f"n2-{uuid.uuid4().hex[:8]}@example.com", "password": "n2-password-1", "company_name": "Atlantic Mechanical & Construction (fictional)"}).json()["token"]
    h = {"Authorization": "Bearer " + tok}
    client.put("/api/company", headers=h, json={"naics": ["238220", "236220"], "services": ["HVAC", "renovation"], "regions": ["VA", "MD", "DC"], "bonding_capacity": 2_000_000, "notify_email": "owner@example.com"})
    return h, client.get("/api/company", headers=h).json()["id"]


def _opp(h, title, due_days, text=None, status="pursuing", raw_time="T14:00:00-05:00"):
    due = T + timedelta(days=due_days)
    r = client.post("/api/opportunities", headers=h, json={"title": title, "agency": "Example Agency (fictional)", "naics": "238220", "location": "VA",
                    "due_date": due.isoformat(), "value": 0, "set_aside": "Total Small Business", "scope": "x"}).json()
    se = D.SessionLocal(); o = se.get(D.Opportunity, r["id"])
    o.description_text = text if text is not None else BASE.format(sv=(T + timedelta(days=3)).strftime("%B %-d, %Y"), q=(T + timedelta(days=2)).strftime("%B %-d, %Y"))
    o.response_deadline_raw = due.isoformat() + raw_time; o.sam_type = "Combined Synopsis/Solicitation"; o.sam_sol_number = "FICT-" + uuid.uuid4().hex[:6]
    se.commit(); se.close()
    if status != "new": client.put(f"/api/opportunities/{r['id']}", headers=h, json={"status": status})
    return r["id"]


def _past_first_scan(cid):
    se = D.SessionLocal(); st = se.get(D.CompanySetting, cid); raw = dict(st.notify_prefs or {}); raw["initialized"] = True
    raw["last_scan_at"] = (datetime.utcnow() - timedelta(hours=1)).isoformat(); st.notify_prefs = raw; se.commit(); se.close()


def _edit(oid, **kw):
    se = D.SessionLocal(); o = se.get(D.Opportunity, oid)
    for k, v in kw.items(): setattr(o, k, v)
    se.commit(); se.close()


def _items(h, refresh=True): return client.get("/api/notifications" + ("?refresh=true" if refresh else ""), headers=h).json()


def test_every_kind_with_fictional_data():
    h, cid = _acct()
    a = _opp(h, "Rooftop unit replacement, Building 12 (fictional)", 6)
    b = _opp(h, "Chiller overhaul, Clinic East (fictional)", 20)
    c = _opp(h, "Boiler replacement, Warehouse 3 (fictional)", 20)
    d = _opp(h, "Ductwork renovation, Admin Building (fictional)", 20)
    e = _opp(h, "Exhaust fan replacement, Shop 7 (fictional)", 30)
    first = _items(h)
    assert all(x["delivery"] == "skipped" for x in first["items"])                         # first check: no email backlog
    assert {x["kind"] for x in first["items"]} >= {"deadline", "questions", "site_visit"}    # but upcoming dates show in the app
    _past_first_scan(cid)
    # extension, shortened deadline, a general amendment, an amendment that changes requirements, a cancellation
    _edit(b, due_date=(T + timedelta(days=27)).isoformat(), response_deadline_raw=(T + timedelta(days=27)).isoformat() + "T14:00:00-05:00")
    _edit(c, due_date=(T + timedelta(days=9)).isoformat(), response_deadline_raw=(T + timedelta(days=9)).isoformat() + "T14:00:00-05:00")
    _edit(d, versions=[{"notice_id": "v1"}])
    se = D.SessionLocal(); o = se.get(D.Opportunity, e)
    o.description_text = o.description_text + " Amendment 0001 adds a requirement: offerors shall also submit a bid bond (SF 24) and the SF 30."
    o.set_aside = "Service-Disabled Veteran-Owned Small Business"; se.commit(); se.close()
    f = _opp(h, "Generator replacement, Pump Station (fictional)", 15)
    client.get("/api/notifications?refresh=true", headers=h)
    _edit(f, sam_type="Cancelled")
    # a task due tomorrow, a document expiring, a new strong match
    cl = client.get(f"/api/opportunities/{a}/checklist", headers=h).json()["items"]
    tm = (T + timedelta(days=1)).isoformat()
    cl += [{"text": "Get the surety's bid bond letter", "state": "open", "kind": "required", "custom": True, "due": tm, "key": "custom:1"},
           {"text": "Call the mechanical supplier", "state": "done", "kind": "recommended", "custom": True, "due": tm, "key": "custom:2"}]
    client.put(f"/api/opportunities/{a}/checklist", headers=h, json={"items": cl})
    se = D.SessionLocal()
    se.add(D.Document(id=uuid.uuid4().hex[:12], company_id=cid, name="General liability certificate (fictional)", category="insurance", file_type="application/pdf",
                      expires_on=(T + timedelta(days=6)).isoformat(), created_at=datetime.utcnow()))
    se.commit(); se.close()
    n = _items(h)
    by = {}
    for x in n["items"]: by.setdefault(x["kind"], []).append(x)
    ext = next(x for x in by["deadline_moved"] if x["opportunity_id"] == b); sh = next(x for x in by["deadline_moved"] if x["opportunity_id"] == c)
    assert "extended" in ext["title"] and "moved earlier" in sh["title"] and "less time" in sh["body"]
    gen = next(x for x in by["amendment"] if x["opportunity_id"] == d)
    assert "doesn't show what changed" in gen["body"]                                         # honest when the text can't say
    chg = next(x for x in by["amendment"] if x["opportunity_id"] == e)
    assert "0001" in chg["title"] and "Set-aside" in chg["body"] and "Bid guarantee" in chg["body"] and "SF 30" in chg["body"]
    assert "were not changed" in chg["body"]
    assert any(x["opportunity_id"] == f for x in by["cancelled"])
    task = by["task_due"]; assert len(task) == 1 and "tomorrow" in task[0]["title"] and "bid bond" in task[0]["title"]   # the done task gets nothing
    assert "liability" in by["doc_expiry"][0]["title"].lower()
    assert all(x["delivery"] == "suppressed" for x in n["items"] if x["delivery"] != "skipped")   # email off: nothing sent
    # duplicates: scanning again adds nothing
    again = _items(h); assert len(again["items"]) == len(n["items"])
    # chronological, newest first; deep links open the right contract
    ts = [x["created_at"] for x in again["items"]]; assert ts == sorted(ts, reverse=True)
    for x in again["items"]:
        if x["opportunity_id"]:
            em = client.get(f"/api/notifications/{x['id']}/email", headers=h).json()
            assert f"opp={x['opportunity_id']}" in em["url"] and em["delivery"] in ("suppressed", "skipped") and x["title"][:30] in em["html"]
    if OUT:
        os.makedirs(OUT, exist_ok=True)
        json.dump(again, open(os.path.join(OUT, "notifications.json"), "w"), indent=1)
        for x in again["items"]:
            em = client.get(f"/api/notifications/{x['id']}/email", headers=h).json()
            open(os.path.join(OUT, f"email-{x['kind']}-{x['id'][:6]}.html"), "w").write(em["html"])
    # outcomes: once submitted, won or lost, reminders stop counting and no new ones appear
    unread0 = again["unread"]
    client.put(f"/api/opportunities/{a}", headers=h, json={"status": "submitted"})
    s1 = _items(h); assert s1["unread"] < unread0 and all(x["superseded"] for x in s1["items"] if x["opportunity_id"] == a and x["kind"] == "deadline")
    client.put(f"/api/opportunities/{a}", headers=h, json={"status": "won"})
    assert not [x for x in _items(h)["items"] if x["opportunity_id"] == a and x["kind"] == "deadline" and not x["superseded"]]
    # preferences: turning a kind off stops new ones
    client.put("/api/notification-prefs", headers=h, json={"cancelled": False})
    g = _opp(h, "Second cancellation test (fictional)", 15); client.get("/api/notifications?refresh=true", headers=h); _edit(g, sam_type="Cancelled")
    assert not [x for x in _items(h)["items"] if x["opportunity_id"] == g and x["kind"] == "cancelled"]


def test_eastern_time_dst_missing_and_stale_dates():
    assert N._time("2027-03-15T14:00:00-04:00") == "2:00 PM ET" and N._time("2027-03-12T14:00:00-05:00") == "2:00 PM ET"   # both sides of the March 14 change
    # -07:00 on March 15 is Pacific daylight time (clocks changed March 14); the same offset in January is Mountain
    assert N._time("2027-03-15T14:00:00-07:00") == "2:00 PM PT" and N._time("2027-01-15T14:00:00-07:00") == "2:00 PM MT" and "not stated" in N._time("2027-03-15T14:00:00")
    h, cid = _acct()
    nodate = _opp(h, "No deadline published (fictional)", 5)
    _edit(nodate, due_date="", response_deadline_raw="")
    passed = _opp(h, "Deadline already passed (fictional)", -2)
    _items(h); _past_first_scan(cid); n = _items(h)
    assert not [x for x in n["items"] if x["opportunity_id"] in (nodate, passed) and x["kind"] == "deadline"]   # no reminder without a future date
    # stale data: a record older than what was already seen doesn't raise change alerts
    live = _opp(h, "Stale update test (fictional)", 12); _items(h)
    se = D.SessionLocal(); w = se.get(D.NoticeWatch, f"{cid}:{live}"); w.seen_at = datetime.utcnow(); se.commit()
    o = se.get(D.Opportunity, live); o.last_changed_at = datetime.utcnow() - timedelta(days=60); o.due_date = (T + timedelta(days=2)).isoformat(); se.commit(); se.close()
    assert not [x for x in _items(h)["items"] if x["opportunity_id"] == live and x["kind"] == "deadline_moved"]


def test_reminder_threshold_and_backlog_rules():
    h, cid = _acct()
    o = _opp(h, "Threshold test (fictional)", 2)
    _items(h); _past_first_scan(cid)
    se = D.SessionLocal(); se.query(D.Notification).filter(D.Notification.company_id == cid).delete(); se.commit(); se.close()
    n = [x for x in _items(h)["items"] if x["kind"] == "deadline"]
    assert len(n) == 1 and "in 2 days" in n[0]["title"]                       # only the tightest crossed threshold, once
    # an old notification is never emailed late (48-hour cutoff)
    se = D.SessionLocal(); x = se.query(D.Notification).filter(D.Notification.company_id == cid).first()
    x.created_at = datetime.utcnow() - timedelta(days=3); x.delivery = "pending"; se.commit()
    N.deliver(se, cid, "owner@example.com"); se.refresh(x)
    assert x.delivery == "skipped" and "48 hours" in x.last_error; se.close()
