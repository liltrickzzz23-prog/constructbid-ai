"""End-to-end scenario in a real (headless) browser against a local server and a temporary database, with notices
taken from Mac's walkthrough (posted before Dec 22, so outside the benchmark holdout). Also basic accessibility checks
and, when SHOT_DIR is set, desktop and phone screenshots for the review."""
import os, sys, json, socket, subprocess, tempfile, time, shutil, uuid
from datetime import date, timedelta
import pytest, httpx

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHROME = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
pw = pytest.importorskip("playwright.sync_api")
pytestmark = pytest.mark.skipif(not CHROME, reason="no headless browser")
SHOTS = os.environ.get("SHOT_DIR")

DSCR = ("This acquisition is set-aside for 100% small businesses. The North American Industry Classification System (NAICS) Code is 238150 "
        "(Roofing Contractors). The small business size standard is $19M. Partial proposals will not be accepted. In order for an offer to be "
        "considered for award, the contractor must own, possess, or otherwise control a bona fide place of business from which mobilization occurs "
        "within 120 miles of DSCR. A site visit will be held 12/03/2026 @1000. See p.46 of SOW for map for location of DSCR Building 70. "
        "Questions are due on December 8, 2026, end of day.")
NIH = ("BONDING CAPACITY Offerors competing for an unrestricted/full-and-open award shall provide evidence from their surety demonstrating, at a minimum, "
       "bonding capacity of: $100 million for a single project; and $300 million aggregate bonding capacity. Offerors competing for an award under a small "
       "business reserve shall provide evidence from their surety demonstrating, at a minimum, bonding capacity of: $3 million for a single project; and "
       "$10 million aggregate bonding capacity.")

def _port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

@pytest.fixture(scope="module")
def env():
    port = _port(); db = os.path.join(tempfile.mkdtemp(), "e2e.db")
    e = {k: v for k, v in os.environ.items() if not k.startswith(("STRIPE", "SAM_", "ANTHROPIC", "RESEND", "PREVIEW", "COPY_"))}
    e.update(DATABASE_URL="sqlite:///" + db, JWT_SECRET="test-secret-e2e", CUSTOMER_EMAIL_MODE="off", DISABLE_SCHEDULER="1", PYTHONPATH=ROOT)
    p = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port)], cwd=ROOT, env=e, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    base = f"http://127.0.0.1:{port}"
    for _ in range(60):
        try:
            if httpx.get(base + "/app", timeout=1).status_code == 200: break
        except Exception: pass
        time.sleep(0.5)
    yield base, db
    p.terminate()
    try: p.wait(10)
    except Exception: p.kill()

def _seed(db, company_id):
    os.environ["DATABASE_URL"] = "sqlite:///" + db
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.database import Opportunity
    se = sessionmaker(bind=create_engine("sqlite:///" + db))()
    d = lambda n: (date.today() + timedelta(days=n)).isoformat()
    rows = [("DSCR Building 70 Roof Replacement", "238160", "Z2FZ", "Small Business", "Richmond", "VA", d(6), DSCR),
            ("NIH Multiple-Award Construction Contract (MACC)", "236220", "Y1JZ", "Full & Open", "Bethesda", "MD", d(17), NIH),
            ("Rental of 70 Ton AC Unit with Heaters", "532490", "W041", "Full & Open", "Norfolk", "VA", d(9), "Contractor shall provide rental of one 70 ton AC unit."),
            ("Replace HVAC System and Components at CAD593", "238220", "Z2JZ", "Full & Open", "Quantico", "VA", d(12), "Replace the HVAC system and controls."),
            ("Tower Roof Replacement with Guardrails, USDA Beltsville", "238160", "Z2FZ", "Small Business", "Beltsville", "MD", d(21), "Roof replacement and guardrails.")]
    for t, n, psc, sa, city, st, due, txt in rows:
        se.add(Opportunity(id="opp-" + uuid.uuid4().hex[:8], company_id=company_id, title=t, agency="DEPT OF DEFENSE.DLA", naics=n, psc_code=psc, set_aside=sa,
                           pop_city=city, pop_state=st, location=st, due_date=due, response_deadline_raw=due + "T14:00:00-05:00", description_text=txt,
                           source="sam.gov", sam_type="Combined Synopsis/Solicitation", sam_sol_number="SOL-" + uuid.uuid4().hex[:6], scope=txt[:200], value=0))
    se.commit(); se.close()

