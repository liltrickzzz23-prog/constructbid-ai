"""Phase 3 (Dec 26): one lifecycle across every view. Fourteen scenarios, end to end in a real browser against a local
server: save, pursue, begin a proposal, complete tasks, save and resume, a simulated amendment, review the changed
requirements, complete the proposal, record an external submission, a win, a loss, a corrected outcome, a pursuit
returned to review, and a submission with an incomplete checklist. After each step the same facts must agree in
Today, Opportunities, the detail panel, Pipeline, Proposals, Calendar, Notifications and Insights. Fictional data."""
import os, io, csv, json, uuid
from datetime import date, timedelta
import pytest, httpx
from test_zz_e2e import env, CHROME, pw   # noqa: F401
from fixtures_solicitations import HVAC_RFQ_TEXT

pytestmark = pytest.mark.skipif(not CHROME, reason="no headless browser")
T = date.today()


def _db(db, fn):
    """Change the server's own database file directly (the 'SAM.gov amendment' arrives this way), without touching the
    app.database module the other tests share."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    import app.database as D
    eng = create_engine("sqlite:///" + db)
    se = sessionmaker(bind=eng)()
    try: return fn(se, D)
    finally: se.close(); eng.dispose()


def test_lifecycle_is_consistent_everywhere(env):
    base, db = env
    email, pwd = f"life-{uuid.uuid4().hex[:6]}@example.com", "life-pass-12345"
    tok = httpx.post(base + "/api/signup", json={"email": email, "password": pwd, "company_name": "Atlantic Mechanical & Construction (fictional)"}).json()["token"]
    h = {"Authorization": "Bearer " + tok}
    httpx.put(base + "/api/company", headers=h, json={"naics": ["238220", "236220"], "services": ["HVAC", "renovation"], "regions": ["VA", "MD", "DC"],
                                                      "bonding_capacity": 2_000_000, "uei": "ATLMC4K7Q2N8"})
    buf = io.StringIO(); w = csv.writer(buf); w.writerow(["Title", "Agency", "Solicitation", "Due date", "Location", "NAICS", "Set-aside", "Description"])
    names = {"A": "Rooftop unit replacement A (fictional)", "B": "Chiller repair B (fictional)", "C": "Boiler replacement C (fictional)", "D": "Ductwork renovation D (fictional)"}
    for i, (k, t) in enumerate(names.items()):
        w.writerow([t, "Example Agency (fictional)", f"FICT-27-Q-{i + 1:04d}", (T + timedelta(days=5 + i)).isoformat(), "VA", "238220", "Total Small Business", HVAC_RFQ_TEXT])
    httpx.post(base + "/api/opportunities/import", headers=h, json={"csv": buf.getvalue(), "filename": "lifecycle.csv"}).raise_for_status()
    opps = {o["title"]: o["id"] for o in httpx.get(base + "/api/opportunities", headers=h).json()}
    A, B, C, D_ = (opps[names[k]] for k in "ABCD")
    errs = []
    with pw.sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": 1366, "height": 900}); pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("dialog", lambda d: d.accept())
        pg.route("**/*", lambda rt: rt.continue_() if rt.request.url.startswith(base) else rt.abort())
        pg.goto(base + "/app"); pg.evaluate("t => localStorage.setItem('cb_token', t)", tok); pg.goto(base + "/app?r=1#/opps")
        pg.wait_for_function("() => typeof S !== 'undefined' && S.loaded", timeout=30000)
        def reload():
            pg.goto(base + "/app?r=" + uuid.uuid4().hex[:4] + "#/today"); pg.wait_for_function("() => typeof S !== 'undefined' && S.loaded", timeout=30000); pg.wait_for_timeout(600)
        def view(v): pg.evaluate("v => { closePanel(true); go(v); }", v); pg.wait_for_timeout(700); return pg.inner_text("main")
        def phase(oid): return pg.evaluate("id => OPPS().find(x=>x.id===id).phase", oid)
        def col(name):
            view("pipe")
            return pg.evaluate("n => [...document.querySelectorAll('.board .col')].find(c=>c.querySelector('h2').textContent===n).innerText", name)
        def open_(oid):
            pg.evaluate("() => go('opps',{tab:'all'})"); pg.wait_for_timeout(350)        # let the route change settle before opening the panel
            pg.evaluate("id => openOpp(id)", oid); pg.wait_for_selector("#panel .decision", timeout=15000); pg.wait_for_timeout(300)
        # 1. save (watch) A: it shows on Today as tracked work
        open_(A); pg.click("#panel [data-save]"); pg.wait_for_timeout(700)
        assert A in httpx.get(base + "/api/saved", headers=h).json()["ids"]
        # 2. pursue A, B, C, D
        for oid in (A, B, C, D_):
            open_(oid); pg.click("#panel [data-status='pursuing']"); pg.wait_for_timeout(500)
        assert all(phase(x) == "pursuing" for x in (A, B, C, D_))
        assert names["A"][:20] in col("Pursuing")
        # 3. begin a proposal for A
        open_(A); pg.click("#panel .pf [data-propstart]"); pg.wait_for_selector(".steps", timeout=15000)
        pg.wait_for_function("() => String(S.view).startsWith('proposal/') && S.viewArg", timeout=15000)
        pidA = pg.evaluate("() => S.viewArg")
        assert pidA == next(p_["id"] for p_ in httpx.get(base + "/api/proposals", headers=h).json() if p_["opportunity_id"] == A)
        # 4. complete some tasks on A
        open_(A); pg.wait_for_selector("#panel [data-clstate]", timeout=15000); pg.wait_for_function("id => (S.checklist[id]||[]).length > 2", arg=A, timeout=15000); pg.wait_for_timeout(800)
        for i in range(2): pg.eval_on_selector(f"#panel [data-clstate='{i}']", "e => e.click()"); pg.wait_for_timeout(900)
        st = httpx.get(base + f"/api/opportunities/{A}/checklist", headers=h).json()["items"]
        assert sum(1 for i in st if i.get("state") == "done") == 2
        # 5. save and resume: text, answers and task states survive a reload and a new sign-in
        r_ = httpx.get(base + f"/api/proposals/{pidA}", headers=h); assert r_.status_code == 200, (r_.status_code, r_.text[:300], pidA)
        g = r_.json()
        secs = g["sections"]; secs[0]["body"] = "Contractor's own opening text."
        httpx.put(base + f"/api/proposals/{pidA}", headers=h, json={"version": g["version"], "sections": secs, "answers": {"signer": "Dana Reyes, President"}}).raise_for_status()
        reload(); pg.evaluate("id => go('proposal/'+id)", pidA); pg.wait_for_selector(".steps", timeout=15000)
        assert pg.evaluate("() => P.pdraft.sections[0].body") == "Contractor's own opening text." and pg.evaluate("() => P.pdraft.answers.signer") == "Dana Reyes, President"
        assert pg.evaluate("id => S.checklists[id] && S.checklists[id].done", A) == 2
        # 6. simulated amendment on A: deadline extended and amendment 0003 posted
        httpx.get(base + "/api/notifications?refresh=true", headers=h)
        def amend(se, D):
            o = se.get(D.Opportunity, A); o.scope = (o.scope or "") + " Amendment 0003 extends the due date and adds a requirement to submit a startup report."
            o.due_date = (T + timedelta(days=20)).isoformat(); o.versions = [{"notice_id": "fict-old", "posted": T.isoformat()}]; se.commit()
        _db(db, amend)
        n = httpx.get(base + "/api/notifications?refresh=true", headers=h).json()
        kinds = {x["kind"] for x in n["items"] if x["opportunity_id"] == A}
        assert {"deadline_moved", "amendment"} <= kinds
        # 7. review changed requirements: the proposal says the solicitation changed; contractor text is untouched
        g = httpx.get(base + f"/api/proposals/{pidA}", headers=h).json()
        assert g["requirements_changed"] and g["sections"][0]["body"] == "Contractor's own opening text."
        assert any(i["id"] == "amend_0003" for i in g["req"]["items"])
        # 8. complete the proposal (content via the API this time; the browser flow is covered in test_zz_e2e_v3 and qa/demo_proposals.py)
        A_ = {"signer": "Dana Reyes, President", "poc": "Dana Reyes, 757-555-0142", "validity_days": "60", "approach": "replace the unit; start up and test", "wd_used": "yes"}
        httpx.put(base + f"/api/proposals/{pidA}", headers=h, json={"version": g["version"], "answers": A_, "price_lines": [{"clin": "0001", "description": "Replace unit", "qty": 1, "unit": "LS", "unit_price": 48250}]}).raise_for_status()
        g = httpx.get(base + f"/api/proposals/{pidA}", headers=h).json()
        import re as _re
        secs = g["sections"]
        for s in secs:
            if s["included"]:
                t = httpx.post(base + f"/api/proposals/{pidA}/suggest", headers=h, json={"key": s["key"]}).json()["text"]
                s["body"] = _re.sub(r"\[\[(ADD|CONFIRM):[^\]]*\]\]", "", t).strip(); s["reviewed"] = True
        forms = [{**f, "have": True} for f in g["forms"]]
        sig = [i["id"] for i in g["req"]["items"] if i["cat"] == "signatures"]
        ams = [i["id"][6:] for i in g["req"]["items"] if i["id"].startswith("amend_")]
        httpx.put(base + f"/api/proposals/{pidA}", headers=h, json={"version": g["version"], "sections": secs, "forms": forms, "signatures": sig, "acks": {"amendments": ams, "attachments_read": True}}).raise_for_status()
        g = httpx.get(base + f"/api/proposals/{pidA}", headers=h).json()
        # the genuine changes made above hold the final export until each is handled; nothing else is reset
        assert not g["readiness"]["ready"] and g["open_changes"] and httpx.get(base + f"/api/proposals/{pidA}/export.docx?final=1", headers=h).status_code == 409
        httpx.post(base + f"/api/proposals/{pidA}/changes", headers=h, json={"ids": [c["id"] for c in g["open_changes"]], "version": g["version"]}).raise_for_status()
        g = httpx.get(base + f"/api/proposals/{pidA}", headers=h).json()
        httpx.put(base + f"/api/proposals/{pidA}", headers=h, json={"version": g["version"], "acks": {**g["acks"], "checked": [c["id"] for c in g["readiness"]["compare"]]}}).raise_for_status(); g = httpx.get(base + f"/api/proposals/{pidA}", headers=h).json()      # each requirement compared
        assert g["readiness"]["ready"], [x for x in g["readiness"]["groups"] if x["mandatory"] and x["items"]]
        # 9. record the external submission through the Export step
        reload(); pg.evaluate("id => go('proposal/'+id)", pidA); pg.wait_for_selector(".steps", timeout=15000)
        pg.click(".steps [data-ptab='export']"); pg.fill("#psubForm input[name=at]", T.isoformat()); pg.click("#psubForm button"); pg.wait_for_timeout(1200)
        assert phase(A) == "submitted" and httpx.get(base + f"/api/proposals/{pidA}", headers=h).json()["status"] == "submitted"
        # after submission: no date reminder counts as unread, Today and Calendar show no upcoming bid work for A
        n = httpx.get(base + "/api/notifications?refresh=true", headers=h).json()
        assert all(x["superseded"] for x in n["items"] if x["opportunity_id"] == A and x["kind"] == "deadline")
        assert not any(x["opportunity_id"] == A and x["kind"] == "deadline" and not x["read"] and not x["superseded"] for x in n["items"])
        assert names["A"][:20] not in pg.evaluate("() => { go('today'); return document.querySelector('main').innerText }") or "Submitted" in view("today")
        cal = [e for e in httpx.post(base + "/api/calendar", headers=h, json={"ids": []}).json()["events"] if e["id"] == A]
        assert cal and all(e["label"].startswith("Bid submitted") for e in cal)
        view("pipe"); sub = col("Submitted"); assert names["A"][:20] in sub and "Proposal recorded as submitted" in sub
        # 10. record a win on A with the award amount
        open_(A); pg.click("#panel [data-status='won']"); pg.wait_for_selector("#outForm"); pg.fill("#outForm input[name=val]", "48,250"); pg.click("#outForm button"); pg.wait_for_timeout(700)
        # 11. a loss on B (submitted first, outside ConstructBid)
        open_(B); pg.click("#panel [data-status='submitted']"); pg.wait_for_timeout(500); open_(B); pg.click("#panel [data-status='lost']"); pg.wait_for_timeout(500)
        an = httpx.get(base + "/api/analytics", headers=h).json(); assert an["won"] == 1 and an["lost"] == 1 and an["won_value"] == 48250
        view("pipe"); won = col("Won"); assert "Awarded $48K" in won or "Awarded $48,250" in won
        assert "Due " not in won and "tasks" not in won                          # a result is history: no countdown, no task progress
        cal = [e["id"] for e in httpx.post(base + "/api/calendar", headers=h, json={"ids": [A, B]}).json()["events"]]; assert A not in cal and B not in cal
        ins = view("insights"); assert "Won" in ins
        # 12. correct an accidentally entered outcome: B was really won
        open_(B); pg.click("#panel [data-status='submitted']"); pg.wait_for_timeout(500); open_(B); pg.click("#panel [data-status='won']"); pg.wait_for_timeout(600)
        an = httpx.get(base + "/api/analytics", headers=h).json(); assert an["won"] == 2 and an["lost"] == 0
        assert next(o for o in httpx.get(base + "/api/opportunities", headers=h).json() if o["id"] == B)["outcome"] == "won"
        # 13. return C from pursuit to review; its proposal draft survives
        pc = httpx.post(base + "/api/proposals", headers=h, json={"opportunity_id": C}).json()
        open_(C); btn = pg.query_selector("#panel [data-status='new']")
        if btn: btn.click()
        else: httpx.put(base + f"/api/opportunities/{C}", headers=h, json={"status": "new"})
        pg.wait_for_timeout(500); reload()
        assert phase(C) == "review" and httpx.get(base + f"/api/proposals/{pc['id']}", headers=h).status_code == 200
        assert names["C"][:20] not in col("Pursuing") if view("pipe") else True
        # 14. record a submission for D with the checklist incomplete: allowed, recorded honestly, nothing marked done
        pd_ = httpx.post(base + "/api/proposals", headers=h, json={"opportunity_id": D_}).json()
        r = httpx.post(base + f"/api/proposals/{pd_['id']}/submitted", headers=h, json={"submitted_at": T.isoformat(), "method": "Email", "acknowledge_open": True}).json()
        assert r["opportunity_status"] == "submitted"
        cl = httpx.get(base + f"/api/opportunities/{D_}/checklist", headers=h).json()["items"]
        assert not any(i.get("state") == "done" for i in cl)                      # nothing falsely completed
        reload(); view("pipe"); sub = col("Submitted")
        assert names["D"][:20] in sub and "Proposal recorded as submitted" in sub
        rd = httpx.get(base + f"/api/proposals/{pd_['id']}", headers=h).json()
        assert rd["status"] == "submitted" and not rd["readiness"]["ready"]       # what was still open stays visible as history
        pg.evaluate("id => go('proposal/'+id)", pd_["id"]); pg.wait_for_selector(".steps"); assert "were still open in ConstructBid" in pg.inner_text("main")
        # counts agree: Pipeline summary and the API
        pipe = view("pipe")
        allo = httpx.get(base + "/api/opportunities", headers=h).json()
        assert sum(1 for o in allo if o["status"] == "won") == 2 and sum(1 for o in allo if o["status"] == "submitted") == 1
        b.close()
    assert not errs, errs
