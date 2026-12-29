"""Nothing a contractor writes is lost, nothing is saved twice, nobody sees another company's work (Dec 29 assignment, Phase 8)."""
import httpx, pytest, threading, time, json, uuid
from datetime import date, timedelta
from test_zz_browser_scroll import server, CHROME, pw
HB = pytest.mark.skipif(not CHROME, reason="no headless browser")

def acct(base, nm="Safety Co (fictional)"):
    tok = httpx.post(base + "/api/signup", json={"email": f"s-{uuid.uuid4().hex[:8]}@example.com", "password": "safety-pass-1", "company_name": nm}, timeout=30).json()["token"]; h = {"Authorization": "Bearer " + tok}
    httpx.put(base + "/api/company", headers=h, json={"naics": ["238160"], "services": ["roofing"], "regions": ["VA"], "bonding_capacity": 2000000}, timeout=30); return tok, h
def opp(base, h, t="Replace roof, Building 5"): return httpx.post(base + "/api/opportunities", headers=h, json={"title": t, "agency": "Example Base", "naics": "238160", "location": "VA", "due_date": (date.today() + timedelta(days=40)).isoformat(), "value": 0, "set_aside": "None", "scope": "Request for proposals. The contractor shall replace the roof."}, timeout=30).json()["id"]
def both(f, n=6):
    out = []; ts = [threading.Thread(target=lambda: out.append(f())) for _ in range(n)]; [t.start() for t in ts]; [t.join() for t in ts]; return out

def test_requests_sent_twice_make_one_record(server):
    tok, h = acct(server); o = opp(server, h); assert opp(server, h) == o                                                                                 # the add form sent twice
    r = both(lambda: httpx.post(server + "/api/proposals", headers=h, json={"opportunity_id": o}, timeout=60)); assert {x.status_code for x in r} == {200} and len({x.json()["id"] for x in r}) == 1 and len(httpx.get(server + "/api/proposals", headers=h).json()) == 1
    pid = r[0].json()["id"]; p = httpx.get(f"{server}/api/proposals/{pid}", headers=h).json(); T = date.today().isoformat()
    s = [httpx.post(f"{server}/api/proposals/{pid}/submitted", headers=h, json={"submitted_at": T, "method": "Email", "ref": "a", "acknowledge_open": True}, timeout=60).json() for _ in range(2)]; assert s[1].get("existing") and len(httpx.get(f"{server}/api/proposals/{pid}", headers=h).json()["submissions"]) == 1

def test_saves_that_arrive_together_never_overwrite_each_other(server):
    tok, h = acct(server); pid = httpx.post(server + "/api/proposals", headers=h, json={"opportunity_id": opp(server, h)}, timeout=60).json()["id"]; g = httpx.get(f"{server}/api/proposals/{pid}", headers=h, timeout=60).json(); n = [0]
    def save():
        n[0] += 1; secs = json.loads(json.dumps(g["sections"])); secs[0]["body"] = f"writer {n[0]}"; r = httpx.put(f"{server}/api/proposals/{pid}", headers=h, json={"version": g["version"], "sections": secs}, timeout=60); return r.status_code, secs[0]["body"]
    r = both(save); won = [b for c, b in r if c == 200]; assert len(won) == 1 and all(c in (200, 409) for c, _ in r), r
    q = httpx.get(f"{server}/api/proposals/{pid}", headers=h, timeout=60).json(); assert q["sections"][0]["body"] == won[0] and q["version"] == g["version"] + 1