def _a11y(pg):
    """Basic checks: every button and link has a name, every input has a label, images have alt text, one h1."""
    return pg.evaluate("""() => {
      const bad=[];
      document.querySelectorAll('button,a[href]').forEach(b=>{ if(b.offsetParent===null) return; const n=(b.getAttribute('aria-label')||b.textContent||b.title||'').trim(); if(!n) bad.push('unnamed '+b.tagName+' '+b.outerHTML.slice(0,80)); });
      document.querySelectorAll('input:not([type=hidden]):not([tabindex="-1"]),select,textarea').forEach(i=>{ if(i.offsetParent===null||i.hidden) return; const lab=i.closest('label')||(i.id&&document.querySelector('label[for="'+i.id+'"]'))||i.getAttribute('aria-label')||i.closest('.fld'); if(!lab) bad.push('unlabelled '+i.outerHTML.slice(0,80)); });
      document.querySelectorAll('img').forEach(i=>{ if(!i.hasAttribute('alt')) bad.push('img without alt'); });
      const h1=[...document.querySelectorAll('h1')].filter(h=>h.offsetParent!==null).length; if(h1>1) bad.push(h1+' h1 elements');
      return bad; }""")

def _shot(pg, name):
    if SHOTS:
        os.makedirs(SHOTS, exist_ok=True); pg.screenshot(path=os.path.join(SHOTS, name + ".png"), full_page=False)

