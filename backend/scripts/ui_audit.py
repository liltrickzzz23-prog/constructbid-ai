"""Presses every control on every page as a fictional contractor and reports what goes wrong (Cycle 6, Phase 2).

  python scripts/ui_audit.py <base url> [width] [light|dark] [slow]      local copy, or from accept_walk.py on live staging

On each page: opens every section, presses every button that doesn't delete, pay, sign out, send or leave the site, tries every menu
and filter, types in every box, and after each one checks for script errors, failed requests, broken words (undefined, NaN, null),
the page jumping, a section closing by itself, typed words lost, sideways scrolling, text cut off and controls too small to tap.
Then it reloads, goes back and compares the same numbers and dates on different pages. Prints [UIAUDIT] lines."""
import os, sys, re, json, time
SKIP = r"sign ?out|log ?out|delete|remove|cancel (subscription|plan)|subscribe|upgrade|checkout|billing|pay\b|close account|erase|download|export|print|send|invite|stripe|email me|test (email|alert)|share|restart|start over|submit(?!ted)|discard|leave out"
BAD = r"\bundefined\b|\bNaN\b|\[object Object\]|\bInvalid Date\b|(?<![\w-])null(?![\w-])|\{\{|\$\{"
PAGES = ["today", "opps", "cal", "pipe", "props", "library", "company", "settings", "insights", "notif", "field", "recomp", "more", "compare", "help"]
CTL = "main button:not([disabled]), main summary, main select, main [role=tab], main a[href^='#']"


