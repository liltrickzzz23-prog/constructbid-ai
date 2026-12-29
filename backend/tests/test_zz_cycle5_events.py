"""Dates and times end to end (Dec 29 assignment, Phase 1.1): text to event to calendar file, read back by an independent parser."""
import os, uuid
os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/cb_v3.db"); os.environ.setdefault("DISABLE_SCHEDULER", "1")
from datetime import date, datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
import app.main as m, app.database as D
from app import events as E
D.init_db(); client = TestClient(m.app); T = date.today()
UTC = timezone.utc
one = lambda t, k, st="": next(e for e in E.from_text(t, st) if e["kind"] == k)

def parse(b):
    icalendar = pytest.importorskip("icalendar")
    return {str(e["summary"]): e for e in icalendar.Calendar.from_ical(b).walk("VEVENT")}

@pytest.mark.parametrize("zone,winter,summer", [("Eastern", 15, 14), ("Central", 16, 15), ("Mountain", 17, 16), ("Pacific", 18, 17)])
def test_every_us_zone_in_winter_and_summer(zone, winter, summer):
    for day, h in (("January 12, 2027", winter), ("July 12, 2027", summer)):
        e = one(f"The site visit will be held on {day} at 10:00 a.m. {zone} time.", "site_visit")
        assert e["utc"][11:16] == f"{h}:00" and e["when"] == f"10:00 a.m. {zone}" and e["status"] == "confirmed"

def test_an_offset_is_read_by_its_date():
    assert E.raw_label("2027-01-12T14:00:00-05:00") == "2:00 p.m. Eastern" and E.raw_label("2027-07-12T14:00:00-05:00") == "2:00 p.m. Central"
    assert E.raw_label("2027-03-13T14:00:00-07:00") == "2:00 p.m. Mountain" and E.raw_label("2027-03-15T14:00:00-07:00") == "2:00 p.m. Pacific"       # clocks change March 14, 2027
    assert "UTC+3" in E.raw_label("2027-01-12T14:00:00+03:00") and "not stated" in E.raw_label("2027-01-12T14:00:00")

def test_noon_midnight_and_24_hour_times():
    assert one("Questions are due by noon Eastern on January 5, 2027.", "questions")["when"] == "12:00 p.m. Eastern"
    assert one("Questions must be submitted by January 5, 2027 at 1500 hours EST.", "questions")["when"] == "3:00 p.m. Eastern"
    e = one("Questions must be submitted no later than January 5, 2027 at midnight Eastern time.", "questions")
    assert "midnight" in e["when"] and not e["utc"] and "start or the end" in e["confirm"]                                                              # never guessed
    assert one("Questions are due January 5, 2027 at 12:30 a.m. ET.", "questions")["time"] == "00:30"

def test_a_time_without_a_zone_is_kept_and_flagged():
    e = one("A mandatory site visit is scheduled for January 7, 2027 at 9:00 a.m. at the main gate.", "site_visit")
    assert e["when"] == "9:00 a.m., time zone not stated" and e["status"] == "unresolved" and not e["utc"] and e["mandatory"] is True
    assert one("Site visit: January 7, 2027 at 9:00 a.m. local time.", "site_visit", "VA")["status"] == "inferred"
    assert one("Site visit: January 7, 2027 at 9:00 a.m. local time.", "site_visit", "TN")["status"] == "unresolved"                                     # Tennessee has two zones
    assert one("Questions are due 1/5/2027 at 2:00.", "questions")["confirm"].startswith("The source gives the time without a.m.")

def test_mandatory_optional_and_unsaid():
    assert one("A pre-bid conference will be held January 7, 2027. Attendance is encouraged but not mandatory.", "pre_bid")["mandatory"] is False
    assert one("A site visit will be held January 7, 2027.", "site_visit")["mandatory"] is None

def test_amended_and_canceled_events_replace_the_earlier_date():
    t = "Site visit January 7, 2027 at 9:00 a.m. Eastern time; attendance is mandatory. Amendment 0002 changed the site visit from January 7, 2027 to January 14, 2027 at 1:00 p.m. Eastern time."
    ev = [e for e in E.from_text(t) if e["kind"] == "site_visit"]; assert len(ev) == 1
    e = ev[0]; assert e["date"] == "2027-01-14" and e["revision"] == "Amendment 0002" and e["superseded"][0]["date"] == "2027-01-07" and e["mandatory"] is True
    c = one("Site visit January 7, 2027 at 9:00 a.m. Eastern time. The site visit has been cancelled.", "site_visit"); assert c["cancelled"]

