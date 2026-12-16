"""Email links must open the exact opportunity for the right company, survive login, and never expose another company's data."""
import os, re, html as H
from datetime import date, timedelta
import pytest
from tests.test_sync import client, _cid            # same app and database as the other tests

def _account(email, company):
    r = client.post("/api/signup", json={"email": email, "password": "pw123456", "company_name": company})
    if r.status_code == 400: r = client.post("/api/login", json={"email": email, "password": "pw123456"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}

@pytest.fixture(scope="module")
def auth():
    return _account("links@example.com", "Links Co")
from app import links as LINKS, email_templates as TPL
from app.database import SessionLocal, Opportunity

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

@pytest.fixture(scope="module")
def other():
    h = _account("other@example.com", "Other Co")
    return h, _cid(h)

@pytest.fixture(scope="module")
def opps(auth):
    cid = _cid(auth); se = SessionLocal()
    rows = {"open": ("lnk-open1", "NL001", 30), "closed": ("lnk-closed1", "NL002", -3), "moved": ("lnk-new1", "NL003", 20)}
    for k, (oid, n, d) in rows.items():
        se.merge(Opportunity(id=oid, company_id=cid, title=f"Link test {k}", agency="VA", source="sam.gov", sam_notice_id=n,
                             due_date=(date.today() + timedelta(days=d)).isoformat()))
    se.commit(); se.close()
    return cid, rows

def _q(url): return url.split("?", 1)[1]

def test_every_opportunity_link_in_every_template_is_the_same_signed_link(auth, opps):
    cid, rows = opps
    o = {"id": "lnk-open1", "sam_notice_id": "NL001", "title": "Link test open: HVAC upgrade", "due_date": (date.today() + timedelta(days=30)).isoformat(), "score": 80}
    expect = LINKS.opp_link(cid, o)
    assert "opp=lnk-open1" in expect and f"c={cid}" in expect and "n=NL001" in expect and "&s=" in expect
    co = {"id": cid, "name": "Test Co", "services": ["HVAC"]}
    stats = {"new_this_week": 0, "strong_open": 1, "due_14": 0, "pursuing": 0, "submitted": 0, "pipeline_value": 0, "upcoming": [o]}
    for subj, html, text in (TPL.notification(co, [o]), TPL.digest(co, [o], "Daily Digest"), TPL.weekly(co, stats)):
        hrefs = [H.unescape(h) for h in re.findall(r'href="([^"]+)"', html)]
        opp_links = [h for h in hrefs if "opp=" in h]
        assert opp_links and set(opp_links) == {expect}, subj              # title and View details: one exact link
        assert all(LINKS.settings_link(cid) == h for h in hrefs if "view=settings" in h)
    assert expect in TPL.notification(co, [o])[2]                         # plain-text version too
    _, ohtml, otext = TPL.onboarding("Test Co", "Mac", cid)
    assert H.unescape(re.search(r'href="([^"]*view=settings[^"]*)"', ohtml).group(1)) == LINKS.settings_link(cid) and LINKS.settings_link(cid) in otext

def test_link_opens_the_exact_opportunity(auth, opps):
    cid, _ = opps
    r = client.get("/api/links/resolve?" + _q(LINKS.opp_link(cid, {"id": "lnk-open1", "sam_notice_id": "NL001"})), headers=auth).json()
    assert r["status"] == "ok" and r["id"] == "lnk-open1" and not r["moved"]

def test_wrong_company_is_told_so_and_sees_nothing_of_the_other_company(auth, opps, other):
    cid, _ = opps; oh, ocid = other
    r = client.get("/api/links/resolve?" + _q(LINKS.opp_link(cid, {"id": "lnk-open1", "sam_notice_id": "NL001"})), headers=oh)
    assert r.json() == {"status": "wrong_account", "signed_in_as": "Other Co"}     # nothing about the target company or opportunity
    s = client.get("/api/links/resolve?" + _q(LINKS.settings_link(cid)), headers=oh).json()
    assert s == {"status": "wrong_account", "signed_in_as": "Other Co"}
    # an unsigned or re-signed link cannot reach another company's opportunity either
    assert client.get("/api/links/resolve?opp=lnk-open1", headers=oh).json()["status"] == "removed"
    forged = LINKS.opp_link(cid, {"id": "lnk-open1", "sam_notice_id": "NL001"}).replace(f"c={cid}", f"c={ocid}")
    assert client.get("/api/links/resolve?" + _q(forged), headers=oh).json()["status"] == "invalid"

def test_logged_out_link_requires_sign_in(opps):
    cid, _ = opps
    assert client.get("/api/links/resolve?" + _q(LINKS.opp_link(cid, {"id": "lnk-open1"}))).status_code == 401

def test_closed_removed_updated_and_tampered_links(auth, opps):
    cid, _ = opps
    r = client.get("/api/links/resolve?" + _q(LINKS.opp_link(cid, {"id": "lnk-closed1", "sam_notice_id": "NL002"})), headers=auth).json()
    assert r["status"] == "closed" and r["id"] == "lnk-closed1"
    r = client.get("/api/links/resolve?" + _q(LINKS.opp_link(cid, {"id": "lnk-gone", "sam_notice_id": "NL404"})), headers=auth).json()
    assert r["status"] == "removed"
    old_due = (date.today() + timedelta(days=5)).isoformat()                  # row replaced by a later import; same notice
    r = client.get("/api/links/resolve?" + _q(LINKS.opp_link(cid, {"id": "lnk-oldrow", "sam_notice_id": "NL003", "due_date": old_due})), headers=auth).json()
    assert r["status"] == "ok" and r["id"] == "lnk-new1" and r["moved"] and r["changed"]["due_date"] == (date.today() + timedelta(days=20)).isoformat()
    bad = LINKS.opp_link(cid, {"id": "lnk-open1", "sam_notice_id": "NL001"}).replace("opp=lnk-open1", "opp=lnk-closed1")
    assert client.get("/api/links/resolve?" + _q(bad), headers=auth).json()["status"] == "invalid"
    assert client.get("/api/links/resolve?" + _q(LINKS.settings_link(cid)), headers=auth).json()["status"] == "ok"

@pytest.mark.parametrize("path", ["constructbid-ai-dashboard.html", "../constructbid-ai-dashboard.html"])
def test_dashboard_reads_the_link_before_anything_rewrites_the_address(path):
    """Root cause of the broken email links: the page reset the address to /dashboard at load, before any link code ran,
    and the link settings were declared after that point. The capture must come first, with everything it uses."""
    s = open(os.path.join(ROOT, path)).read()
    call = s.index("\ncaptureLink();")
    first_reset = s.index("history.replaceState({page:'opportunities'},'','/dashboard')")
    assert call < first_reset
    assert s.index("const LINK_KEY=") < call and s.index("function captureLink(") < call
    assert "handleDeepLink()" in s and "/api/links/resolve" in s and "Sign in with a different account" in s

def test_my_link_returns_only_own_opportunities(auth, opps, other):
    cid, _ = opps; oh, _ = other
    r = client.get("/api/links/mine?opp=lnk-open1", headers=auth)
    assert r.status_code == 200 and r.json()["url"] == LINKS.opp_link(cid, {"id": "lnk-open1", "sam_notice_id": "NL001", "due_date": r.json()["url"].split("d=")[1].split("&")[0]})
    assert client.get("/api/links/mine?opp=lnk-open1", headers=oh).status_code == 404
    assert client.get("/api/links/mine?opp=lnk-open1").status_code == 401
