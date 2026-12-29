"""Dec 24 cycle end to end in a real headless browser, with AI unavailable (no API key): pursue a contract, review the
contract-specific checklist, add past performance, create and save an editable proposal, sign out and back in, recover
it, export a Word file and open it, record the submission, see the deadline on the calendar, record a win, see
Insights update, and save and edit a Field Report. Then the same pages at phone width. Fictional company and data."""
import os, io, json, time
import pytest, httpx
from test_zz_e2e import env, CHROME, _seed, SHOTS, pw   # noqa: F401  (shared server fixture and seed data)

pytestmark = pytest.mark.skipif(not CHROME, reason="no headless browser")


def _shot(pg, name):
    if SHOTS:
        os.makedirs(SHOTS, exist_ok=True); pg.screenshot(path=os.path.join(SHOTS, name + ".png"))


def _no_overflow(pg):
    return pg.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth + 1")


def test_proposal_to_win_and_field_report(env):
    base, db = env
    email, pwd = "tidewater-v3@example.com", "tidewater-pass-1"
    tok = httpx.post(base + "/api/signup", json={"email": email, "password": pwd, "company_name": "Tidewater Mechanical (fictional)"}).json()["token"]
    h = {"Authorization": "Bearer " + tok}
    httpx.put(base + "/api/company", headers=h, json={"naics": ["236220", "238220", "238160"], "services": ["HVAC", "roof replacement", "roofing"],
              "regions": ["VA", "MD", "DC"], "bonding_capacity": 2_000_000, "uei": "TDWM12345678"})
    _seed(db, httpx.get(base + "/api/company", headers=h).json()["id"])
    errs = []
    with pw.sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": 1366, "height": 900}, accept_downloads=True); pg.on("dialog", lambda d: d.accept())
        pg.on("pageerror", lambda ex: errs.append(str(ex)))
        pg.route("**/*", lambda rt: rt.continue_() if rt.request.url.startswith(base) else rt.abort())
        pg.goto(base + "/app"); pg.evaluate("t => localStorage.setItem('cb_token', t)", tok); pg.goto(base + "/app?r=1#/opps")
        pg.wait_for_function("() => typeof S !== 'undefined' && S.loaded", timeout=30000); pg.wait_for_timeout(500)
        dscr = pg.evaluate("() => S.opps.find(o=>o.title.startsWith('DSCR')).id")
        # restrictions are visible, dimension by dimension
        pg.evaluate("id => openOpp(id)", dscr); pg.wait_for_selector("#panel .decision")
        t = pg.inner_text("#panel")
        assert "within 120 miles" in t and "Geographic eligibility" in t and "Financial feasibility" in t
        # pursue -> contract-specific checklist; add an own task
        pg.click('#panel [data-status="pursuing"]'); pg.wait_for_selector("#panel .cli2", timeout=10000)
        t = pg.inner_text("#panel"); assert "Required" in t and "Submit by" in t
        pg.fill('#panel form[data-cladd2] input[name=text]', 'Call surety about the bid bond'); pg.click('#panel form[data-cladd2] button'); pg.wait_for_timeout(700)
        items = httpx.get(base + f"/api/opportunities/{dscr}/checklist", headers=h).json()["items"]
        assert any(i.get("custom") and "surety" in i["text"] for i in items)
        # past performance in the Library (through the UI)
        pg.evaluate("() => { closePanel(true); P.libTab='pp'; go('library'); }"); pg.wait_for_timeout(600)
        pg.click('[data-ppnew]'); pg.wait_for_selector('#ppForm')
        pg.fill('#ppForm input[name=project_name]', 'Fort Lee Building 12 roof (fictional)'); pg.fill('#ppForm input[name=customer]', 'USACE Norfolk District')
        pg.fill('#ppForm input[name=contract_value]', '640,000'); pg.fill('#ppForm textarea[name=work_performed]', 'Self-performed tear-off and TPO installation')
        pg.click('#ppForm button.primary'); pg.wait_for_timeout(800)
        assert httpx.get(base + "/api/past-performance", headers=h).json()[0]["contract_value"] == 640000
        # proposal from the pursued contract
        pg.evaluate("id => { go('opps'); openOpp(id); }", dscr); pg.wait_for_selector('#panel .pf [data-propstart]'); pg.click('#panel .pf [data-propstart]')
        pg.wait_for_selector('[data-ptab="work"]', timeout=10000)
        t = pg.inner_text("main"); assert "How and where to submit" in t and "What the labels mean" in t
        pg.click('.steps [data-ptab="work"]'); first = pg.evaluate("() => P.pdraft.sections[0].key")
        pg.click(f'.pwlist [data-psec="{first}"]'); pg.click('[data-pdraft="draft"]'); pg.wait_for_selector('#pcand')
        pg.click('[data-pcand="use"]'); pg.wait_for_timeout(900)
        assert "[[ADD:" in pg.input_value('#pedit') and "certified" not in pg.input_value('#pedit').lower()
        if not pg.evaluate("() => P.pdraft.sections.find(s=>s.key==='past_performance').included"):
            pg.click('.pwlist [data-psec="past_performance"]'); pg.check('[data-pinc]'); pg.wait_for_timeout(300)
        pg.click('.pwlist [data-psec="past_performance"]')
        val = pg.evaluate("() => document.querySelector('[data-pinsert] option[value^=\"pp:\"]').value")
        pg.select_option('[data-pinsert]', val); pg.wait_for_timeout(800)
        assert "USACE Norfolk District" in pg.input_value('#pedit')
        pg.fill('#pedit', pg.input_value('#pedit') + "\n\nWe coordinated phasing with the installation.")
        pg.click('[data-psave]'); pg.wait_for_timeout(1200)
        pid = pg.evaluate("() => S.viewArg")
        _shot(pg, "v3-proposal-workspace")
        # sign out, sign back in, recover the saved proposal
        pg.evaluate("() => logout()"); pg.wait_for_selector('#loginForm')
        pg.fill('#loginForm input[name=email]', email); pg.fill('#loginForm input[name=password]', pwd); pg.press('#loginForm input[name=password]', 'Enter')
        pg.wait_for_function("() => S.loaded", timeout=20000)
        pg.evaluate("id => go('proposal/'+id)", pid); pg.wait_for_selector('[data-ptab="work"]', timeout=10000)
        pg.click('.steps [data-ptab="work"]'); pg.click('.pwlist [data-psec="past_performance"]')
        assert "coordinated phasing" in pg.input_value('#pedit')
        # review lists the gaps; export a Word file and open it
        pg.click('.steps [data-ptab="review"]'); pg.wait_for_timeout(600); assert "does not check compliance" in pg.inner_text("main")
        pg.click('.steps [data-ptab="export"]')
        with pg.expect_download() as dl: pg.click('[data-pexport="docx"]')
        path = dl.value.path()
        if SHOTS: dl.value.save_as(os.path.join(SHOTS, "sample-proposal.docx"))
        from docx import Document
        doc = Document(path)
        assert any(pp.style.name.startswith("Heading 1") and pp.text == "Relevant past performance" for pp in doc.paragraphs)
        assert any("coordinated phasing" in pp.text for pp in doc.paragraphs)
        # record the external submission
        pg.fill('#psubForm input[name=at]', time.strftime("%Y-%m-%d")); pg.click('#psubForm button'); pg.wait_for_timeout(1200)
        o = next(x for x in httpx.get(base + "/api/opportunities", headers=h).json() if x["id"] == dscr)
        assert o["status"] == "submitted"
        # the deadline is on the calendar
        pg.evaluate("() => go('cal')"); pg.wait_for_timeout(600); assert "DSCR" in pg.inner_text("main")
        # record a win with the award amount; Insights updates
        pg.evaluate("id => { go('pipe'); openOpp(id); }", dscr); pg.wait_for_selector('#panel [data-status="won"]'); pg.click('#panel [data-status="won"]'); pg.wait_for_timeout(800)
        pg.wait_for_selector('#outForm'); pg.fill('#outForm input[name=val]', '612,000'); pg.fill('#outForm textarea[name=notes]', 'Kickoff in February.'); pg.click('#outForm button'); pg.wait_for_timeout(800)
        o = next(x for x in httpx.get(base + "/api/opportunities", headers=h).json() if x["id"] == dscr)
        assert o["status"] == "won" and o["outcome_value"] == 612000, (o["status"], o.get("outcome_value"))
        an = httpx.get(base + "/api/analytics", headers=h).json()
        assert an["won"] == 1 and an["won_value"] == 612000
        pg.evaluate("() => { closePanel(true); go('insights'); }"); pg.wait_for_timeout(1500)
        ins = pg.inner_text("main"); assert "Won" in ins and "$612K" in ins
        # field report: notes -> draft -> edit -> final, with history
        pg.evaluate("() => go('field')"); pg.wait_for_timeout(600)
        pg.fill('[data-frin="project_name"]', 'Bldg 4 HVAC replacement (fictional)')
        pg.fill('[data-frin="notes"]', 'Crew of 6 on site 7 to 3:30. Removed old air handler. Crane delayed 2 hours by wind.')
        pg.click('[data-frmode="structure"]'); pg.wait_for_selector('[data-frsec="0"]', timeout=10000)
        assert any("Silence is not a statement" in v for v in pg.eval_on_selector_all("[data-frsec]", "els => els.map(e => e.value)"))
        pg.fill('[data-frsec="0"]', 'Removed old air handler from the roof.'); pg.click('[data-frsave="final"]'); pg.wait_for_timeout(900)
        reps = httpx.get(base + "/api/field-reports", headers=h).json()
        assert reps[0]["status"] == "final" and reps[0]["revisions"] == 1
        # phone width: the new pages fit
        pg.set_viewport_size({"width": 390, "height": 844})
        for v in ("pipe", "props", "proposal/" + pid, "field", "notif", "library", "settings"):
            pg.evaluate("v => go(v)", v); pg.wait_for_timeout(700)
            wide = pg.evaluate("() => [...document.querySelectorAll('main *')].filter(e => e.getBoundingClientRect().right > window.innerWidth + 1).slice(0, 4).map(e => e.tagName + '.' + e.className + ' ' + Math.round(e.getBoundingClientRect().right) + ' ' + (e.textContent||'').slice(0, 50))")
            assert _no_overflow(pg), f"{v} overflows at 390px: {wide}"
            _shot(pg, "v3-phone-" + v.split("/")[0])
        b.close()
    assert not errs, errs
