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
