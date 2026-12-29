"""Defects the acceptance walk found (Dec 29 assignment, Phase 9). Each one stopped or misled a fictional contractor."""
import httpx, os, subprocess, sys
from test_zz_cycle5_safety import HB, acct, opp, server, CHROME, pw


def test_uei_and_cage_can_be_given_inside_the_proposal_and_reach_the_profile(server):
    tok, h = acct(server); pid = httpx.post(server + "/api/proposals", headers=h, json={"opportunity_id": opp(server, h)}, timeout=60).json()["id"]
    g = lambda: httpx.get(f"{server}/api/proposals/{pid}", headers=h, timeout=60).json(); p = g()
    from app import propgen as G
    assert {"uei", "cage"} <= {q["id"] for q in G.QUESTIONS["cover"]} and {"uei", "cage"} <= {q["id"] for q in G.QUESTIONS["quote_letter"]}
    co = lambda: httpx.get(server + "/api/company", headers=h).json()
    r = httpx.put(f"{server}/api/proposals/{pid}", headers=h, json={"version": p["version"], "answers": {**p.get("answers", {}), "uei": "short", "cage": "0tst1"}}, timeout=60); assert r.status_code == 200, r.text
    assert not co()["uei"] and co()["cage_code"] == "0TST1"                                   # a wrong length is never saved as the company's UEI
    p = g(); assert httpx.put(f"{server}/api/proposals/{pid}", headers=h, json={"version": p["version"], "answers": {**p["answers"], "uei": "abcd efgh 1234"}}, timeout=60).status_code == 200
    assert co()["uei"] == "ABCDEFGH1234" and g()["answers"]["uei"] == "ABCDEFGH1234"


def test_notifications_still_open_when_the_search_for_new_ones_fails(tmp_path):
    code = """
import app.main as M, app.routes_ops as R
from fastapi.testclient import TestClient
def boom(*a, **k): raise RuntimeError('database is locked')
R._scan = boom
with TestClient(M.app) as c:
    t = c.post('/api/signup', json={'email': 'scanfail@example.com', 'password': 'safety-pass-1', 'company_name': 'Scan Co (fictional)'}).json()['token']
    r = c.get('/api/notifications', headers={'Authorization': 'Bearer ' + t}); print('CODE', r.status_code, 'items' in r.json())
"""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    r = subprocess.run([sys.executable, "-W", "ignore", "-c", code], cwd=root, capture_output=True, text=True, timeout=90, env={**os.environ, "DATABASE_URL": f"sqlite:///{tmp_path}/n.db", "JWT_SECRET": "t", "CUSTOMER_EMAIL_MODE": "off", "DISABLE_SCHEDULER": "1", "PYTHONPATH": root})
    assert "CODE 200 True" in r.stdout, (r.stdout[-300:], r.stderr[-600:])


@HB
def test_forms_and_files_survive_a_background_refresh_and_a_reload_after_signup_stays_signed_in(server):
    tok, h = acct(server); o = opp(server, h)
    with pw.sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"]); pg = b.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e))); pg.route("**/*", lambda r: r.continue_() if r.request.url.startswith(server) else r.abort())
        pg.goto(server + "/app"); pg.evaluate("t => localStorage.setItem('cb_token', t)", tok); pg.goto(server + "/app"); pg.wait_for_function("() => S.loaded", timeout=30000)
        # half-typed form on an ordinary page
        pg.evaluate("() => { P.libTab='pp'; go('library') }"); pg.wait_for_timeout(700); pg.evaluate("() => { P.ppEdit={}; render() }"); pg.wait_for_selector("#ppForm"); pg.fill("#ppForm input[name=project_name]", "Half typed project"); pg.check("#ppForm input[name=confidential]")
        pg.evaluate("() => { render(); render() }"); assert pg.input_value("#ppForm input[name=project_name]") == "Half typed project" and pg.is_checked("#ppForm input[name=confidential]")
        # yes/no choices on the company page keep the one just picked, and only that one
        pg.evaluate("() => go('company')"); pg.wait_for_selector("input[name=bm]", timeout=20000); vals = pg.evaluate("() => [...document.querySelectorAll('input[name=bm]')].map(e=>e.value)")
        for v in vals: pg.check(f"input[name=bm][value='{v}']"); pg.evaluate("() => render()"); assert pg.evaluate("() => [...document.querySelectorAll('input[name=bm]:checked')].map(e=>e.value)") == [v]
        # the page refreshes while the computer's file window is open
        pg.evaluate("() => { window.__got=[]; document.addEventListener('change',e=>{ if(e.target.type==='file') __got.push(e.target.files[0].name+'|'+!!e.target.closest('div')) }) }")
        pg.evaluate("""() => { const d=document.createElement('div'); d.id='zz'; d.innerHTML='<label id="zzl">x<input type="file" hidden></label>'; document.body.append(d) }""")
        with pg.expect_file_chooser() as fc: pg.click("#zzl")
        pg.evaluate("() => { document.getElementById('zz').innerHTML='' }"); fc.value.set_files({"name": "form.pdf", "mimeType": "application/pdf", "buffer": b"%PDF-1.4"}); pg.wait_for_timeout(300); assert pg.evaluate("__got") == ["form.pdf|true"]
        # signing up from the market check, then refreshing
        cx = b.new_context(); q = cx.new_page(); q.route("**/*", lambda r: r.continue_() if r.request.url.startswith(server) else r.abort()); q.goto(server + "/check"); q.wait_for_function("() => typeof S !== 'undefined'"); q.evaluate("() => { S.auth='signup'; render() }")
        q.fill("input[name=name]", "Test"); q.fill("input[name=company]", "Reload Co (fictional)"); q.fill("input[name=email]", "reload-1@example.com"); q.fill("#suPw", "Accept-12345x"); q.click("#signupForm button.btn.primary"); q.wait_for_selector(".obwrap h2", timeout=30000)
        assert "/check" not in q.url; q.reload(); q.wait_for_selector(".obwrap h2", timeout=30000)
        assert not errs, errs; b.close()
