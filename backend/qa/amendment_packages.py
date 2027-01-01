"""Cycle 8, Phase 4: real solicitations with their real amendments through the product's own routes. The expectations below were written from the documents'
text before the first run. python qa/amendment_packages.py <docs folder> <out.json>. The contractor's answers are fictional; nothing is sent anywhere.

moves: what the later document changes that ConstructBid should put in front of the contractor, as (topic, old, new) for values it compares, or words a listed
change must contain. unclear: points where the documents disagree and nothing in them says which controls. stale: words the final must not contain once settled."""
import os, sys, re, json, uuid
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "tests")]
os.environ["DATABASE_URL"] = f"sqlite:////tmp/cb_amd_{uuid.uuid4().hex[:6]}.db"; os.environ.setdefault("DISABLE_SCHEDULER", "1")
E = {
 "web-miami-switchgear": dict(files=(0, 1), due="2025-09-02T14:00:00-04:00", state="FL", moves=[("bid_deadline", "Sep 2, 2025", "Sep 16, 2025")], words=[], unclear=[], stale_due="2025-09-02", new_due="2025-09-16", amendments=1),
 "web-osu-skoro": dict(files=(0, 1), due="2024-10-08T14:00:00-07:00", state="OR", moves=[("bid_deadline", "Oct 8, 2024", "Oct 10, 2024")], words=[], unclear=[], stale_due="2024-10-08", new_due="2024-10-10", amendments=1),
 "c8-acoe-hvac": dict(files=(1, 2, 3), due="2025-05-13T12:00:00-07:00", state="CA", moves=[], words=[("units go on the ground, not the roof", r"ground level"), ("the alternate is removed", r"alternate for HVAC installation is no longer"), ("bid bond form added", r"bid bond"), ("damages of $500 a day added", r"\$500\.00|[Ll]iquidated damages"), ("finish by June 6, 2025", r"June 6"), ("non-collusion affidavit added", r"[Nn]on-collusion"), ("subcontractor list added", r"[Dd]esignation of [Ss]ubcontractors"), ("revised bid form", r"[Rr]evised [Bb]id [Ff]orm")], unclear=[("validity", ("120", "90"))], amendments=2),
 "c8-acoe-elec": dict(files=(1, 2, 3), due="2025-05-13T12:00:00-07:00", state="CA", moves=[], words=[("units go on the ground, not the roof", r"ground level"), ("the alternate is removed", r"alternate for electrical installation is no longer"), ("bid bond form added", r"bid bond"), ("damages of $500 a day added", r"\$500\.00|[Ll]iquidated damages"), ("finish by June 6, 2025", r"June 6"), ("non-collusion affidavit added", r"[Nn]on-collusion"), ("subcontractor list added", r"[Dd]esignation of [Ss]ubcontractors"), ("revised bid form", r"[Rr]evised [Bb]id [Ff]orm")], unclear=[("validity", ("120", "90"))], amendments=2),
 "c8-acoe-paint": dict(files=(1, 2, 3), due="2025-05-13T12:00:00-07:00", state="CA", moves=[], words=[("casework doors not painted", r"casework are not to be painted"), ("restroom skylight wells painted", r"skylight wells are to be painted"), ("hallway skylight wells not painted", r"skylight wells are not to be painted"), ("bid bond form added", r"bid bond"), ("damages of $500 a day added", r"\$500\.00|[Ll]iquidated damages"), ("non-collusion affidavit added", r"[Nn]on-collusion"), ("revised bid form", r"[Rr]evised [Bb]id [Ff]orm")], unclear=[("validity", ("120", "90"))], amendments=2),
 "c8-acoe-do1": dict(files=(0, 2, 3), due="2025-07-30T14:00:00-07:00", state="CA", moves=[], words=[("operable partition track changed", r"Modernfold|OPERABLE PANEL"), ("vinyl wall covering section added", r"097216"), ("sheets replaced", r"remove and replace sheet"), ("lock finish changed", r"613|oil-rubbed"), ("list all subcontractors with the bid", r"list all subcontractors"), ("extinguisher now wall mounted", r"wall mount")], unclear=[], amendments=2),
}


