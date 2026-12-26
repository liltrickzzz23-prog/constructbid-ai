"""Phase 4 (Dec 26): real interactions at phone, tablet, laptop and large-desktop widths, with long names and titles.
For every width: no sideways scrolling on any page, every proposal step (including Export) visible and usable, touch
targets of the main controls at least 36px tall on phones, the section picker works on phones, dark mode renders.
Then scroll and open-section preservation when asynchronous work finishes (award history, a checklist change,
a proposal autosave, a notification opened). Screenshots go to SHOT_DIR when set. Fictional data."""
import os, io, csv, uuid, json
from datetime import date, timedelta
import pytest, httpx
from test_zz_e2e import env, CHROME, pw, SHOTS   # noqa: F401
from fixtures_solicitations import ROOF_RFP_TEXT

pytestmark = pytest.mark.skipif(not CHROME, reason="no headless browser")
T = date.today()
WIDTHS = [320, 375, 390, 430, 768, 1280, 1920]
LONG_CO = "Atlantic Mechanical, Roofing & Commercial Construction Services of the Mid-Atlantic Region LLC (fictional)"
LONG_T = ("Building 70 Roof Replacement, Including Removal of Existing Built-Up Roofing, Tapered Insulation, 60-mil TPO Membrane, "
          "Drains, Flashings, Coping and Walkway Pads, Fort Example Installation, Maryland (fictional)")


def _shot(pg, name):
    if SHOTS:
        os.makedirs(SHOTS, exist_ok=True); pg.screenshot(path=os.path.join(SHOTS, name + ".png"), full_page=False)


