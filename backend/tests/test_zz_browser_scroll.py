"""Browser regression test: the detail panel keeps its scroll position and open sections when its data finishes
loading and it re-renders (the "Who has won" jump Mac saw). Runs a local server on a temporary SQLite database and a
headless Chrome. Skipped if no browser is installed."""
import os, sys, socket, subprocess, tempfile, time, shutil, json
import pytest, httpx

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHROME = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
pw = pytest.importorskip("playwright.sync_api")
pytestmark = pytest.mark.skipif(not CHROME, reason="no headless browser")

def _port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

@pytest.fixture(scope="module")
def server():
    port = _port(); db = os.path.join(tempfile.mkdtemp(), "b.db")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("STRIPE", "SAM_", "ANTHROPIC", "RESEND", "PREVIEW", "COPY_"))}
    env.update(DATABASE_URL="sqlite:///" + db, JWT_SECRET="test-secret-browser", CUSTOMER_EMAIL_MODE="off", DISABLE_SCHEDULER="1", PYTHONPATH=ROOT)
    p = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port)], cwd=ROOT, env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    base = f"http://127.0.0.1:{port}"
    for _ in range(60):
        try:
            if httpx.get(base + "/app", timeout=1).status_code == 200: break
        except Exception: pass
        time.sleep(0.5)
    yield base
    p.terminate()
    try: p.wait(10)
    except Exception: p.kill()

def test_panel_keeps_scroll_and_open_sections_on_rerender(server):
    r = httpx.post(server + "/api/signup", json={"email": "scroll-test@example.com", "password": "test-password-1", "company_name": "Scroll Test Co"}, timeout=20)
    assert r.status_code == 200, r.text
    tok = r.json()["token"]; h = {"Authorization": "Bearer " + tok}
    httpx.put(server + "/api/company", headers=h, json={"naics": ["238220"], "services": ["HVAC"], "regions": ["VA"], "bonding_capacity": 2_000_000}, timeout=20)
    long_scope = " ".join(["Replace the rooftop HVAC units and controls."] * 400)
    o = httpx.post(server + "/api/opportunities", headers=h, json={"title": "Replace HVAC Building 12", "agency": "Department of Veterans Affairs", "naics": "238220",
                   "location": "VA", "due_date": "2027-03-01", "value": 0, "set_aside": "None", "scope": long_scope}, timeout=20)
    assert o.status_code == 200, o.text
    oid = o.json()["id"]
    with pw.sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": 1280, "height": 800})
        pg.route("**/*", lambda rt: rt.continue_() if rt.request.url.startswith(server) else rt.abort())
        pg.goto(server + "/app")
        pg.evaluate("t => localStorage.setItem('cb_token', t)", tok)
        pg.goto(server + "/app")
        pg.wait_for_function("() => typeof S !== 'undefined' && S.loaded", timeout=30000)
        pg.evaluate("id => openOpp(id)", oid)
        pg.wait_for_selector("#panel .scroll", timeout=10000)
        # Make sure there is something to scroll, then scroll down and open every section.
        pg.evaluate("""() => { const sc=document.querySelector('#panel .scroll'); const pad=document.createElement('div'); pad.style.height='3000px'; pad.dataset.pad=1; sc.appendChild(pad);
                         document.querySelectorAll('#panel details').forEach(d=>d.open=true); sc.scrollTop=900; }""")
        before = pg.evaluate("() => ({top: document.querySelector('#panel .scroll').scrollTop, open: [...document.querySelectorAll('#panel details')].filter(d=>d.open).length})")
        assert before["top"] > 0
        # Simulate data arriving (firms, intel or checklist), which re-renders the panel. The padding goes away with
        # the re-render, so give the new content the same height before the browser restores the position.
        pg.add_style_tag(content="#panel .scroll::after{content:'';display:block;height:3000px}")
        pg.evaluate("() => renderPanel()")
        after = pg.evaluate("() => ({top: document.querySelector('#panel .scroll').scrollTop, open: [...document.querySelectorAll('#panel details')].filter(d=>d.open).length})")
        assert abs(after["top"] - before["top"]) <= 2, (before, after)
        assert after["open"] == before["open"]
        # Opening a different contract starts at the top.
        pg.evaluate("() => { document.querySelector('#panel').dataset.sel='other'; renderPanel(); }")
        assert pg.evaluate("() => document.querySelector('#panel .scroll').scrollTop") == 0
        b.close()