def test_other_companies_get_nothing_and_ids_do_not_help(server):
    ta, a = acct(server, "Company A (fictional)"); tb, b = acct(server, "Company B (fictional)"); o = opp(server, a); pid = httpx.post(server + "/api/proposals", headers=a, json={"opportunity_id": o}, timeout=60).json()["id"]
    did = httpx.post(server + "/api/documents", headers=a, json={"name": "x.pdf", "file_type": "application/pdf", "file_data": "JVBERi0="}).json()["id"]; ver = httpx.get(f"{server}/api/proposals/{pid}", headers=a, timeout=60).json()["version"]; T = date.today().isoformat()
    calls = [("GET", f"/api/proposals/{pid}", None), ("PUT", f"/api/proposals/{pid}", {"version": ver, "title": "taken"}), ("DELETE", f"/api/proposals/{pid}", None), ("GET", f"/api/proposals/{pid}/export.docx", None), ("GET", f"/api/proposals/{pid}/package.zip", None), ("GET", f"/api/proposals/{pid}/print", None), ("GET", f"/api/proposals/{pid}/versions", None),
             ("POST", f"/api/proposals/{pid}/submitted", {"submitted_at": T}), ("POST", f"/api/proposals/{pid}/changes", {"ids": ["a"], "version": ver}), ("POST", f"/api/proposals/{pid}/suggest", {"key": "cover"}), ("POST", "/api/proposals", {"opportunity_id": o}), ("PUT", f"/api/opportunities/{o}", {"status": "won"}), ("PUT", f"/api/opportunities/{o}/details", {"title": "taken"}),
             ("DELETE", f"/api/opportunities/{o}", None), ("GET", f"/api/opportunities/{o}/checklist", None), ("PUT", f"/api/opportunities/{o}/checklist", {"items": []}), ("GET", f"/api/opportunities/{o}/notice", None), ("GET", f"/api/documents/{did}", None), ("DELETE", f"/api/documents/{did}", None), ("PATCH", f"/api/documents/{did}", {"name": "taken"})]
    for m, u, j in calls:
        r = httpx.request(m, server + u, headers=b, json=j, timeout=60); assert r.status_code in (403, 404, 405) or (m == "DELETE" and r.status_code == 200 and httpx.get(server + "/api/documents", headers=a).json()), (m, u, r.status_code, r.text[:120]); assert httpx.request(m, server + u, json=j, timeout=60).status_code in (401, 405), (m, u)
    assert httpx.post(server + "/api/calendar", headers=b, json={"ids": [o]}).json()["events"] == [] and any(d["id"] == did for d in httpx.get(server + "/api/documents", headers=a).json()) and httpx.get(f"{server}/api/proposals/{pid}", headers=a, timeout=60).json()["title"] != "taken"
    ua = httpx.get(server + "/api/me", headers=a).json(); uid = (ua.get("user") or ua).get("id"); mine = opp(server, b, "Own job"); assert httpx.put(f"{server}/api/opportunities/{mine}", headers=b, json={"owner": uid}).status_code == 400
    assert httpx.delete(f"{server}/api/opportunities/{o}", headers=a).status_code == 409                                                                         # deleting the contract would orphan the writing

