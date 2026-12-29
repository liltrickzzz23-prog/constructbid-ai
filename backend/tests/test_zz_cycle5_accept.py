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


def test_market_check_counts_only_what_a_full_reading_would_count(monkeypatch):
    """The quick area check must never change an answer: compare with reading every notice in full."""
    from datetime import date, timedelta
    from app import coverage as C
    T = date(2026, 12, 10); N = []
    for i, (t, st, na, ds) in enumerate([("Replace Roof, Building 5", "VA", "238160", ""), ("Repair Roof, Fort Example, Maryland", "", "238160", ""), ("Roof Repair", "", "238160", "Work will be performed at Richmond, Virginia."), ("Roof Replacement", "TX", "238160", ""),
            ("Roof Repair at Ramstein Air Base", "", "238160", ""), ("Reroof Hangar 3", "", "238160", ""), ("Replace HVAC Unit", "NC", "238220", ""), ("Roof Repair Sites in Virginia and Texas", "", "238160", ""), ("Construct Clinic", "VA", "236220", "")]):
        N.append([{"title": t, "pop_state": st, "naics": na, "_desc": ds, "sam_type": "Solicitation", "sam_posted_date": (T - timedelta(days=5 + i)).isoformat(), "due_date": (T + timedelta(days=20 - 4 * i)).isoformat(), "sam_active": "Yes", "set_aside": "", "agency": "Example"}])
    m = {"history_from": "2026-01-01", "built": "x"}; asks = [dict(trades=["roofing"], states=["VA"]), dict(trades=["roofing", "hvac"], states=["MD", "NC"]), dict(trades=["roofing"], states=[], nationwide=True), dict(trades=["general"], states=["VA", "TX"])]
    copy = lambda: [[dict(n) for n in g] for g in N]; quick = [C.assess(copy(), m, a, today=T) for a in asks]
    monkeypatch.setattr(C, "place", lambda n, t: tuple(C.GEO.STATE_ADJ)); full = [C.assess(copy(), m, a, today=T) for a in asks]
    assert quick == full and quick[0]["windows"]["90"]["strong"] >= 2


def test_matching_and_the_daily_import_do_not_freeze_other_visitors(tmp_path):
    """Both used to run on the one loop that answers every request, so one new sign-up or the daily file stopped the site."""
    code = """
import asyncio, time
import app.main as M, app.sync as SY
from app import database as D
D.init_db(); slow = lambda ret: (lambda *a, **k: (time.sleep(.8), ret)[1])
async def ok(p, retries=3): return True, 1, {'last_modified': 'x', 'bytes': 1}
SY.match_company = slow(({'added': 0, 'updated': 0, 'candidates': 0}, [])); SY.download_extract = ok
SY.validate_extract = slow({'deactivate': False, 'parse_errors': 0, 'previous_rows': 1, 'same_file': False, 'rows': 1}); SY.import_extract_file = slow({'rows': 1})
async def gap(co):
    t = asyncio.create_task(co); worst = 0; last = time.time()
    while not t.done(): await asyncio.sleep(.02); n = time.time(); worst = max(worst, n - last); last = n
    t.result(); return worst
async def go():
    se = D.SessionLocal(); c = D.Company(id='co-x', name='X', naics=['238160'], regions=['VA'], services=['roofing']); se.add(c); se.commit()
    M.check_sub = lambda c: True
    print('MATCH', await gap(M.run_matching(se, trigger='t', company_ids={'co-x'})) < .4); print('IMPORT', await gap(SY.run_extract_sync('t')) < .4)
asyncio.run(go())
"""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    r = subprocess.run([sys.executable, "-W", "ignore", "-c", code], cwd=root, capture_output=True, text=True, timeout=90, env={**os.environ, "DATABASE_URL": f"sqlite:///{tmp_path}/n.db", "JWT_SECRET": "t", "CUSTOMER_EMAIL_MODE": "off", "DISABLE_SCHEDULER": "1", "PYTHONPATH": root})
    assert "MATCH True" in r.stdout and "IMPORT True" in r.stdout, (r.stdout[-400:], r.stderr[-900:])


@HB
def test_quick_changes_over_a_slow_connection_all_reach_the_server(server):
    tok, h = acct(server); o = opp(server, h); httpx.put(f"{server}/api/opportunities/{o}", headers=h, json={"status": "pursuing"}, timeout=30)
    pid = httpx.post(server + "/api/proposals", headers=h, json={"opportunity_id": o}, timeout=60).json()["id"]
    with pw.sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"]); pg = b.new_page(); codes = []; pg.route("**/*", lambda r: r.continue_() if r.request.url.startswith(server) else r.abort())
        pg.on("response", lambda r: r.request.method == "PUT" and codes.append(r.status)); pg.goto(server + "/app"); pg.evaluate("t => localStorage.setItem('cb_token', t)", tok); pg.goto(server + "/app"); pg.wait_for_function("() => S.loaded", timeout=30000)
        # the first save is slower than the second one, as on a busy server
        pg.evaluate("() => { let n=0; const f=window.fetch; window.fetch=async(u,q)=>{ if(q&&q.method==='PUT') await new Promise(z=>setTimeout(z, n++%2?60:900)); return f(u,q) } }")
        pg.evaluate("i => openOpp(i)", o); pg.wait_for_selector("#panel [data-clstate]", timeout=20000, state="attached"); pg.evaluate("() => jumpPsec('prep')"); pg.click("#panel [data-clstate='0']"); pg.fill("#panel form[data-cladd2] input[name=text]", "Call the supplier"); pg.click("#panel form[data-cladd2] button"); pg.wait_for_timeout(2500)
        it = httpx.get(f"{server}/api/opportunities/{o}/checklist", headers=h).json()["items"]; assert it[0]["done"] and any(i["text"] == "Call the supplier" for i in it), it
        pg.evaluate("i => { closePanel(true); P.ptab='work'; go('proposal/'+i) }", pid); pg.wait_for_function("i => P.pdraft && P.pdraft.id===i", arg=pid, timeout=20000); codes.clear()
        pg.evaluate("() => { const s=P.pdraft.sections; for(let k=0;k<4;k++){ s[k%s.length].body='Text '+k; P.pdraft.dirty=true; P.pdraft.rev=(P.pdraft.rev||0)+1; __saveProp(true) } }"); pg.wait_for_function("() => !P.pdraft.dirty && !P.psaving", timeout=20000)
        assert codes and set(codes) == {200}, codes; b.close()