def test_calendar_sorts_by_time_groups_by_calendar_week_and_exports_ics(server):
    with pw.sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        pg = b.new_page()
        pg.route("**/*", lambda rt: rt.continue_() if rt.request.url.startswith(server) else rt.abort())
        pg.goto(server + "/app")
        res = pg.evaluate("""() => {
          const ev=[{date:'2027-01-08',raw:'2027-01-08T14:00:00-05:00',title:'B',id:'2',src:'SAM.gov',due:true},
                    {date:'2027-01-08',raw:'2027-01-08T10:00:00-06:00',title:'A, roof; HVAC',id:'1',src:'SAM.gov',due:true},
                    {date:'2027-01-08',raw:'',title:'C',id:'3',src:'Notice text',kind:'site_visit'}];
          const sorted=[...ev].sort(calCmp).map(e=>e.title);
          return {sorted, ics: icsFor(ev)}; }""")
        assert res["sorted"] == ["A, roof; HVAC", "B", "C"]      # 10:00 CT is 16:00 UTC, before 2:00 PM ET (19:00 UTC); untimed last
        ics = res["ics"]
        assert ics.startswith("BEGIN:VCALENDAR") and ics.count("BEGIN:VEVENT") == 3
        assert "DTSTART:20270108T190000Z" in ics and "DTSTART:20270108T160000Z" in ics and "DTSTART;VALUE=DATE:20270108" in ics
        assert "SUMMARY:Bid due: A\\, roof\\; HVAC" in ics
        b.close()

def test_checker_three_steps_then_signup_carries_answers(server):
    fake = {"profile": {"trades": ["HVAC"], "services": [], "states": ["VA", "MD"], "certifications": ["SDVOSB"], "bonding_capacity": 2000000,
                        "naics": ["238220"], "trade_keys": ["hvac"]},
            "windows": {k: {"available": True, "strong": 3, "review": 2, "early": 1} for k in ("30", "60", "90")},
            "rate": {"strong_per_month": 3.1, "relevant_per_month": 5, "window_days": 90, "median_days_between": 6},
            "open_now": {"total": 4, "strong": 2}, "verdict": {"level": "good", "title": "Enough work", "text": "x"}, "examples": [],
            "data": {"history_from": "2026-09-22", "as_of": "2026-12-21", "source": "SAM.gov"}}
    with pw.sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": 1280, "height": 900})
        def route(rt):
            u = rt.request.url
            if not u.startswith(server): return rt.abort()
            if u.endswith("/api/coverage/check"): return rt.fulfill(status=200, content_type="application/json", body=json.dumps(fake))
            if u.endswith("/api/coverage/options"): return rt.fulfill(status=200, content_type="application/json", body=json.dumps({"trades": [{"key": "hvac", "label": "HVAC"}], "certifications": []}))
            return rt.continue_()
        pg.route("**/*", route)
        pg.goto(server + "/check")
        pg.wait_for_selector("#covForm")
        pg.click("button.btn.primary")                                   # step 1 with nothing picked: error
        assert "Pick at least one trade" in pg.inner_text("#covErr")
        pg.check("[data-covtrade=hvac]"); pg.click("button.btn.primary")
        pg.wait_for_selector("[data-covstate=VA]"); pg.click("[data-covstate=VA]"); pg.click("[data-covstate=MD]"); pg.click("button.btn.primary")
        pg.wait_for_selector("#covBond"); pg.click("button.btn.primary")
        pg.wait_for_selector("#covRes")
        assert "Is it worth $299 a month?" in pg.inner_text("#covRes")      # the advertised price comes from the server
        pg.click("#covRes [data-auth=signup]")
        pg.wait_for_selector("#signupForm")
        assert "market check answers" in pg.inner_text("#signupForm")
        pg.click("[data-pwtoggle=suPw]"); assert pg.get_attribute("#suPw", "type") == "text"
        pg.fill("input[name=company]", "Carry Over Mechanical"); pg.fill("input[name=email]", "carry@example.com"); pg.fill("#suPw", "carry-over-1")
        pg.click("#signupForm button.btn.primary")
        pg.wait_for_selector(".obwrap h2", timeout=20000)
        txt = pg.inner_text(".obwrap")
        assert "What jobs do you want" in txt and "2,000,000" in pg.input_value("#obBond") and "from your market check" in txt     # name, work and states are not asked again
        tok = pg.evaluate("() => localStorage.getItem('cb_token')")
        co = httpx.get(server + "/api/company", headers={"Authorization": "Bearer " + tok}).json()
        assert co["naics"] == ["238220"] and co["regions"] == ["VA", "MD"] and co["certifications"] == ["SDVOSB"] and co["bonding_capacity"] == 2000000
        assert pg.evaluate("() => localStorage.getItem('cb_cov')") is None
        b.close()