def audit(pg, tag, out=print, limit=70, only=None):
    F = []; seen = set(); st = {"controls": 0, "pages": 0}; errs = []; net = []
    pg.on("pageerror", lambda e: errs.append(str(e)[:200])); pg.on("response", lambda r: r.status >= 500 and "analyze" not in r.url and "recompetes" not in r.url and net.append(f"{r.status} {r.url.split('?')[0][-60:]}"))
    def bad(kind, where, what):
        k = (kind, where, str(what)[:80])
        if k not in seen: seen.add(k); F.append([kind, where, str(what)[:260]]); out("[UIAUDIT]", tag, kind, "|", where, "|", str(what)[:260])
    def look(where):
        if errs: bad("script error", where, errs[-1]); errs.clear()
        if net: bad("failed request", where, net[-1]); net.clear()
        t = pg.evaluate("() => [document.querySelector('main')||document.body, document.querySelector('#panel')].filter(Boolean).map(x=>x.innerText).join('\\n')")
        m = re.search(BAD, t);  m and bad("broken words", where, t[max(0, m.start() - 60):m.end() + 40].replace("\n", " "))
        w = pg.evaluate("() => document.documentElement.scrollWidth - innerWidth"); w > 1 and bad("sideways scroll", where, f"{w}px")
        for x in pg.evaluate("""() => [...document.querySelectorAll('main button, main .tag, main h1, main h2, main h3, main label, #panel button, #panel .tag')].filter(e=>e.offsetParent && e.scrollWidth>e.clientWidth+3 && getComputedStyle(e).overflow!=='visible' && getComputedStyle(e).textOverflow!=='ellipsis' && getComputedStyle(e).display!=='inline').slice(0,4).map(e=>e.innerText.slice(0,60)+' '+(e.scrollWidth-e.clientWidth))"""): bad("text cut off", where, x)
    def settle(ms=350):
        pg.wait_for_timeout(ms)
        try: pg.wait_for_function("() => !document.querySelector('main .skel')", timeout=9000)
        except Exception: bad("still loading after 9 seconds", "?", pg.evaluate("S.view"))
    def key(): return pg.evaluate("s => [...document.querySelectorAll(s)].filter(e=>e.offsetParent).map(e=>[e.tagName,(e.innerText||e.getAttribute('aria-label')||e.id||'').trim().slice(0,60),Object.keys(e.dataset).join(',')])", CTL)
    avail = pg.evaluate("() => Object.keys(typeof VIEWS!=='undefined'?VIEWS:{})") or []
    for page in only or PAGES:
        try:
            pg.evaluate("v => { try{closePanel(true)}catch(e){} go(v) }", page); settle(900)
        except Exception as e: bad("page would not open", page, e); continue
        if pg.evaluate("S.view") != page and page not in ("compare", "help"): bad("page went elsewhere", page, pg.evaluate("S.view"))
        st["pages"] += 1; look(page); names = pg.evaluate("() => [...document.querySelectorAll('main button, main input, main select, main textarea')].filter(e=>e.offsetParent && !(e.textContent||'').trim() && !e.getAttribute('aria-label') && !e.getAttribute('title') && !e.labels?.length && !e.getAttribute('placeholder') && e.type!=='file').map(e=>e.outerHTML.slice(0,110))")
        for x in names[:3]: bad("control without a name", page, x)
        if pg.viewport_size["width"] < 600:
            for x in pg.evaluate("() => [...document.querySelectorAll('main button, main select, main summary')].filter(e=>{const r=e.getBoundingClientRect(); return e.offsetParent && (r.height<23.5||r.width<23.5)}).slice(0,3).map(e=>(e.innerText||e.getAttribute('aria-label')||'').slice(0,40)+' '+Math.round(e.getBoundingClientRect().width)+'x'+Math.round(e.getBoundingClientRect().height))"): bad("hard to tap", page, x)
        done = set()
        for tag_, name, ds in key()[:limit]:
            k = (tag_, re.sub(r"\d+", "#", name), ds)
            if k in done or re.search(SKIP, name + " " + ds, re.I): continue
            done.add(k)
            try:
                h = pg.evaluate_handle("a => [...document.querySelectorAll(a[0])].filter(e=>e.offsetParent).find(e=>e.tagName===a[1] && (e.innerText||e.getAttribute('aria-label')||e.id||'').trim().slice(0,60)===a[2] && Object.keys(e.dataset).join(',')===a[3])", [CTL, tag_, name, ds]).as_element()
                if not h: continue
                st["controls"] += 1; where = f"{page} > {name or ds or tag_}"; h.scroll_into_view_if_needed(timeout=2000); y = pg.evaluate("scrollY")
                if tag_ == "SELECT":
                    was = h.evaluate("e => e.value"); vs = h.evaluate("e => [...e.options].filter(o=>!o.disabled).map(o=>o.value)")
                    for v in vs[:4]:
                        h = pg.evaluate_handle("a => [...document.querySelectorAll('main select')].filter(e=>e.offsetParent).find(e=>(e.innerText||'').trim().slice(0,60)===a[0] && Object.keys(e.dataset).join(',')===a[1])", [name, ds]).as_element()
                        if not h: break
                        h.select_option(v); settle(250); look(where + "=" + v)
                    h and pg.evaluate("a => a[0].isConnected && (a[0].value=a[1], a[0].dispatchEvent(new Event('change',{bubbles:true})))", [h, was]); settle(200)
                else:
                    was = h.evaluate("e => e.tagName==='SUMMARY' ? e.parentElement.open : null"); h.click(timeout=3000); settle(300); look(where)
                    if was is False:                       # a section opened by hand must still be open after the page has finished loading and redrawn itself
                        pg.wait_for_timeout(700); o = pg.evaluate("n => { const s=[...document.querySelectorAll('main summary')].find(e=>e.offsetParent&&e.innerText.trim().slice(0,60)===n); return s?s.parentElement.open:null }", name); o is False and bad("section closed by itself", where, "")
                    if pg.evaluate("S.view") == page and tag_ == "SUMMARY" and abs(pg.evaluate("scrollY") - y) > 400: bad("page jumped", where, f"{y} to {pg.evaluate('scrollY')}")
                if pg.query_selector("#panel.open, #panel[aria-hidden=false]") or pg.evaluate("() => S.view") != page:
                    pg.evaluate("v => { try{closePanel(true)}catch(e){} go(v) }", page); settle(400)
                pg.keyboard.press("Escape")
            except Exception as e:
                s = str(e)
                if "Timeout" in s and ("intercepts" in s or "not visible" in s): bad("covered by something else", f"{page} > {name}", re.sub(r"\s+", " ", s)[-200:])
                pg.evaluate("v => { try{closePanel(true)}catch(e){} if(S.view!==v) go(v) }", page); settle(300)
        for i in range(4):                          # typed words must survive a redraw
            el = pg.evaluate_handle("i => [...document.querySelectorAll('main textarea, main input[type=text], main input:not([type])')].filter(e=>e.offsetParent&&!e.readOnly&&!e.disabled&&!e.value&&(e.maxLength<0||e.maxLength>11))[i]", i).as_element()
            if not el: break
            try:
                nm = el.evaluate("e => e.name||e.id||e.placeholder||e.getAttribute('aria-label')||''"); el.click(timeout=2000); pg.keyboard.type("audit words"); pg.wait_for_timeout(500); pg.evaluate("() => render()"); pg.wait_for_timeout(250)
                if not pg.evaluate("() => [...document.querySelectorAll('main input, main textarea')].some(e=>(e.value||'').includes('audit words'))"): bad("typed words lost", page, nm)
                pg.evaluate("() => { for(const e of document.querySelectorAll('main input, main textarea')) if((e.value||'')==='audit words'){ e.value=''; e.dispatchEvent(new Event('input',{bubbles:true})); } }"); pg.wait_for_timeout(300)
            except Exception: pass
        pg.evaluate("v => { try{closePanel(true)}catch(e){} go('today'); }", page); settle(200)
    if not only: detail(pg, bad, look, settle, st); proposals(pg, bad, look, settle, st)
    agree(pg, bad); out("[UIAUDIT]", tag, "DONE", json.dumps({**st, "findings": len(F)})); return F, st


