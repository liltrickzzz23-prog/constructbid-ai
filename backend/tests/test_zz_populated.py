"""Browser checks with a full account (the walkthrough company). Earlier layout tests used nearly empty accounts and missed
long set-aside names, long agency names and full filter rows pushing phone pages sideways."""
import os, sys, time, socket, subprocess, tempfile
import pytest
sys.path.insert(0, os.path.dirname(__file__))
from test_zz_e2e import CHROME
BE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
pytestmark = pytest.mark.skipif(not CHROME, reason="no Chrome")


@pytest.fixture(scope="module")
def site():
    import httpx
    from app import database  # noqa: F401  (same code path as the app)
    db = os.path.join(tempfile.mkdtemp(), "p.db")
    e = {k: v for k, v in os.environ.items() if not k.startswith(("STRIPE", "SAM_", "ANTHROPIC", "RESEND", "PREVIEW", "COPY_", "PROPOSAL_AI"))}
    e.update(DATABASE_URL="sqlite:///" + db, JWT_SECRET="populated-secret", CUSTOMER_EMAIL_MODE="off", DISABLE_SCHEDULER="1", SKIP_BACKGROUND_MATCH="1", PYTHONPATH=os.path.join(BE, "tests", "clock") + os.pathsep + BE)
    r = subprocess.run([sys.executable, "-W", "ignore", "-m", "scripts.founder_demo", "local"], cwd=BE, env=e, capture_output=True, text=True); assert "[FOUNDER] done" in r.stdout, r.stdout[-800:]
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    p = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port)], cwd=BE, env=e, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT); base = f"http://127.0.0.1:{port}"
    for _ in range(60):
        try:
            if httpx.get(base + "/app", timeout=1).status_code == 200: break
        except Exception: pass
        time.sleep(.5)
    yield base
    p.terminate()


def _login(b, base, w, h):
    pg = b.new_page(viewport={"width": w, "height": h}); pg.errs = []; pg.on("pageerror", lambda x: pg.errs.append(str(x))); pg.on("dialog", lambda d: d.accept())
    pg.route("**/*", lambda r: r.continue_() if r.request.url.startswith(base) else r.abort())
    pg.goto(base + "/app"); pg.fill("#loginForm input[name=email]", "founder-demo@constructbid.invalid"); pg.fill("#loginForm input[name=password]", "demo-local-password"); pg.press("#loginForm input[name=password]", "Enter")
    pg.wait_for_function("() => typeof S !== 'undefined' && S.loaded", timeout=60000); pg.wait_for_timeout(700); return pg


OV = "() => document.documentElement.scrollWidth - innerWidth"
def test_no_page_scrolls_sideways_with_full_data(site):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        for w in (320, 390, 768, 1280):
            pg = _login(b, site, w, 800)
            for v in ("today", "opps", "pipe", "cal", "props", "library", "field", "insights", "notif", "company", "settings", "onboarding"):
                pg.evaluate(f"() => go('{v}')"); pg.wait_for_timeout(600); assert pg.evaluate(OV) <= 0, (w, v)
            pid = pg.evaluate("() => S.props.find(x=>x.opportunity_title.includes('Building 70')).id"); pg.evaluate("i => go('proposal/'+i)", pid); pg.wait_for_selector("nav.steps .step")
            for t in ("req", "work", "pack", "review", "export"): pg.click(f'nav.steps [data-ptab="{t}"]'); pg.wait_for_timeout(500); assert pg.evaluate(OV) <= 0, (w, t)
            pg.evaluate("() => openOpp(S.opps.find(o=>o.title.includes('School Gym')).id)"); pg.wait_for_timeout(700); tx = pg.inner_text("#panel").upper()
            assert "YOUR FILE" in tx and "NOT SAM.GOV" in tx and "VERIFIED" not in tx; assert not pg.errs, pg.errs; pg.close()
        b.close()


def test_package_notifications_filters_and_starting_list_by_hand(site, tmp_path):
    import zipfile
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"]); pg = _login(b, site, 390, 844)
        # starting list and filters
        pg.evaluate("() => go('opps',{tab:'review'})"); pg.wait_for_timeout(400); pg.click("[data-rf='start']"); pg.wait_for_timeout(300); assert 0 < pg.locator("main .row[data-row]").count() <= 10
        assert not pg.is_visible("[data-f='sa']"); pg.click("[data-filt]"); pg.wait_for_timeout(200); assert pg.is_visible("[data-f='sa']")
        # notifications: tab, read one, count agrees with the badge
        pg.evaluate("() => go('notif')"); pg.wait_for_timeout(700); n = pg.evaluate("() => S.notif.unread"); pg.click("[data-ntab='unread']"); pg.wait_for_timeout(200); assert pg.locator("main .row.unread").count() == n
        pg.click("main .row.unread [data-nread]"); pg.wait_for_timeout(700); assert pg.evaluate("() => S.notif.unread") == n - 1
        pg.click("[data-ntab='changes']"); pg.wait_for_timeout(200); assert "Do next" in pg.inner_text("main")
        # package: attach a file, status follows, the ZIP holds it, the draft survives a reload
        pid = pg.evaluate("() => S.props.find(x=>x.opportunity_title.includes('Building 70')).id"); pg.evaluate("i => { P.ptab='pack'; go('proposal/'+i) }", pid); pg.wait_for_selector(".pkr")
        row = pg.locator(".pkr:has(.pkh b:has-text('SF 1442'))"); iid = row.locator("[data-pkst]").get_attribute("data-pkst"); assert "Missing" in row.inner_text()
        f = tmp_path / "SF1442.pdf"; f.write_bytes(b"%PDF-1.4 fictional signed form"); pg.set_input_files(f'[data-pkfile="{iid}"]', str(f)); pg.wait_for_timeout(1500); pg.select_option(f'[data-pkst="{iid}"]', "signed"); pg.wait_for_timeout(1300)
        assert "In the package" in pg.locator(".pkr:has(.pkh b:has-text('SF 1442'))").inner_text()
        with pg.expect_download() as dl: pg.click("[data-ppack='0']")
        z = zipfile.ZipFile(dl.value.path()); k = next(x for x in z.namelist() if "SF 1442" in x); assert z.read(k) == f.read_bytes() and any("WORKING DRAFT" in x for x in z.namelist())
        pg.click('nav.steps [data-ptab="work"]'); pg.wait_for_timeout(300); pg.fill("#pedit", "Unsaved then saved letter text."); pg.evaluate("() => __saveProp(true)"); pg.wait_for_timeout(900); pg.reload(); pg.wait_for_function("() => S.loaded"); pg.wait_for_timeout(900)
        assert pg.evaluate("i => api('/api/proposals/'+i).then(d => d.sections[0].body)", pid) == "Unsaved then saved letter text."
        assert not pg.errs, pg.errs; b.close()