def test_ics_is_valid_and_keeps_times_ids_and_wording():
    t = ("A site visit will be held on December 31, 2026 at 10:00 a.m. Eastern time; attendance is mandatory. Questions must be submitted by email no later than December 30, 2026 at 2:00 p.m. Eastern time. "
         "A pre-bid conference will be held on December 31, 2026 at 8:00 a.m.")
    o = {"id": "x", "due_date": "2027-01-03", "response_deadline_raw": "2027-01-03T14:00:00-05:00", "sam_notice_id": "n", "pop_state": "VA"}
    ev = sorted(E.for_notice(o, t), key=E.sort_key)
    for e in ev: e.update(owner="x", title="HVAC, Building 214; Norfolk \\ base", source_label="Notice text")
    assert [e["kind"] for e in ev] == ["questions", "pre_bid", "site_visit", "bid_deadline"]                                                             # across the year boundary
    raw = E.ics(ev).encode(); P = parse(raw)
    assert all(len(l) <= 75 for l in raw.split(b"\r\n"))
    q, v, b, c = (next(x for s, x in P.items() if s.startswith(k)) for k in ("Questions due", "Mandatory site visit", "Pre-bid conference", "Bid due"))
    assert q["dtstart"].dt == datetime(2026, 12, 30, 19, tzinfo=UTC) and v["dtstart"].dt == datetime(2026, 12, 31, 15, tzinfo=UTC) and c["dtstart"].dt == datetime(2027, 1, 3, 19, tzinfo=UTC)
    assert b["dtstart"].dt == date(2026, 12, 31) and "8:00 a.m., time zone not stated" in str(b["summary"])                                              # all-day, time kept in the title
    assert "10:00 a.m. Eastern" in str(v["description"]) and "Source wording" in str(v["description"]) and "HVAC, Building 214; Norfolk \\ base" in str(v["summary"])
    ids = {str(x["uid"]) for x in P.values()}; assert len(ids) == 4
    ev2 = E.for_notice(o, t.replace("December 31, 2026 at 10:00", "January 2, 2027 at 11:00"));
    for e in ev2: e.update(owner="x", title="t")
    assert {E.uid("x", e) for e in ev2} == ids                                                                                                           # a moved date keeps its identifier

def _acct():
    h = {"Authorization": "Bearer " + client.post("/api/signup", json={"email": f"ev-{uuid.uuid4().hex[:8]}@example.com", "password": "ev-password-1", "company_name": "Events Co (fictional)"}).json()["token"]}
    client.put("/api/company", headers=h, json={"naics": ["238220"], "services": ["HVAC"], "regions": ["VA"]}); return h, client.get("/api/company", headers=h).json()["id"]

def test_calendar_page_file_and_notifications_agree_and_stay_in_the_company():
    h, c = _acct(); h2, _ = _acct(); se = D.SessionLocal(); oid = uuid.uuid4().hex[:12]; L = lambda n: (T + timedelta(days=n)).strftime("%B %-d, %Y")
    txt = f"Replace HVAC units. A site visit will be held on {L(4)} at 10:00 a.m. Eastern time; attendance is mandatory. Questions must be submitted by email no later than {L(3)} at 2:00 p.m. Eastern time."
    due = (T + timedelta(days=9)).isoformat()
    se.add(D.Opportunity(id=oid, company_id=c, title="Replace HVAC units, Building 214 (fictional)", naics="238220", status="pursuing", due_date=due, response_deadline_raw=due + "T14:00:00-05:00", description_text=txt, sam_type="Solicitation", pop_state="VA", source="sam.gov", sam_active="Yes")); se.commit(); se.close()
    ev = client.post("/api/calendar", headers=h, json={"ids": []}).json()["events"]; k = {e["kind"]: e for e in ev}
    assert k["questions"]["when"] == "2:00 p.m. Eastern" and k["site_visit"]["when"] == "10:00 a.m. Eastern" and k["site_visit"]["mandatory"] and k["bid_deadline"]["utc"]
    r = client.post("/api/calendar.ics", headers=h, json={"ids": []}); assert r.headers["x-event-count"] == "3" and len(parse(r.content)) == 3
    n = client.get("/api/notifications?refresh=true", headers=h).json()["items"]; body = " ".join(x["body"] for x in n)
    assert "at 10:00 a.m. Eastern" in body and "at 2:00 p.m. Eastern" in body
    assert client.post("/api/calendar", headers=h2, json={"ids": [oid]}).json()["events"] == []
    o = next(x for x in client.get("/api/opportunities", headers=h).json() if x["id"] == oid); assert "10:00 a.m. Eastern" in " ".join(x["text"] for x in o["rec"]["assess"]["checks"])