def main():
    docs, out = sys.argv[1], sys.argv[2]
    from test_zz_attachments import client, acct, opp, flag
    import fixtures_attachments as F
    from app import main as M; from app.database import SessionLocal, Opportunity, OppDocument
    import app.routes_attach as RA
    os.environ["ATTACHMENTS_PROTOTYPE"] = "1"; R = {}
    for name, e in E.items():
        d = json.load(open(f"{docs}/{name}.json")); import app.attach as AT0; [AT0.plain(f["x"]) for f in d["files"] if f.get("x")]; r = R[name] = {"title": d["title"], "source": d["agency"], "checks": []}; C = lambda b, k, ok, det="": r["checks"].append([b, k, bool(ok), str(det)[:400]])
        h, c = acct(); oid = opp(c); s = SessionLocal(); o = s.get(Opportunity, oid); o.title = d["title"]; o.due_date = e["due"][:10]; o.response_deadline_raw = e["due"]; o.pop_state = e["state"]; o.scope = d["title"]; o.set_aside = ""; o.description_text = d["title"]; s.commit(); s.close()
        pid = client.post("/api/proposals", headers=h, json={"opportunity_id": oid}).json()["id"]
        get = lambda: client.get(f"/api/proposals/{pid}", headers=h).json()
        p = get(); K = [x["key"] for x in p["sections"]]; words = {k: f"Our own words for {k}, typed by the contractor before the amendment." for k in K[:4]}
        sec = [{**x, "body": words.get(x["key"], x.get("body") or "")} for x in p["sections"]]; u = client.put(f"/api/proposals/{pid}", headers=h, json={"sections": sec, "answers": {"duration": "45", "validity_days": "120"}, "version": p["version"]}); r["saved"] = u.status_code
        def put(i):
            """The pages as collected: the original file isn't kept, so the saved page text goes in as the document's text."""
            f = d["files"][i]; import app.attach as AT; x = f["x"]; real = AT.extract; AT.extract = lambda k, b, _x=x: _x
            try: q = client.post(f"/api/opportunities/{oid}/attachments?name=x.pdf", headers={**h, "content-type": "application/pdf", "x-file-name": f["name"]}, content=F.pdf([[f"stand-in {i} {name}"]])) if False else None
            finally: AT.extract = real
            return q
        from test_zz_attachments import up
        import app.attach as AT, urllib.parse
        real = AT.extract; ids = []
        for n, i in enumerate(e["files"]):
            f = d["files"][i]; AT.extract = lambda k, b, _x=f["x"]: _x
            q = up(h, oid, urllib.parse.unquote(f["name"]), F.pdf([[f"stand-in {name} {i}"]])); AT.extract = real
            if q.status_code != 200: r["upload"] = [q.status_code, q.text[:200]]; continue
            ids.append(q.json()["id"])
            if n == 0:
                for a in [ids[0]]: client.post(f"/api/attachments/{a}/reviewed", headers=h, json={"reviewed": True})
                r["ready_before"] = [x["text"] for g in get()["readiness"]["groups"] if g["id"] == "consistency" for x in g["items"]]
        ch = client.get(f"/api/opportunities/{oid}/changes", headers=h).json(); g = get(); cons = [x["text"] for q in g["readiness"]["groups"] if q["id"] == "consistency" for x in q["items"]]
        r["docs"] = [[x["name"], x["label"], x["issued"], x["amendment"], len(x["changes"])] for x in ch["docs"]]; r["topics"] = [[t["label"], [[q["label"], q["value"]] for q in t["says"]]] for t in ch["topics"]]; r["changes"] = {x["label"]: [q["quote"][:220] for q in x["changes"]] for x in ch["docs"] if x["amendment"]}
        C("1 detects the revision", f"{e['amendments']} amendment(s) recognised", sum(1 for x in ch["docs"] if x["amendment"]) == e["amendments"], r["docs"])
        for t, a, b in e["moves"]:
            v = [q["value"] for x in ch["topics"] if x["topic"] == t for q in x["says"]]; C("2 shows what changed", f"{t}: {a} to {b}", any(a in z for z in v) and any(b in z for z in v), v); C("2 shows what changed", f"{t}: only the real dates", all(a in z or b in z for z in v), v)
        allq = " ".join(q["quote"] for x in ch["docs"] for q in x["changes"])
        for k, rx in e["words"]: C("2 shows what changed", k, re.search(rx, allq))
        now = {x["key"]: x.get("body") for x in g["sections"]}; C("3 keeps the contractor's work", "every typed section unchanged", all(now.get(k) == w for k, w in words.items()), "")
        C("4 reopens the readiness review", "the amendment has to be read", any("haven't marked" in x for x in cons), cons); C("4 reopens the readiness review", "final files locked", client.get(f"/api/proposals/{pid}/export.docx?final=1", headers=h).status_code == 409)
        for t, vs in e["unclear"]:
            v = [q["value"] for x in ch["topics"] if x["topic"] == t for q in x["says"]]; C("5 asks when it isn't clear which controls", f"{t}: {' or '.join(vs)}", all(any(z.startswith(q) for z in v) for q in vs), v)
        C("5 asks when it isn't clear which controls", "nothing chosen for the contractor", all(t["decided"] is None for t in ch["topics"]))
        for a in ids: client.post(f"/api/attachments/{a}/reviewed", headers=h, json={"reviewed": True})
        if e.get("new_due"):
            t = next((x for x in ch["topics"] if x["topic"] == "bid_deadline"), None); nd = e["moves"][0][2]; pick = next((q for q in (t or {}).get("says", []) if nd in q["value"]), None)
            if pick: client.post(f"/api/opportunities/{oid}/changes/{t['id']}", headers=h, json={"doc": pick["doc"], "value": pick["value"]})
            g = get(); cons = [x["text"] for q in g["readiness"]["groups"] if q["id"] == "consistency" for x in q["items"]]
            C("6 keeps old information out of the final", "the old deadline in the record is flagged", any("still" in x and nd[:-6].strip() in x for x in cons), cons); dc = (g["readiness"].get("due_controls") or {}).get("date"); C("6 keeps old information out of the final", "the proposal shows the new date", dc == e["new_due"], dc)
        if e["unclear"]:
            t = next((x for x in ch["topics"] if x["topic"] == "validity"), None); lo = next((q for q in (t or {}).get("says", []) if q["value"].startswith("120")), None)
            if lo:
                client.post(f"/api/opportunities/{oid}/changes/{t['id']}", headers=h, json={"doc": lo["doc"], "value": lo["value"]}); p = get(); client.put(f"/api/proposals/{pid}", headers=h, json={"answers": {**(p.get("answers") or {}), "validity_days": "90"}, "version": p["version"]}); g = get(); cons = [x["text"] for q in g["readiness"]["groups"] if q["id"] == "consistency" for x in q["items"]]
                C("6 keeps old information out of the final", "a 90 day answer is caught after 120 is chosen", any("120" in x and "90" in x for x in cons), cons)
            else: C("6 keeps old information out of the final", "a 90 day answer is caught after 120 is chosen", False, "the point was never raised")
        if name.startswith("c8-acoe") and name != "c8-acoe-do1":
            t = next((x for x in ch["topics"] if x["topic"] == "finish_by"), None); C("6 keeps old information out of the final", "the old June 13 finish date is put beside the new June 6 one", t and {q["value"] for q in t["says"]} == {"Fri, Jun 13, 2025", "Fri, Jun 6, 2025"}, t)
            pick = next((q for q in (t or {}).get("says", []) if "Jun 6" in q["value"]), None)
            if pick: client.post(f"/api/opportunities/{oid}/changes/{t['id']}", headers=h, json={"doc": pick["doc"], "value": pick["value"]})
            p = get(); client.put(f"/api/proposals/{pid}", headers=h, json={"answers": {**(p.get("answers") or {}), "approach": "set the units beside each classroom and finish by June 13, 2025"}, "version": p["version"]}); g = get(); cons = [x["text"] for q in g["readiness"]["groups"] if q["id"] == "consistency" for x in q["items"]]
            C("6 keeps old information out of the final", "text that still uses June 13 is caught and export stays locked", any("June 13, 2025" in x and "controls" in x for x in cons) and client.get(f"/api/proposals/{pid}/export.docx?final=1", headers=h).status_code == 409, [x[:160] for x in cons][:12])
    json.dump(R, open(out, "w"), indent=1); by = {}
    for n, r in R.items():
        print("==", n, r.get("upload") or "", r["saved"])
        for b, k, ok, det in r["checks"]: by.setdefault(b, [0, 0]); by[b][0] += ok; by[b][1] += 1; ok or print("   MISS", b, "|", k, "|", det[:260])
    for b in sorted(by): print(b, by[b])
main()