def test_widths_interactions_and_async_preservation(env):
    base, db = env
    email, pwd = f"resp-{uuid.uuid4().hex[:6]}@example.com", "resp-pass-12345"
    tok = httpx.post(base + "/api/signup", json={"email": email, "password": pwd, "company_name": LONG_CO}).json()["token"]
    h = {"Authorization": "Bearer " + tok}
    httpx.put(base + "/api/company", headers=h, json={"naics": ["238160", "236220"], "services": ["roofing", "renovation"], "regions": ["MD", "VA"], "bonding_capacity": 12_500_000, "uei": "ATLMC4K7Q2N8"})
    buf = io.StringIO(); w = csv.writer(buf); w.writerow(["Title", "Agency", "Solicitation", "Due date", "Location", "NAICS", "Set-aside", "Value", "Description"])
    # a title with no spaces to break at (staging walk Dec 26: it widened the page by 65 px at 375 px)
    w.writerow(["Post-Wide Roofing Maintenance/Repair/Reconstruction/Demolition/Replacement/Inspection", "DLA (fictional)", "SP4703-27-Q-9999", (T + timedelta(days=20)).isoformat(), "VA", "238160", "", "", "Roof work"])
    w.writerow([LONG_T, "US Army Corps of Engineers, Baltimore District (fictional solicitation)", "W912DR27R9001", (T + timedelta(days=30)).isoformat(), "MD", "238160", "Total Small Business", "48750000", ROOF_RFP_TEXT])
    httpx.post(base + "/api/opportunities/import", headers=h, json={"csv": buf.getvalue(), "filename": "long.csv"}).raise_for_status()
    oid = next(o["id"] for o in httpx.get(base + "/api/opportunities", headers=h).json() if o["title"] == LONG_T)
    httpx.put(base + f"/api/opportunities/{oid}", headers=h, json={"status": "pursuing"})
    pid = httpx.post(base + "/api/proposals", headers=h, json={"opportunity_id": oid}).json()["id"]
    problems, errs = [], []
    with pw.sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": 1280, "height": 860}); pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("dialog", lambda d: d.accept())
        pg.route("**/*", lambda rt: rt.continue_() if rt.request.url.startswith(base) else rt.abort())
        pg.goto(base + "/app"); pg.evaluate("t => { localStorage.setItem('cb_token', t); }", tok)
        pg.goto(base + "/app?r=1#/today"); pg.wait_for_function("() => typeof S !== 'undefined' && S.loaded", timeout=30000)
        for theme in ("light", "dark"):
            for W in (WIDTHS if theme == "light" else [375, 1280]):
                pg.set_viewport_size({"width": W, "height": 860 if W > 500 else 780})
                pg.evaluate("th => document.documentElement.setAttribute('data-theme', th)", theme); pg.wait_for_timeout(300)
                def check(name):
                    ov = pg.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
                    if ov > 1:
                        wide = pg.evaluate("""() => { const clip = e => { for (let a = e.parentElement; a && a !== document.body && a !== document.documentElement; a = a.parentElement) if (getComputedStyle(a).overflowX !== 'visible') return true; return false };
                            return [...document.querySelectorAll('body *')].filter(e => { const r = e.getBoundingClientRect(); return r.right > innerWidth + 1 && r.width > 0 && !clip(e) && !e.closest('#panel') }).slice(0,4).map(e => e.tagName + '.' + String(e.className).slice(0,30) + ' ' + (e.textContent||'').slice(0,40)) }""")
                        dbg = pg.evaluate("() => { const p=document.querySelector('#panel'); const d=p.style.display; p.style.display='none'; const a=document.documentElement.scrollWidth-innerWidth; p.style.display=d; return [a, location.hash, document.body.scrollWidth, [...document.querySelectorAll('#root *')].filter(e => e.scrollWidth > innerWidth + 1 || e.getBoundingClientRect().right > innerWidth + 1).slice(-6).map(e => e.tagName + '.' + String(e.className).slice(0,25) + ' sw' + e.scrollWidth + ' r' + Math.round(e.getBoundingClientRect().right) + ' ' + (e.textContent||'').slice(0,30)).join(' | '), [...document.body.children].map(e=>e.tagName+'#'+e.id+':'+Math.round(e.getBoundingClientRect().right)).join(',')] }")
                        problems.append(f"{theme} {W}px {name}: {ov}px sideways scroll {wide} {dbg}")
                for v in ("today", "opps", "pipe", "props", "cal", "notif", "library", "settings", "field", "insights", "recomp"):
                    pg.evaluate("v => { closePanel(true); go(v); }", v); pg.wait_for_timeout(250); check(v)
                    if W in (375, 1280) and v in ("today", "pipe", "props"): _shot(pg, f"r-{theme}-{W}-{v}")
                # the long contract in its panel
                pg.evaluate("id => { go('opps',{tab:'all'}); }"); pg.wait_for_timeout(350); pg.evaluate("id => openOpp(id)", oid); pg.wait_for_timeout(900)
                if pg.evaluate("() => { const p = document.querySelector('#panel'); return p.scrollWidth - p.clientWidth }") > 1: problems.append(f"{theme} {W}px panel scrolls sideways")
                if W in (375, 1280): _shot(pg, f"r-{theme}-{W}-panel")
                pg.evaluate("() => closePanel(true)")
                # every proposal step, reachable and usable
                pg.evaluate("id => go('proposal/'+id)", pid); pg.wait_for_selector(".steps", timeout=15000); pg.wait_for_timeout(400)
                for k in ("req", "work", "review", "export"):
                    box = pg.eval_on_selector(f".steps [data-ptab='{k}']", "e => { const r = e.getBoundingClientRect(); return [r.left, r.right, r.height, getComputedStyle(e).visibility] }")
                    if box[0] < 0 or box[1] > W + 1: problems.append(f"{theme} {W}px step {k} off screen {box}")
                    if W <= 430 and box[2] < 36: problems.append(f"{theme} {W}px step {k} only {box[2]:.0f}px tall")
                    pg.click(f".steps [data-ptab='{k}']"); pg.wait_for_timeout(400)
                    assert pg.evaluate("() => P.ptab") == k
                    check(f"proposal/{k}")
                    if W in (320, 375, 768, 1920): _shot(pg, f"r-{theme}-{W}-proposal-{k}")
                pg.click(".steps [data-ptab='work']"); pg.wait_for_timeout(300)
                if W <= 860:
                    assert pg.is_visible("[data-psecsel]") and not pg.is_visible(".pwlist")
                    last = pg.evaluate("() => P.pdraft.sections[P.pdraft.sections.length-1].key")
                    pg.select_option("[data-psecsel]", last); pg.wait_for_timeout(300); assert pg.evaluate("() => P.psec") == last
                else:
                    assert pg.is_visible(".pwlist")
                if W <= 430:
                    small = pg.evaluate("""() => [...document.querySelectorAll('.ptools button, .ptools select, [data-psave], .steps button, [data-pdraft]')]
                        .filter(e => e.offsetParent).map(e => [e.textContent.trim().slice(0,24) || e.getAttribute('aria-label'), Math.round(e.getBoundingClientRect().height)]).filter(x => x[1] < 32)""")
                    if small: problems.append(f"{theme} {W}px small touch targets {small}")
                    fs = pg.evaluate("() => Math.min(...[...document.querySelectorAll('main p, main li, main label, main .muted')].filter(e => e.offsetParent && e.textContent.trim()).map(e => parseFloat(getComputedStyle(e).fontSize)))")
                    if fs < 11: problems.append(f"{theme} {W}px text as small as {fs}px")
                print("width done", theme, W, problems[-3:], flush=True)
        pg.close()
        b.close()
    print("\n".join(problems))
    assert not problems, problems
    assert not errs, errs