def test_contractor_scenario(env):
    base, db = env
    r = httpx.post(base + "/api/signup", json={"email": "e2e@example.com", "password": "e2e-password-1", "company_name": "Atlantic Mechanical & Construction"}, timeout=20).json()
    tok = r["token"]; h = {"Authorization": "Bearer " + tok}
    httpx.put(base + "/api/company", headers=h, json={"naics": ["236220", "238220", "238160"], "services": ["HVAC", "commercial renovation", "HVAC installation", "roof replacement", "roofing"],
                                                      "regions": ["VA", "MD", "DC"], "bonding_capacity": 2_000_000}, timeout=20)
    cid = httpx.get(base + "/api/company", headers=h).json()["id"]
    _seed(db, cid)
    issues = {}
    with pw.sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        for vp, tag in (({"width": 1366, "height": 900}, "desktop"), ({"width": 390, "height": 844}, "phone")):
            pg = b.new_page(viewport=vp)
            pg.route("**/*", lambda rt: rt.continue_() if rt.request.url.startswith(base) else rt.abort())
            pg.goto(base + "/app"); pg.evaluate("t => localStorage.setItem('cb_token', t)", tok); pg.goto(base + "/app?r=1#/today")
            pg.wait_for_function("() => typeof S !== 'undefined' && S.loaded", timeout=30000)
            pg.wait_for_timeout(400); _shot(pg, f"{tag}-today"); issues[f"{tag} today"] = _a11y(pg)
            txt = pg.inner_text("main")
            assert "open lead" in txt
            pg.evaluate("() => go('opps')"); pg.wait_for_timeout(300); _shot(pg, f"{tag}-opportunities"); issues[f"{tag} opportunities"] = _a11y(pg)
            assert "Rental of 70 Ton" not in pg.inner_text(".rows")              # rental work is in Not a fit, not To review
            rows = pg.inner_text(".rows")
            assert "Eligibility to confirm" in rows                               # DSCR: the 120-mile rule is not confirmed
            n_confirm = pg.evaluate("() => S.opps.filter(o=>o.insight_group==='actionable'&&(o.rec.assess||{}).eligibility==='unconfirmed').length")
            assert n_confirm >= 1 and rows.count("Eligibility to confirm") + rows.count("Bonding to confirm") == n_confirm
            dscr = pg.evaluate("() => S.opps.find(o=>o.title.startsWith('DSCR')).id")
            pg.evaluate("id => openOpp(id)", dscr); pg.wait_for_selector("#panel .decision"); pg.wait_for_timeout(300)
            panel = pg.inner_text("#panel")
            assert "Eligibility to confirm" in panel and "Not confirmed yet" in panel and "120 miles" in panel and "Decide now" not in panel.split("What is the work?")[0]
            _shot(pg, f"{tag}-detail-dscr"); issues[f"{tag} detail"] = _a11y(pg)
            if tag == "desktop":
                nih = pg.evaluate("() => S.opps.find(o=>o.title.startsWith('NIH')).id")
                pg.evaluate("id => openOpp(id)", nih); pg.wait_for_selector("#panel .decision"); pg.wait_for_timeout(200)
                assert "$3M single project" in pg.inner_text("#panel"); _shot(pg, "desktop-detail-nih")
                pg.evaluate("id => openOpp(id)", dscr); pg.wait_for_selector("#panel .decision")
                pg.click('#panel [data-status="pursuing"]'); pg.wait_for_timeout(800)
                pg.wait_for_selector("#panel .cli2", timeout=10000)
                cl = pg.inner_text("#panel")
                assert "within 120 miles" in cl and "Submit by" in cl and "Decide now" not in cl
                _shot(pg, "desktop-checklist")
                pg.click("#panel .cli2 .ckbox"); pg.wait_for_timeout(500)
                assert httpx.get(base + "/api/checklists", headers=h).json()[dscr]["done"] == 1
                pg.click('#panel [data-status="submitted"]'); pg.wait_for_timeout(800)
                pg.wait_for_selector("#subForm")
                pg.fill("#subForm input[name=amt]", "412,500"); pg.click("#subForm button.primary"); pg.wait_for_timeout(600)
                o = [x for x in httpx.get(base + "/api/opportunities", headers=h).json() if x["id"] == dscr][0]
                assert o["status"] == "submitted" and o["bid_amount"] == 412500 and o["submitted_at"]
                pg.evaluate("() => { closePanel&&closePanel(true); go('pipe'); }"); pg.wait_for_timeout(400)
                assert "$413K bid" in pg.inner_text("main") or "412" in pg.inner_text("main")
                _shot(pg, "desktop-pipeline"); issues["desktop pipeline"] = _a11y(pg)
                pg.evaluate("() => go('cal')"); pg.wait_for_timeout(400); _shot(pg, "desktop-calendar"); issues["desktop calendar"] = _a11y(pg)
                pg.evaluate("() => go('insights')"); pg.wait_for_timeout(500); _shot(pg, "desktop-insights"); issues["desktop insights"] = _a11y(pg)
                assert "add up to" in pg.inner_text("main")
                pg.evaluate("() => go('company')"); pg.wait_for_timeout(600); _shot(pg, "desktop-company")
                pg.evaluate("() => go('library')"); pg.wait_for_timeout(400); _shot(pg, "desktop-library")
            pg.close()
        pg = b.new_page(viewport={"width": 1366, "height": 900})
        pg.route("**/*", lambda rt: rt.continue_() if rt.request.url.startswith(base) else rt.abort())
        pg.goto(base + "/"); pg.wait_for_timeout(300); _shot(pg, "desktop-landing"); issues["landing"] = _a11y(pg)
        pg.goto(base + "/check"); pg.wait_for_selector("#covForm", timeout=15000); _shot(pg, "desktop-checker"); issues["checker"] = _a11y(pg)
        pg.set_viewport_size({"width": 390, "height": 844}); pg.goto(base + "/"); pg.wait_for_timeout(300); _shot(pg, "phone-landing")
        b.close()
    if SHOTS: json.dump(issues, open(os.path.join(SHOTS, "a11y.json"), "w"), indent=1)
    flat = [f"{k}: {x}" for k, v in issues.items() for x in v]
    assert not flat, "\n".join(flat[:20])