@HB
def test_unsaved_proposal_text_survives_everything(server):
    tok, h = acct(server); a = httpx.post(server + "/api/proposals", headers=h, json={"opportunity_id": opp(server, h, "Roof A")}, timeout=60).json()["id"]; b2 = httpx.post(server + "/api/proposals", headers=h, json={"opportunity_id": opp(server, h, "Roof B")}, timeout=60).json()["id"]
    body = lambda i: httpx.get(f"{server}/api/proposals/{i}", headers=h, timeout=60).json()["sections"][0]["body"]
    with pw.sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"]); c = b.new_context(viewport={"width": 1280, "height": 860}); pg = c.new_page(); st = {"mode": "", "hold": []}; errs = []; pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("dialog", lambda d: d.accept())
        def route(rt):
            u = rt.request; 
            if not u.url.startswith(server): return rt.abort()
            if u.method == "PUT" and "/api/proposals/" in u.url:
                if st["mode"] == "offline": return rt.abort()
                if st["mode"] == "500": return rt.fulfill(status=500, content_type="application/json", body='{"detail":"The server had a problem"}')
                if st["mode"] == "slow": time.sleep(1.5)
            return rt.continue_()
        pg.route("**/*", route)
        def start(i): pg.goto(server + "/app"); pg.evaluate("t => localStorage.setItem('cb_token', t)", tok); pg.goto(server + "/app"); pg.wait_for_function("() => typeof S !== 'undefined' && S.loaded", timeout=30000); pg.evaluate("i => { P.ptab='work'; go('proposal/'+i) }", i); pg.wait_for_selector("#pedit", timeout=20000)
        start(a); T = lambda: pg.input_value("#pedit"); first = pg.evaluate("P.pdraft.sections[0].key"); pg.evaluate("k => { P.psec=k }", first); pg.evaluate("() => render()")
        # typing while a save is on its way
        st["mode"] = "slow"; pg.fill("#pedit", "First words."); pg.evaluate("() => { __saveProp(true) }"); pg.wait_for_timeout(300); pg.focus("#pedit"); pg.keyboard.press("End"); pg.keyboard.type(" Typed during the save."); pg.wait_for_function("() => !P.psaving", timeout=15000); pg.wait_for_timeout(400)
        assert T() == "First words. Typed during the save." and pg.evaluate("P.pdraft.dirty"); st["mode"] = ""; pg.click("[data-psave]"); pg.wait_for_function("() => !P.pdraft.dirty && !P.psaving", timeout=15000); assert body(a) == "First words. Typed during the save."
        # the connection drops, then the page is refreshed
        st["mode"] = "offline"; pg.fill("#pedit", "Written with no connection."); pg.evaluate("() => __saveProp(true)"); pg.wait_for_timeout(400); assert T() == "Written with no connection." and "Not saved" in pg.inner_text("#psaveState")
        st["mode"] = ""; start(a); pg.evaluate("k => { P.psec=k; render() }", first); assert T() == "Written with no connection." and "Your unsaved text was brought back" in pg.inner_text("main"); pg.wait_for_timeout(1000); pg.click("[data-psave]"); pg.wait_for_function("() => !P.pdraft.dirty && !P.psaving", timeout=15000); assert body(a) == "Written with no connection." and "brought back" not in pg.inner_text("main")
        # the server fails; then the contractor opens another proposal and comes back
        st["mode"] = "500"; pg.fill("#pedit", "Survives a server error."); pg.evaluate("() => __saveProp(true)"); pg.wait_for_timeout(500); assert T() == "Survives a server error."
        st["mode"] = ""; pg.evaluate("i => go('proposal/'+i)", b2); pg.wait_for_function("i => P.pdraft && P.pdraft.id === i", arg=b2, timeout=15000); pg.wait_for_timeout(700); assert body(a) == "Survives a server error."
        # someone else saved in between: both texts are kept, neither is overwritten
        pg.evaluate("i => go('proposal/'+i)", a); pg.wait_for_function("i => P.pdraft && P.pdraft.id === i", arg=a, timeout=15000); pg.wait_for_selector("#pedit"); pg.evaluate("k => { P.psec=k; render() }", first); g = httpx.get(f"{server}/api/proposals/{a}", headers=h, timeout=60).json(); g["sections"][0]["body"] = "A teammate's words."; httpx.put(f"{server}/api/proposals/{a}", headers=h, json={"version": g["version"], "sections": g["sections"]}, timeout=60).raise_for_status()
        pg.fill("#pedit", "My words."); pg.evaluate("() => __saveProp(true)"); pg.wait_for_timeout(700); assert body(a) == "A teammate's words." and T() == "My words." and "saved in another window" in pg.inner_text("main")
        start(a); pg.evaluate("k => { P.psec=k; render() }", first); assert T() == "A teammate's words." and "older unsaved text" in pg.inner_text("main")
        with pg.expect_download() as dl: pg.click("[data-pbkdl]")
        assert "My words." in open(dl.value.path()).read()
        # an expired sign-in keeps the text too
        pg.click("[data-pbkdrop]"); pg.fill("#pedit", "Typed as the session ended."); pg.wait_for_timeout(700); pg.evaluate("() => { localStorage.removeItem('cb_token') }"); start(a); pg.evaluate("k => { P.psec=k; render() }", first); assert T() == "Typed as the session ended."
        assert not errs, errs; b.close()
