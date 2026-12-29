"""Speed of the signed-in app on a large, realistic list. python qa/perf.py <backend dir> <notices.json> <count> [out.json]
Loads real, permitted historical notices (posted before Dec 21, 2026) into a throwaway company on a throwaway database."""
import os, sys, json, time, socket, subprocess, tempfile, uuid, statistics, shutil, hashlib
import httpx
from playwright.sync_api import sync_playwright
BE, SRC, N = os.path.abspath(sys.argv[1]), sys.argv[2], int(sys.argv[3]); db = os.path.join(tempfile.mkdtemp(), "perf.db")
CH = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
E = {k: v for k, v in os.environ.items() if not k.startswith(("STRIPE", "SAM_", "ANTHROPIC", "RESEND", "PREVIEW", "COPY_", "PROPOSAL_AI"))}; E.update(DATABASE_URL="sqlite:///" + db, JWT_SECRET="perf-local", CUSTOMER_EMAIL_MODE="off", DISABLE_SCHEDULER="1", SKIP_BACKGROUND_MATCH="1", PYTHONPATH=BE)
s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close(); base = f"http://127.0.0.1:{port}"
srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port)], cwd=BE, env=E, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(80):
    try:
        if httpx.get(base + "/app", timeout=1).status_code == 200: break
    except Exception: pass
    time.sleep(.5)
try:
    tok = httpx.post(base + "/api/signup", json={"email": "perf@example.com", "password": "perf-pass-1", "company_name": "Perf Co"}).json()["token"]; h = {"Authorization": "Bearer " + tok}
    httpx.put(base + "/api/company", headers=h, json={"naics": ["236220", "238220", "238160", "238210"], "services": ["HVAC", "roofing", "renovation", "electrical"], "regions": ["VA", "MD", "DC", "NC", "PA"], "bonding_capacity": 5000000}, timeout=60); cid = httpx.get(base + "/api/company", headers=h).json()["id"]
    code = f"""
import json, uuid; from app.database import SessionLocal, Opportunity; se=SessionLocal(); cols={{c.name for c in Opportunity.__table__.columns}}
rows=[n for n in json.load(open({SRC!r})) if n['sam_posted_date'][:10]<='2026-12-21']; near=[n for n in rows if n.get('pop_state') in ('VA','MD','DC','NC','PA')]; rest=[n for n in rows if n not in near]
for i,n in enumerate((near+rest)[:{N}]):
    d={{k:v for k,v in n.items() if k in cols and k not in ('id','company_id','value')}}; d.update(due_date=n.get('due_date') or '', value=n.get('value') or 0, location=n.get('pop_state') or '', set_aside=n.get('set_aside') or '', agency=n.get('agency') or '', naics=n.get('naics') or '')
    se.add(Opportunity(id=f'perf{{i:05d}}',company_id={cid!r},source='sam.gov',status='pursuing' if i%60==0 else 'new',description_text=((n.get('desc') or '')+' ')*6,**d))
se.commit(); print(se.query(Opportunity).count())"""
    print("rows", subprocess.run([sys.executable, "-c", code], cwd=BE, env=E, capture_output=True, text=True).stdout.strip()); R = {"rows": N}
    def t(f, n=5): xs = []; [xs.append((lambda a: (f(), time.perf_counter() - a)[1])(time.perf_counter())) for _ in range(n)]; return [round(xs[0] * 1000), round(statistics.median(xs[1:]) * 1000)]
    cl = httpx.Client(headers={**h, "Accept-Encoding": "gzip"}, timeout=120); R["api_opportunities_ms_first_then_median"] = t(lambda: cl.get(base + "/api/opportunities")); r = cl.get(base + "/api/opportunities")
    R["opportunities_kb_decoded"] = round(len(r.content) / 1024); R["opportunities_kb_sent"] = round(int(r.headers.get("content-length") or r.num_bytes_downloaded) / 1024); R["api_calendar_ms"] = None
    for u in ("/api/today", "/api/me", "/api/proposals", "/api/notifications"): R["GET " + u + " ms"] = t(lambda: cl.get(base + u), 4)[1]
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=CH, args=["--no-sandbox"])
        def run(net=None):
            c = b.new_context(viewport={"width": 1366, "height": 860}); pg = c.new_page(); reqs = []; pg.on("request", lambda q: reqs.append(q.method + " " + q.url.replace(base, "").split("?")[0]) if q.url.startswith(base) else None); pg.route("**/*", lambda rt: rt.continue_() if rt.request.url.startswith(base) else rt.abort())
            pg.goto(base + "/app"); pg.evaluate("t => localStorage.setItem('cb_token', t)", tok); reqs.clear()
            if net: cd = c.new_cdp_session(pg); cd.send("Network.enable"); cd.send("Network.emulateNetworkConditions", net)
            a = time.perf_counter(); pg.goto(base + "/app#/opps"); pg.reload(); pg.wait_for_function("() => typeof S !== 'undefined' && S.loaded && document.querySelector('.row .t')", timeout=120000); ready = time.perf_counter() - a; pg.wait_for_timeout(2500); return pg, ready, reqs
        pg, ready, reqs = run(); R["list_ready_ms"] = round(ready * 1000); import collections; R["requests_at_load"] = len(reqs); R["repeated_requests"] = {k: v for k, v in collections.Counter(reqs).items() if v > 1 and "/api/" in k}
        R["render_list_ms"] = pg.evaluate("() => { const x=[]; for(let i=0;i<7;i++){ const a=performance.now(); render(); document.body.offsetHeight; x.push(performance.now()-a); } x.sort((a,b)=>a-b); return Math.round(x[3]) }")
        R["type_one_letter_ms"] = pg.evaluate("() => { const q=document.querySelector('#q'); const x=[]; for(const w of ['r','ro','roo','roof']){ const a=performance.now(); const e=document.querySelector('#q'); e.value=w; e.dispatchEvent(new Event('input',{bubbles:true})); document.body.offsetHeight; x.push(performance.now()-a); } const e=document.querySelector('#q'); e.value=''; e.dispatchEvent(new Event('input',{bubbles:true})); x.sort((a,b)=>a-b); return Math.round(x[2]) }")
        R["open_detail_ms"] = pg.evaluate("() => { const x=[]; for(const o of S.opps.slice(0,6)){ const a=performance.now(); openOpp(o.id); document.body.offsetHeight; x.push(performance.now()-a); } x.sort((a,b)=>a-b); return Math.round(x[3]) }"); pg.evaluate("() => closePanel()")
        for v in ("today", "pipe", "cal", "insights"): R[f"go_{v}_ms"] = pg.evaluate("v => { const a=performance.now(); go(v); document.body.offsetHeight; return Math.round(performance.now()-a) }", v); pg.wait_for_timeout(700)
        pg, ready, reqs = run({"offline": False, "latency": 300, "downloadThroughput": 1.6e6 / 8, "uploadThroughput": 750e3 / 8}); R["list_ready_slow_phone_network_ms"] = round(ready * 1000); b.close()
    print(json.dumps(R, indent=1)); len(sys.argv) > 4 and json.dump(R, open(sys.argv[4], "w"), indent=1)
finally: srv.terminate()