def press(pg, root, where0, back, bad, look, settle, st, limit=80):
    done = set(); q = f"{root} button:not([disabled]), {root} summary, {root} select"
    items = pg.evaluate("s => [...document.querySelectorAll(s)].filter(e=>e.offsetParent).map(e=>[e.tagName,(e.innerText||e.getAttribute('aria-label')||e.id||'').trim().slice(0,60),Object.keys(e.dataset).join(',')])", q)
    for tg, name, ds in items[:limit]:
        k = (tg, re.sub(r"\d+", "#", name), ds)
        if k in done or re.search(SKIP, name + " " + ds, re.I): continue
        done.add(k)
        try:
            h = pg.evaluate_handle("a => [...document.querySelectorAll(a[0])].filter(e=>e.offsetParent).find(e=>e.tagName===a[1] && (e.innerText||e.getAttribute('aria-label')||e.id||'').trim().slice(0,60)===a[2] && Object.keys(e.dataset).join(',')===a[3])", [q, tg, name, ds]).as_element()
            if not h: continue
            st["controls"] += 1; w = f"{where0} > {name or ds or tg}"; h.scroll_into_view_if_needed(timeout=2000)
            if tg == "SELECT":
                for v in h.evaluate("e => [...e.options].filter(o=>!o.disabled).map(o=>o.value)")[:3]: h.is_visible() and h.select_option(v); settle(250); look(w + "=" + v)
            else:
                was = h.evaluate("e => e.tagName==='SUMMARY' ? e.parentElement.open : null"); h.click(timeout=3000); settle(350); look(w)
                if was is False:
                    pg.wait_for_timeout(700); o = pg.evaluate("a => { const s=[...document.querySelectorAll(a[0]+' summary')].find(e=>e.offsetParent&&e.innerText.trim().slice(0,60)===a[1]); return s?s.parentElement.open:null }", [root, name]); o is False and bad("section closed by itself", w, "")
        except Exception as e:
            t = str(e); "intercepts" in t and bad("covered by something else", f"{where0} > {name}", re.sub(r"\s+", " ", t)[-200:])
        back()


def detail(pg, bad, look, settle, st):
    """One opportunity of each kind there is: a match, an early notice, a closed one, one of the contractor's own."""
    ids = pg.evaluate("() => { const o=OPPS(), p=f=>(o.find(f)||{}).id; return [...new Set([p(x=>!x.closed&&bucket(x)==='review'), p(x=>x.status==='pursuing'), p(x=>x.closed), p(x=>!x.sam_notice_id), p(x=>!x.due_date), p(x=>!x.stage.accepting)])].filter(Boolean).slice(0,6) }")
    for i in ids:
        def back(): pg.evaluate("i => { if(S.view!=='opps') go('opps'); if(S.sel!==i) openOpp(i) }", i); pg.wait_for_timeout(250)
        back(); settle(1200); t = pg.evaluate("i => OPPS().find(x=>x.id===i).titleClean.slice(0,40)", i); look("detail: " + t); st["pages"] += 1
        press(pg, "#panel", "detail: " + t, back, bad, look, settle, st, 60); pg.evaluate("() => closePanel(true)")


