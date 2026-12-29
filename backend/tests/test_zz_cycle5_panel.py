"""The opportunity detail panel (Dec 29 assignment, Phase 2): the eight answers without AI, section navigation, and what must
survive data arriving late: scroll, open sections, keyboard focus, typed text, the current section and the open contract."""
import httpx, pytest
from test_zz_browser_scroll import server, CHROME, pw
pytestmark = pytest.mark.skipif(not CHROME, reason="no headless browser")

def test_panel_answers_navigation_and_late_data(server):
    tok = httpx.post(server + "/api/signup", json={"email": "panel@example.com", "password": "panel-pass-1", "company_name": "Panel Co (fictional)"}, timeout=20).json()["token"]; h = {"Authorization": "Bearer " + tok}
    httpx.put(server + "/api/company", headers=h, json={"naics": ["238160"], "services": ["roofing"], "regions": ["VA"]}, timeout=20)
    mk = lambda t, sc: httpx.post(server + "/api/opportunities", headers=h, json={"title": t, "agency": "Example County Schools", "naics": "238160", "location": "VA", "due_date": "2027-03-01", "value": 0, "set_aside": "None", "scope": sc}, timeout=20).json()["id"]
    a = mk("Replace School Gym Roof", "Remove and replace the low-slope roof at the school gym. A bid bond is required. A mandatory site visit will be held February 3, 2027 at 9:00 a.m. " + "Work includes tear-off and flashing. " * 60); b_ = mk("Replace Library Roof", "Replace the library roof.")
    with pw.sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"]); pg = b.new_page(viewport={"width": 1280, "height": 760}); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.route("**/*", lambda r: r.continue_() if r.request.url.startswith(server) else r.abort())
        pg.goto(server + "/app"); pg.evaluate("t => localStorage.setItem('cb_token', t)", tok); pg.goto(server + "/app"); pg.wait_for_function("() => typeof S !== 'undefined' && S.loaded", timeout=30000)
        pg.evaluate("id => openOpp(id)", a); pg.wait_for_selector("#panel .decision"); pg.wait_for_function("id => S.intel[id] && !S.intel[id].loading", arg=a, timeout=20000); pg.wait_for_timeout(300)
        t = pg.inner_text("#panel .decision")
        for q in ("What is the work?", "Where is it?", "When is it due?", "Can we qualify?", "Can we handle it?", "What could stop us?", "What don’t we know?", "Do this next"): assert q in t, q
        assert "Contract value" in t and "Your bonding capacity" in t and "A bid bond is required, but the amount isn't stated." in t and "Mandatory site visit" in t and "AI summary is off or unavailable" in t and "days left to prepare" in t
        # the section buttons move to the section and stay in step with scrolling
        pg.click("#panel [data-psec=ask] >> nth=0"); pg.wait_for_timeout(500); assert pg.evaluate("S.psec") == "ask" and "What time zone applies to the site visit?" in pg.inner_text("#ps-ask")
        pg.click("#panel .psnav [data-psec=docs]"); pg.wait_for_timeout(500); box = pg.evaluate("() => { const s=document.querySelector('#panel .scroll').getBoundingClientRect(), n=document.querySelector('#panel .psnav').getBoundingClientRect(), t=document.querySelector('#ps-docs h3').getBoundingClientRect(); return [n.top-s.top, t.top-n.bottom] }"); assert abs(box[0]) <= 2 and 0 <= box[1] < 60, box
        pg.evaluate("() => { document.querySelector('#panel .scroll').scrollTop = 0 }"); pg.wait_for_timeout(700); assert pg.evaluate("S.psec") == "ov"
        # late data: pursue it, type a task without saving, open sections, then let everything re-render
        pg.click("#panel [data-status=pursuing]"); pg.wait_for_selector("#panel form[data-cladd2]"); pg.wait_for_timeout(600)
        pg.click("#panel .psnav [data-psec=prep]"); pg.wait_for_timeout(500); pg.evaluate("() => document.querySelectorAll('#panel details').forEach(d=>d.open=true)")
        pg.fill("#panel form[data-cladd2] input[name=text]", "Call the roofing supplier"); pg.select_option("#panel form[data-cladd2] select", "required"); pg.focus("#panel form[data-cladd2] input[name=text]"); pg.evaluate("() => document.activeElement.setSelectionRange(5, 8)"); pg.wait_for_timeout(500)
        st = "() => ({top:document.querySelector('#panel .scroll').scrollTop, open:[...document.querySelectorAll('#panel details')].filter(d=>d.open).length, txt:document.querySelector('#panel form[data-cladd2] input[name=text]').value, kind:document.querySelector('#panel form[data-cladd2] select').value, foc:document.activeElement.name||'', pos:document.activeElement.selectionStart, sec:S.psec, on:document.querySelector('#panel .psnav .on').dataset.psec, sel:S.sel})"
        x = pg.evaluate(st); assert x["txt"] and x["foc"] == "text" and x["sec"] == "prep"
        pg.evaluate("id => { S.firms[id]={loading:true}; renderPanel(); render(); S.firms[id]={winners:[],scope:{},note:'None'}; renderPanel(); S.intel[id]={...S.intel[id]}; renderPanel(); render(); }", a); pg.wait_for_timeout(300)
        y = pg.evaluate(st); assert abs(y.pop("top") - x.pop("top")) <= 2 and y == x, (x, y)
        # ticking a task keeps the place, and a button keeps keyboard focus through the re-render
        top = pg.evaluate("document.querySelector('#panel .scroll').scrollTop"); pg.focus("#panel [data-clstate='0']"); pg.keyboard.press("Enter"); pg.wait_for_timeout(600)
        assert pg.evaluate("document.activeElement.dataset.clstate") == "0" and pg.input_value("#panel form[data-cladd2] input[name=text]") == "Call the roofing supplier" and abs(pg.evaluate("document.querySelector('#panel .scroll').scrollTop") - top) <= 60
        # another contract opens at its own top, on Overview, without the text typed for the first
        pg.evaluate("id => openOpp(id)", b_); pg.wait_for_timeout(700); assert pg.evaluate("[S.psec, document.querySelector('#panel .scroll').scrollTop]") == ["ov", 0] and "Library" in pg.inner_text("#ptitle")
        assert not errs, errs; b.close()

def test_missing_information_is_never_a_no():
    from app import assess as AS
    r = AS.assess({"title": "Roof replacement", "naics": "238160", "set_aside": "", "pop_state": "VA", "sam_notice_id": "x", "due_date": "2027-02-01"}, {"naics": ["238160"], "regions": ["VA"]},
                  {"key": "strong", "trade": {"score": 100}, "geo": {"class": "in_area", "state": "VA"}, "value": {"kind": "unknown"}}, text="Replace the roof.")["assess"]
    B = r["brief"]; assert B["qualify"]["state"] == "yes_so_far" and B["capacity"]["state"] == "unknown" and "not a reason you can't do the work" in B["capacity"]["text"] and not B["stop"]
    assert {"value", "bonding", "p_bonding", "p_zip"} <= {m["k"] for m in B["missing"]}
    # a strong trade match with an open eligibility rule says so
    r = AS.assess({"title": "Roof replacement", "naics": "238160", "set_aside": "SDVOSB Set-Aside", "pop_state": "VA", "sam_notice_id": "x"}, {"naics": ["238160"], "regions": ["VA"]}, {"key": "strong", "trade": {"score": 100}, "geo": {"class": "in_area", "state": "VA"}, "value": {"kind": "unknown"}, "eligibility": {"state": "verify"}}, text="Replace the roof.")["assess"]
    assert r["trade_label"] == "Direct match" and r["brief"]["qualify"]["state"] == "unconfirmed" and "SDVOSB" in r["next_step"]