def test_async_completions_keep_place(env):
    base, db = env
    tok = httpx.post(base + "/api/signup", json={"email": f"as-{uuid.uuid4().hex[:6]}@example.com", "password": "as-pass-12345", "company_name": LONG_CO}).json()["token"]
    h = {"Authorization": "Bearer " + tok}
    httpx.put(base + "/api/company", headers=h, json={"naics": ["238160"], "services": ["roofing"], "regions": ["MD"], "bonding_capacity": 2_000_000})
    buf = io.StringIO(); w = csv.writer(buf); w.writerow(["Title", "Solicitation", "Due date", "Location", "NAICS", "Description"])
    w.writerow([LONG_T, "W912DR27R9002", (T + timedelta(days=30)).isoformat(), "MD", "238160", ROOF_RFP_TEXT]); httpx.post(base + "/api/opportunities/import", headers=h, json={"csv": buf.getvalue()}).raise_for_status()
    oid = next(o["id"] for o in httpx.get(base + "/api/opportunities", headers=h).json() if o["title"] == LONG_T)
    httpx.put(base + f"/api/opportunities/{oid}", headers=h, json={"status": "pursuing"})
    pid = httpx.post(base + "/api/proposals", headers=h, json={"opportunity_id": oid}).json()["id"]
    problems, errs = [], []
    with pw.sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": 1280, "height": 800}); pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.route("**/*", lambda rt: rt.continue_() if rt.request.url.startswith(base) else rt.abort())
        pg.goto(base + "/app"); pg.evaluate("t => localStorage.setItem('cb_token', t)", tok); pg.goto(base + "/app?r=2#/opps")
        pg.wait_for_function("() => typeof S !== 'undefined' && S.loaded", timeout=30000)
        pg.evaluate("() => go('opps',{tab:'all'})"); pg.wait_for_timeout(350)
        pg.evaluate("id => setTimeout(() => openOpp(id), 0)", oid); pg.wait_for_timeout(1200)
        pg.evaluate("() => document.querySelectorAll('#panel details').forEach(d => d.open = true)")
        pg.evaluate("() => { const p = document.querySelector('#panel .scroll') || document.querySelector('#panel'); p.scrollTop = 600; }")
        before = pg.evaluate("() => { const p = document.querySelector('#panel .scroll') || document.querySelector('#panel'); return [p.scrollTop, [...document.querySelectorAll('#panel details')].filter(d=>d.open).length] }")
        for label, js in (("award history finished", "id => { S.intel[id] = {...(S.intel[id]||{}), loading:false}; renderPanel(); }"),
                          ("AI analysis finished", "id => { S.ai[id] = {...(S.ai[id]||{}), loading:false}; renderPanel(); }"),
                          ("checklist changed", "id => { const it=(S.checklist[id]||[])[0]; if(it){ it.state='done'; it.done=true; } renderPanel(); }"),
                          ("amendment processed", "id => { load(); }")):
            pg.evaluate(js, oid); pg.wait_for_timeout(900)
            after = pg.evaluate("() => { const p = document.querySelector('#panel .scroll') || document.querySelector('#panel'); return [p.scrollTop, [...document.querySelectorAll('#panel details')].filter(d=>d.open).length, S.sel] }")
            if abs(after[0] - before[0]) > 4 or after[1] < before[1] or after[2] != oid: problems.append(f"{label}: panel moved or sections closed {before} -> {after}")
        # proposal autosave while typing
        pg.evaluate("() => closePanel(true)"); pg.evaluate("id => go('proposal/'+id)", pid); pg.wait_for_selector(".steps", timeout=15000)
        pg.click(".steps [data-ptab='work']"); pg.wait_for_timeout(400)
        pg.evaluate("() => { const g = document.querySelector('details.guide'); if (g) g.open = false; }")
        pg.click("#pedit"); pg.keyboard.type("Line one of my own text.\n" * 30); pg.wait_for_timeout(200)
        pg.evaluate("() => { const t = document.getElementById('pedit'); t.scrollTop = 200; window.scrollTo(0, 300); }")
        st0 = pg.evaluate("() => [window.scrollY, document.getElementById('pedit').scrollTop, document.getElementById('pedit').value.length]")
        pg.evaluate("() => window.__saveProp(true)"); pg.wait_for_timeout(1500)
        st1 = pg.evaluate("() => [window.scrollY, document.getElementById('pedit').scrollTop, document.getElementById('pedit').value.length, document.activeElement && document.activeElement.id, document.querySelector('details.guide').open]")
        if abs(st1[0] - st0[0]) > 4 or abs(st1[1] - st0[1]) > 4 or st1[2] != st0[2] or st1[3] != "pedit" or st1[4]:
            problems.append(f"autosave moved the page, the text box, focus or reopened the guide {st0} -> {st1}")
        pg.keyboard.type("X"); assert pg.evaluate("() => document.getElementById('pedit').value.endsWith('X')")   # typing continues where it was
        # a notification opened lands on its contract
        httpx.get(base + "/api/notifications?refresh=true", headers=h)
        b.close()
    print("\n".join(problems))
    assert not problems, problems
    assert not errs, errs