def proposals(pg, bad, look, settle, st):
    pid = pg.evaluate("async () => { const l=await api('/api/proposals'); const a=Array.isArray(l)?l:l.proposals||[]; return a.length?a[0].id:null }")
    if not pid: return
    for tab in ("req", "work", "pack", "review", "export"):
        def back(): pg.evaluate("a => { try{closePanel(true)}catch(e){} if(S.view!=='proposal'||P.ptab!==a[1]){ P.ptab=a[1]; go('proposal/'+a[0]) } }", [pid, tab]); pg.wait_for_timeout(300)
        back(); settle(1200); look("proposal " + tab); st["pages"] += 1; press(pg, "main", "proposal " + tab, back, bad, look, settle, st, 70)


def agree(pg, bad):
    """The same number or date must be the same everywhere, before and after a reload and after going back."""
    N = "() => { const c=counts(OPPS()); return {c, badge:[...document.querySelectorAll('nav [data-go=opps] .n, nav [data-go=opps] .badge')].map(e=>e.innerText)} }"
    a = pg.evaluate(N); pg.reload(); pg.wait_for_function("() => typeof S !== 'undefined' && S.loaded", timeout=60000); pg.wait_for_timeout(900); b = pg.evaluate(N)
    if a["c"] != b["c"]: bad("counts changed after a reload", "opps", [a["c"], b["c"]])
    pg.evaluate("() => go('opps')"); pg.wait_for_timeout(900)
    for i, t in pg.evaluate("() => OPPS().filter(x=>!x.closed&&x.due_date).slice(0,6).map(x=>[x.id,fmtDate(x.due_date,{month:'short',day:'numeric'})])"):
        pg.evaluate("i => openOpp(i)", i)
        try: pg.wait_for_selector("#panel .decision", timeout=15000)
        except Exception: bad("detail would not open", i, ""); continue
        p = pg.inner_text("#panel"); t not in p and bad("different due date in the detail", "opps", [t, p[:160]]); pg.evaluate("() => closePanel(true)")
    pg.evaluate("() => { go('opps'); }"); pg.wait_for_timeout(300); pg.evaluate("() => go('company')"); pg.wait_for_timeout(400); pg.go_back(); pg.wait_for_timeout(700)
    v = pg.evaluate("S.view"); v != "opps" and bad("Back went somewhere else", "company > Back", v)


def local(base, w, scheme, slow):
    sys.path[:0] = [os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "qa")]
    from playwright.sync_api import sync_playwright
    import demo_proposals as DP
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=DP.CHROME, args=["--no-sandbox"]); cx = b.new_context(viewport={"width": w, "height": 844 if w < 600 else 900}, color_scheme=scheme, has_touch=w < 600); pg = cx.new_page()
        pg.on("dialog", lambda d: d.dismiss()); pg.goto(base + "/app"); pg.wait_for_selector("#loginForm"); pg.fill("#loginForm input[name=email]", os.environ.get("AUD_EMAIL", "founder@example.com")); pg.fill("#loginForm input[name=password]", os.environ.get("AUD_PW", "")); pg.press("#loginForm input[name=password]", "Enter")
        pg.wait_for_function("() => typeof S !== 'undefined' && S.loaded", timeout=60000)
        if slow: c = cx.new_cdp_session(pg); c.send("Network.enable"); c.send("Network.emulateNetworkConditions", {"offline": False, "latency": 400, "downloadThroughput": 90000, "uploadThroughput": 40000})
        F, st = audit(pg, f"{w}-{scheme}{'-slow' if slow else ''}"); json.dump({"findings": F, **st}, open(f"/tmp/uiaudit-{w}-{scheme}{'-slow' if slow else ''}.json", "w"), indent=1); b.close()


if __name__ == "__main__": local(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 1440, sys.argv[3] if len(sys.argv) > 3 else "light", "slow" in sys.argv)
