"""Source labels (Dec 28, area 1): only a record from SAM.gov may carry the SAM.gov label, whatever its fields look like.
Also the submission package, solicitation formatting and consistency checks (areas 2 to 4)."""
import os, io, uuid, sys, base64, zipfile, json, re
os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/cb_v3.db"); os.environ.setdefault("DISABLE_SCHEDULER", "1")
from datetime import date, timedelta
import pytest
from fastapi.testclient import TestClient
import app.main as m, app.database as D
from app import sources as SRC, docfmt as DF, package as PK, consistency as CK, propgen as G, proposal as PR
sys.path.insert(0, os.path.dirname(__file__))
from fixtures_solicitations import ROOF_RFP, ROOF_RFP_TEXT, HVAC_RFQ, HVAC_RFQ_TEXT
D.init_db(); client = TestClient(m.app); T = date.today(); DUE = (T + timedelta(days=25)).isoformat()

@pytest.fixture(autouse=True)
def _no_bg(monkeypatch): monkeypatch.setenv("SKIP_BACKGROUND_MATCH", "1")

def acct(**k):
    h = {"Authorization": "Bearer " + client.post("/api/signup", json={"email": f"src-{uuid.uuid4().hex[:8]}@example.com", "password": "src-password-1", "company_name": "Source Co (fictional)"}).json()["token"]}
    client.put("/api/company", headers=h, json={"naics": ["238160"], "services": ["roofing"], "regions": ["MD", "VA"], "bonding_capacity": 1_000_000, **k}); return h

def cid(h): return client.get("/api/company", headers=h).json()["id"]

def csv_import(h, sol="FICT27R0001", due=DUE, value="4500000", setaside="Small Business", title="Roof replacement, Building 9 (fictional)"):
    t = f'Title,Agency,Solicitation,Due date,Location,NAICS,Set-aside,Value,Description\n"{title}",Example Agency,{sol},{due},MD,238160,{setaside},{value},"Replace the roof. A bid bond is required."\n'
    client.post("/api/opportunities/import", headers=h, json={"csv": t, "filename": "leads.csv"}).raise_for_status()
    return next(o for o in client.get("/api/opportunities", headers=h).json() if o["source"].startswith("csv"))

def sam_row(h, **k):
    se = D.SessionLocal(); oid = uuid.uuid4().hex[:12]
    se.add(D.Opportunity(id=oid, company_id=cid(h), title="Roof repair, Building 5 (fictional)", agency="DEPT OF DEFENSE", naics="238160", set_aside=k.get("set_aside", ""), due_date=DUE, value=k.get("value", 0), pop_state="MD", location="MD",
                         source="sam.gov", sam_notice_id="n-" + oid, sam_sol_number="FICTSAM" + oid[:4], sam_type="Solicitation", description_text="Replace the roof. A bid bond is required.", status="reviewing")); se.commit(); se.close()
    return next(o for o in client.get("/api/opportunities", headers=h).json() if o["id"] == oid)

def kinds(o):
    r = o["rec"]; ks = [c["src"]["k"] for c in (r.get("assess") or {}).get("checks") or []] + [e["src"]["k"] for e in r.get("evidence") or []]
    for k in ("value", "geo", "deadline", "blocker"):
        if r.get(k): ks.append(r[k]["src"]["k"])
    return ks + list(o["prov"].values())

@pytest.mark.parametrize("how", ["csv", "manual", "forwarded"])
def test_records_not_from_sam_never_carry_an_official_label(how):
    h = acct()
    if how == "manual":
        client.post("/api/opportunities", headers=h, json={"title": "Roof job (fictional)", "agency": "Example", "naics": "238160", "location": "MD", "due_date": DUE, "value": 4500000, "set_aside": "Small Business", "scope": "Replace the roof. A bid bond is required."})
        o = client.get("/api/opportunities", headers=h).json()[0]; want = "manual"
    else:
        o = csv_import(h); want = "import"
        if how == "forwarded":
            se = D.SessionLocal(); se.get(D.Opportunity, o["id"]).source = "forwarded"; se.commit(); se.close(); o = client.get("/api/opportunities", headers=h).json()[0]; want = "email"
    assert o["origin"]["kind"] == want and not o["origin"]["official"]
    assert not set(kinds(o)) & SRC.OFFICIAL, kinds(o)
    assert o["prov"]["due_date"] == want and o["prov"]["value"] == want and o["prov"]["sam_posted_date"] == "missing"
    shown = json.dumps({k: v for k, v in o["rec"].items()}); assert "SAM.gov" not in shown, re.findall(r".{60}SAM\.gov.{30}", shown)
    assert "SAM.gov" not in json.dumps(client.get(f"/api/opportunities/{o['id']}/checklist", headers=h).json())

def test_comparisons_are_calculated_and_say_what_they_compared():
    o = sam_row(acct(), value=4_500_000); ch = o["rec"]["assess"]["checks"]
    assert o["origin"]["official"] and o["prov"]["value"] == "sam" and o["prov"]["due_date"] == "sam"
    for c in ch:
        if re.search(r"your (profile|bonding|service area|NAICS)|You list|Due in", c["text"]): assert c["src"]["k"] == "calc" and c["src"]["basis"], c
    b = o["rec"].get("blocker") or next(c for c in ch if "bonding" in c["text"].lower() and c.get("src", {}).get("k") == "calc")
    assert "SAM.gov" in b["src"]["basis"] and "profile" in b["src"]["basis"]

def test_typing_over_a_value_drops_the_official_label_and_keeps_the_old_one():
    h = acct(); o = sam_row(h, value=500_000); client.put(f"/api/opportunities/{o['id']}", headers=h, json={"value": 750000})
    o2 = client.get("/api/opportunities", headers=h).json()[0]
    assert o2["prov"]["value"] == "manual" and o2["field_sources"]["value"]["was"] == 500_000 and o2["prov"]["due_date"] == "sam"

def _notice(sol, title, due, sa="Total Small Business Set-Aside (FAR 19.5)"):
    se = D.SessionLocal(); nid = "off-" + uuid.uuid4().hex[:8]
    se.add(D.PublicNotice(notice_id=nid, group_key=f"sol:DEPT OF DEFENSE:{sol}", naics="238160", active="Yes", posted_date=T.isoformat(), data={"title": title, "agency": "DEPT OF DEFENSE", "due_date": due, "set_aside": sa, "pop_state": "MD", "sam_link": "https://sam.gov/opp/x/view"})); se.commit(); se.close()

def test_import_matching_an_official_notice_keeps_both_values_and_shows_differences():
    sol = "FICT27R" + str(uuid.uuid4().int)[:5]; official = (T + timedelta(days=32)).isoformat(); _notice(sol, "Roof Replacement Building 9 (fictional)", official)
    h = acct(); o = csv_import(h, sol=sol); mt = o["official"]
    assert mt["certain"] and [f["field"] for f in mt["discrepancies"]] == ["due_date"]
    assert o["due_date"] == DUE and o["prov"]["due_date"] == "import"                      # nothing changes by itself
    assert client.post(f"/api/opportunities/{o['id']}/official", headers=h, json={"action": "use", "fields": ["due_date"]}).json()["changed"] == ["due_date"]
    o2 = client.get("/api/opportunities", headers=h).json()[0]
    assert o2["due_date"] == official and o2["prov"]["due_date"] == "sam" and o2["prov"]["set_aside"] == "import" and o2["field_sources"]["due_date"]["was"] == DUE
    client.post(f"/api/opportunities/{o['id']}/official", headers=h, json={"action": "restore", "fields": ["due_date"]})
    o3 = client.get("/api/opportunities", headers=h).json()[0]; assert o3["due_date"] == DUE and o3["prov"]["due_date"] == "import"
    h2 = acct(); assert client.post(f"/api/opportunities/{o['id']}/official", headers=h2, json={"action": "use", "fields": ["due_date"]}).status_code == 404

def test_same_number_with_a_different_title_is_only_a_possible_match():
    sol = "FICT27R" + str(uuid.uuid4().int)[:5]; _notice(sol, "Janitorial Services Hawaii", DUE); assert csv_import(acct(), sol=sol)["official"]["certain"] is False

def test_exported_list_and_requirements_say_where_records_came_from():
    h = acct(); o = csv_import(h); t = client.get("/api/export/opportunities.csv", headers=h).text
    assert "Your file (leads.csv)" in t and "Calculated by ConstructBid" in t
    r = client.get(f"/api/opportunities/{o['id']}/requirements", headers=h).json(); r = r.get("req") or r
    assert all(i["src"]["k"] not in SRC.OFFICIAL for i in r["items"]) and "SAM.gov response date" not in json.dumps(r)

def test_no_screen_says_verified():
    for f in ("index.html", "v3.js"):
        t = open(os.path.join(os.path.dirname(m.__file__), "..", "app_ui", f)).read(); assert "'Verified'" not in t and ">Verified<" not in t

# ---------------------------------------------------------------- formatting
def _prop(h, o, text):
    r = client.post("/api/opportunities", headers=h, json={"title": o["title"], "agency": o["agency"], "naics": o["naics"], "location": o["pop_state"], "due_date": DUE, "value": 0, "set_aside": o["set_aside"], "scope": text}).json()
    se = D.SessionLocal(); x = se.get(D.Opportunity, r["id"]); x.sam_sol_number = o["sam_sol_number"]; x.sam_type = o["sam_type"]; se.commit(); se.close()
    p = client.post("/api/proposals", headers=h, json={"opportunity_id": r["id"]}).json(); return p["id"]
get = lambda h, pid: client.get(f"/api/proposals/{pid}", headers=h).json()
def put(h, pid, **k): r = client.put(f"/api/proposals/{pid}", headers=h, json={"version": get(h, pid)["version"], **k}); assert r.status_code == 200, r.text; return get(h, pid)
A = {"signer": "Dana Reyes, President", "poc": "Dana Reyes, 757-555-0142", "validity_days": "90", "approach": "remove existing roof down to deck; install TPO; final inspection w/ COR", "duration": "95", "phases": "submittals, 15 days; roofing, 70 days; closeout, 10 days"}
LINES = [{"clin": "0001", "description": "Roof replacement, complete, per the statement of work", "qty": 1, "unit": "LS", "unit_price": 1486500}, {"clin": "0002", "description": "Extra insulation", "qty": 2000, "unit": "SF", "unit_price": 6.75}]

def test_word_export_uses_the_requested_font_size_and_margins_everywhere():
    from docx import Document
    h = acct(); pid = _prop(h, ROOF_RFP, ROOF_RFP_TEXT); g = put(h, pid, answers=A, price_lines=LINES)
    for x in client.post(f"/api/proposals/{pid}/draft-all", headers=h).json()["sections"]: next(s for s in g["sections"] if s["key"] == x["key"])["body"] = x["text"]
    g = put(h, pid, sections=g["sections"]); b = client.get(f"/api/proposals/{pid}/export.docx", headers=h).content
    d = Document(io.BytesIO(b)); price = next(t for t in d.tables if t.rows[0].cells[0].text == "Item")
    assert {r.font.size.pt for row in price.rows for c in row.cells for p in c.paragraphs for r in p.runs if r.text} == {12.0}          # was 11
    assert price.rows[0].cells[4].width.inches >= 1.2 and price._tbl.xpath("./w:tr/w:trPr/w:cantSplit") and price._tbl.xpath("./w:tr/w:trPr/w:tblHeader")
    pd = PR.to_docx({**g, "sections": g["sections"]}, {**g["requirements"], "req": g["req"]}, {"name": "Source Co"}, docs=g["pack"]["rows"]); c = DF.check_docx(pd, DF.spec(g["req"]))
    assert all(r["ok"] for r in c["results"] if "margins" in r["text"].lower() or "All text" in r["text"]), c["results"]
    assert not any(p.text == "" and p.runs and "w:br" in p._p.xml for p in d.paragraphs)                                             # page breaks aren't blank paragraphs
    html = client.get(f"/api/proposals/{pid}/print", headers=h).text
    assert "table.pt{border-collapse:collapse;width:100%;margin:6px 0 12px;font-size:12pt}" in html and "save it as PDF" in html and "margin:1in" in html
    assert g["format"]["estimate"]["basis"] == "12-point Times New Roman, 1-inch margins" and g["format"]["estimate"]["limit"]["scope"] == "technical"
    assert not any("11-point" in i["text"] for x in g["readiness"]["groups"] for i in x["items"])

def test_explicit_table_exception_is_respected_and_only_when_stated():
    q = lambda t: {"items": [{"cat": "formatting", "quote": t}]}
    a = DF.spec(q("Text shall be 12-point Arial. Tables may be no smaller than 10-point font.")); assert (a["font"], a["size"], a["table_size"], a["header_size"]) == ("Arial", 12, 10, 12)
    b = DF.spec(q("Proposals shall use 12-point Times New Roman font with one-inch margins.")); assert b["table_size"] == 12 and b["margin"] == 1.0
    c = DF.spec({"items": []}); assert c["source"] == "default" and "names no font" in DF.describe(c)

def test_page_limit_uses_the_real_font_and_flags_an_overrun():
    req = G.requirement_items(ROOF_RFP, {}, None, ROOF_RFP_TEXT); sp = DF.spec(req)
    secs = [{"key": "sol_volume_i", "title": "Volume I - Technical", "origin": "solicitation", "included": True, "required": True, "body": "We remove the roof in sections and keep the building dry. " * 1200}]
    e = DF.estimate({"kind": "proposal", "sections": secs}, sp); assert e["limit"]["over"] and e["limit"]["estimate"] > 15
    small = DF.estimate({"kind": "proposal", "sections": secs}, {**sp, "size": 10}); assert small["limit"]["estimate"] < e["limit"]["estimate"]
    rd = G.readiness({"sections": secs, "kind": "proposal"}, req, {}, today=T); assert any("The limit is 15" in i["text"] for i in next(x for x in rd["groups"] if x["id"] == "consistency")["items"])

def test_finished_pdf_check_reports_substituted_fonts():
    from reportlab.pdfgen import canvas
    b = io.BytesIO(); c = canvas.Canvas(b, pagesize=(612, 792)); c.setFont("Helvetica", 9); c.drawString(72, 700, "Small text in the wrong font for this job"); c.save()
    h = acct(); pid = _prop(h, ROOF_RFP, ROOF_RFP_TEXT)
    r = client.post(f"/api/proposals/{pid}/check-file", headers=h, json={"file_data": base64.b64encode(b.getvalue()).decode(), "name": "x.pdf"}).json()
    t = " ".join(x["text"] for x in r["results"] if not x["ok"]); assert r["substituted"] and "Times New Roman is not in this file" in t and "smaller than 12-point" in t and "Not embedded" in t
    assert client.post(f"/api/proposals/{pid}/check-file", headers=h, json={"file_data": base64.b64encode(b"hello").decode()}).status_code == 415
    assert client.get("/api/documents", headers=h).json() == []                                                                    # never kept

# ---------------------------------------------------------------- package
def _pdf(t="FICTIONAL"): return base64.b64encode(b"%PDF-1.4 " + t.encode()).decode()
def _names(z): return zipfile.ZipFile(io.BytesIO(z)).namelist()

def test_package_says_included_only_when_a_file_is_really_there():
    h = acct(); pid = _prop(h, ROOF_RFP, ROOF_RFP_TEXT); g = get(h, pid); rows = {r["id"]: r for r in g["pack"]["rows"]}
    sf = next(i for i in rows if "1442" in i); bg = next(i for i in rows if "guarantee" in i)
    assert all(r["label"] == "Missing" and not r["in_package"] for r in rows.values())
    g = put(h, pid, package={sf: {"status": "signed"}, bg: {"status": "separate", "note": "By courier"}}); rows = {r["id"]: r for r in g["pack"]["rows"]}
    assert rows[sf]["label"] == "Signed, file not attached" and not rows[sf]["in_package"] and not rows[sf]["settled"]            # marked ready is not included
    assert "No copy is enclosed" in PK.provided_as(rows[sf])
    did = client.post("/api/documents", headers=h, json={"name": "SF1442 signed.pdf", "category": "bid_document", "file_type": "application/pdf", "file_data": "data:application/pdf;base64," + _pdf()}).json()["id"]
    g = put(h, pid, package={sf: {"status": "signed", "files": [did]}, bg: {"status": "separate", "note": "By courier"}}); r = next(x for x in g["pack"]["rows"] if x["id"] == sf); assert r["in_package"] and r["settled"]
    z = client.get(f"/api/proposals/{pid}/package.zip", headers=h).content; n = _names(z); Z = zipfile.ZipFile(io.BytesIO(z))
    f = next(x for x in n if "SF 1442" in x); assert Z.read(f) == base64.b64decode(_pdf())                                          # an exact copy
    man = Z.read("Read first - package contents.txt").decode(); inside, outside = man.split("NOT IN THIS PACKAGE")
    assert f in inside and "Bid guarantee" in outside and "By courier" in outside and "Acknowledgment of Amendment 0001" in outside and "WORKING DRAFT" in inside
    assert client.get(f"/api/proposals/{pid}/package.zip?final=1", headers=h).status_code == 409

def test_package_never_takes_another_companys_file_and_needs_a_reason_for_na():
    h1, h2 = acct(), acct(); did = client.post("/api/documents", headers=h2, json={"name": "Private.pdf", "file_type": "application/pdf", "file_data": _pdf("SECRET")}).json()["id"]
    pid = _prop(h1, ROOF_RFP, ROOF_RFP_TEXT); sf = next(r["id"] for r in get(h1, pid)["pack"]["rows"] if "1442" in r["id"])
    g = put(h1, pid, package={sf: {"status": "signed", "files": [did]}}); assert not next(r for r in g["pack"]["rows"] if r["id"] == sf)["files"]
    assert b"SECRET" not in client.get(f"/api/proposals/{pid}/package.zip", headers=h1).content and client.get(f"/api/proposals/{pid}/package.zip", headers=h2).status_code == 404
    g = put(h1, pid, package={sf: {"status": "na"}}); assert next(r for r in g["pack"]["rows"] if r["id"] == sf)["label"] == "Needs review"
    g = put(h1, pid, package={sf: {"status": "na", "note": "Agency said a letter offer is fine"}}); assert next(r for r in g["pack"]["rows"] if r["id"] == sf)["settled"]

def test_old_wording_that_claims_forms_are_included_is_flagged():
    h = acct(); pid = _prop(h, ROOF_RFP, ROOF_RFP_TEXT); g = get(h, pid); s = next(x for x in g["sections"] if x["key"] == "acknowledgments")
    s["body"] = "The following are included with this offer:\n- SF 1442 (Solicitation, Offer and Award, construction)\n- Acknowledgment of amendment 0001"; s["included"] = True
    g = put(h, pid, sections=g["sections"], forms=[{**f, "have": True} for f in g["forms"]]); c = [i["text"] for i in next(x for x in g["readiness"]["groups"] if x["id"] == "claims")["items"]]
    assert any("says more about SF 1442" in t for t in c) and any("Amendment 0001 than" in t for t in c)
    new = G.draft("acknowledgments", "Forms", g["req"], {}, {}, {}, {})[0]; assert "included" not in new and not PK.false_included(new, g["pack"]["rows"])

def test_volumes_can_be_separate_files_and_stages_stay_distinct():
    h = acct(); pid = _prop(h, ROOF_RFP, ROOF_RFP_TEXT); g = put(h, pid, package={"_docs": {"mode": "volumes"}})
    n = _names(client.get(f"/api/proposals/{pid}/package.zip", headers=h).content); assert sum("Volume" in x for x in n) == 3 and any("Cover letter" in x for x in n)
    st = {x["id"]: x["done"] for x in g["pack"]["stages"]}; assert list(st) == ["document", "package", "review", "ready", "submitted", "delivered"] and not any(st.values())
    client.post(f"/api/proposals/{pid}/submitted", headers=h, json={"submitted_at": T.isoformat(), "acknowledge_open": True}); st = {x["id"]: x["done"] for x in get(h, pid)["pack"]["stages"]}
    assert st["submitted"] and not st["package"] and not st["ready"] and not st["delivered"]                                                                                   # recorded, but still not described as a complete package

# ---------------------------------------------------------------- consistency, wording, past performance
def _chk(a, **k): return [c["text"] for c in CK.checks({"answers": a, "sections": [{"key": x, "title": x, "included": True, "body": k.get(x, "")} for x in ("schedule", "staffing", "technical", "cover", "past_performance")]}, G.requirement_items(ROOF_RFP, {}, None, ROOF_RFP_TEXT), {}, k.get("total"))]

def test_schedule_and_lead_time_must_agree():
    base = {"duration": "95", "phases": "submittals and mobilization, 15 days; east wing roof, 35 days; west wing roof, 35 days; closeout, 10 days", "long_lead": "TPO membrane, about 4 weeks after submittal approval"}
    t = _chk(base); assert len(t) == 1 and "starts on day 16" in t[0] and "28 days after submittal approval" in t[0] and "too late" in t[0]                                   # the reported defect
    assert _chk({**base, "lead_plan": "order early"}) == [] and _chk({**base, "phases": base["phases"].replace("15 days", "50 days"), "duration": "130"})[0].startswith("Your 130-day duration is longer than the 120")
    assert "without saying how long" in _chk({**base, "long_lead": "TPO membrane"})[0] and any("add up to 95" in x for x in _chk({**base, "duration": "100"}))
    assert any("gives a total of $10.00" in x for x in _chk({}, cover="Our total price is $10.00.", total=25.0))
    assert any("Peak crew is 50" in x for x in _chk({"crew": "50", "employees": "10"})) and any("asks for 3 projects and this section has 1" in x for x in _chk({}, past_performance="## One\n- Customer: X"))

def test_confirming_a_detail_clears_it_until_it_changes():
    h = acct(); pid = _prop(h, ROOF_RFP, ROOF_RFP_TEXT); a = {**A, "duration": "130", "phases": ""}; g = put(h, pid, answers=a); c = lambda g: next(x for x in g["readiness"]["groups"] if x["id"] == "consistency")["items"]
    i = next(x["confirm"] for x in c(g) if "130-day" in x["text"]); g = put(h, pid, acks={**g["acks"], "checked": [i]}); assert any("130-day" in x["text"] for x in c(g))      # a tick is not enough for two places that disagree
    g = put(h, pid, acks={**g["acks"], "checked": [i], "reasons": {i: "The contracting officer extended it by phone"}}); assert not any("130-day" in x["text"] for x in c(g)) and any("130-day" in x for x in g["readiness"]["carried"])
    g = put(h, pid, answers={**a, "duration": "140"}); assert any("140-day" in x["text"] for x in c(g))

def test_drafts_read_as_prose_not_repeated_we_will():
    req = G.requirement_items(ROOF_RFP, {}, None, ROOF_RFP_TEXT); t = G.draft("technical", "Technical", req, {}, {"approach": "mobilize; remove existing BUR down to deck; install TPO; final inspection w/ COR", "materials": "60-mil TPO; manufacturer to be selected from the approved list", "equipment": "rent a crane; own two hoists"}, {})[0]
    assert t.count("We will") <= 2 and "2. Remove the existing built-up roof down to the deck." in t and "4. Complete the final inspection with the COR." in t and "The manufacturer will be selected" in t and "We own two hoists." in t
    u = G.draft("understanding", "U", req, {}, {}, {}, {})[0]; assert "The Contractor shall" not in u.split("These conditions")[0] and "- Remove the existing built-up roof system" in u

def test_past_performance_is_ranked_and_confidential_records_are_never_added():
    h = acct(); mk = lambda n, **k: client.post("/api/past-performance", headers=h, json={"project_name": n, "scope": "x", **k}).json()["id"]
    a = mk("Fence repair", scope="chain link fence", end_date="2024-01"); b = mk("Library roof (fictional)", scope="TPO roof on occupied library", location="Example, MD", end_date=f"{T.year - 1}-05", contract_value=900000); c = mk("Private roof SECRETNAME", scope="TPO roof", confidential=True, end_date=f"{T.year - 1}-05")
    pid = _prop(h, ROOF_RFP, ROOF_RFP_TEXT); g = put(h, pid, price_lines=LINES); r = g["pp_rank"]; assert r[0]["id"] == b and r[-1]["id"] == a and "Same trade: roofing" in r[0]["why"][0]
    assert any("confidential" in w for w in next(x for x in r if x["id"] == c)["watch"])
    out = client.post(f"/api/proposals/{pid}/draft-all", headers=h).json()["sections"]; assert "SECRETNAME" not in json.dumps(out) and not any("past_performance" in x["key"] for x in out)

def test_draft_all_leaves_written_sections_alone():
    h = acct(); pid = _prop(h, HVAC_RFQ, HVAC_RFQ_TEXT); g = get(h, pid); g["sections"][0]["body"] = "My own letter."; g = put(h, pid, sections=g["sections"], answers=A)
    ks = [x["key"] for x in client.post(f"/api/proposals/{pid}/draft-all", headers=h).json()["sections"]]; assert g["sections"][0]["key"] not in ks and ks and get(h, pid)["sections"][1]["body"] == ""

# ---------------------------------------------------------------- setup, starting list, notifications, demo data
def test_not_mandatory_site_visit_is_never_called_mandatory():
    from app import assess as AS
    d = (T + timedelta(days=9)).strftime("%B %-d, %Y")
    f = next(getattr(AS, n) for n in dir(AS) if n.startswith("site_visit") and callable(getattr(AS, n)))
    assert f(f"A site visit will be held on {d} at 10:00 a.m.; attendance is encouraged but not mandatory.", T)[0]["mandatory"] is False
    assert f(f"A mandatory site visit will be held on {d} at 10:00 a.m.", T)[0]["mandatory"] is True

def test_unknown_and_not_applicable_answers_are_kept_and_never_become_values():
    h = acct(bonding_capacity=0); c = client.put("/api/company", headers=h, json={"profile_notes": {"bonding": "na", "certs": "unknown", "evil": "x", "zip": "made up"}}).json()
    assert c["profile_notes"] == {"bonding": "na", "certs": "unknown"} and c["bonding_capacity"] == 0 and not c["certs_confirmed"]
    assert client.put("/api/company", headers=h, json={"profile_notes": {"bonding": ""}}).json()["profile_notes"]["certs"] == "unknown"

def test_starting_list_needs_trade_place_and_size_not_just_a_code():
    from app import focus as F
    ch = lambda **k: {"assess": {"checks": [], "trade_label": k.get("t", "Direct match"), "eligibility": k.get("e", "clear")}, "geo": {"class": k.get("g", "in_area"), "state": "VA"}, "value": {"high": k.get("v", 0)}, "key": k.get("key", "review")}
    cd = {"services": ["roofing"], "regions": ["VA"], "bonding_capacity": 1e6}; d = {"stage": {"accepting": True}, "due_date": DUE}
    assert F.focus(ch(), d, cd)["tier"] == "start"
    for k, why in (({"t": "Partial match"}, "Only part"), ({"g": "unknown"}, "isn't clear"), ({"g": "adjacent"}, "neighboring"), ({"v": 5e6}, "Larger than your bonding")):
        f = F.focus(ch(**k), d, cd); assert f["tier"] == "less_certain" and any(why in x for x in f["gaps"]), (k, f)
    assert F.focus(ch(), d, {"services": [], "regions": ["VA"]})["tier"] == "less_certain" and F.focus(ch(key="weak"), d, cd)["tier"] == ""
    rows = [{"status": "new", "rec": {"focus": F.focus(ch(), d, cd)}} for _ in range(40)]; F.mark_start(rows); assert sum(1 for r in rows if r["rec"]["focus"]["pick"]) == F.START_MAX

def test_starting_list_never_changes_or_hides_a_recommendation():
    h = acct(services=[]); o = sam_row(h); r = o["rec"]; assert r["label"] and r["key"] and o["id"] in [x["id"] for x in client.get("/api/opportunities", headers=h).json()]

def test_every_notification_says_what_which_why_when_and_what_next():
    from app import notify as N
    from scripts import founder_demo as FD
    ids = FD.build("demo-local-password"); se = D.SessionLocal(); ns = se.query(D.Notification).filter(D.Notification.company_id == FD.CID).all()
    kinds_ = {n.kind for n in ns}; assert kinds_ >= {"new_match", "deadline", "questions", "site_visit", "deadline_moved", "changed", "amendment", "cancelled", "doc_expiry", "task_due"}
    for n in ns:
        assert n.title and n.body and n.detail["why"] and n.detail["when"] and n.detail["next"], (n.kind, n.detail)
        assert n.detail["contract"] or n.kind == "doc_expiry"; m_ = N.render_email(n, "Demo", FD.CID, se.get(D.Opportunity, n.opportunity_id) if n.opportunity_id else None); assert "Why it matters" in m_["html"] and "Do next" in m_["html"]
    assert not any(re.search(r"\d [ap]\.\u201d", n.body) for n in ns) and any("10:00 a.m." in n.body for n in ns)      # times aren't cut short
    tx = [n.title for n in ns if n.kind == "deadline_moved"]; assert any("extended" in t for t in tx) and any("earlier" in t for t in tx)
    assert any("Work requirement added" in n.body for n in ns if n.kind == "changed")
    after = next(n for n in ns if n.opportunity_id == ids["submitted"] and n.kind == "amendment"); assert "already in" in after.detail["next"]
    n0 = len(ns); N.scan(se, FD.CID); assert se.query(D.Notification).filter(D.Notification.company_id == FD.CID).count() == n0          # nothing repeats
    assert all(n.delivery in ("suppressed", "skipped") for n in ns) and se.query(D.PublicNotice).filter(D.PublicNotice.notice_id.like("demo%")).count() == 0; se.close()
    h = {"Authorization": "Bearer " + m.ct(FD.UID, FD.CID, 0)}; L = client.get("/api/notifications", headers=h).json(); sup = [x for x in L["items"] if x["superseded"]]
    assert sup and L["unread"] == sum(1 for x in L["items"] if not x["read"] and not x["superseded"])
    one = next(x for x in L["items"] if not x["read"] and not x["superseded"]); client.post("/api/notifications/read", headers=h, json={"ids": [one["id"]]}); assert client.get("/api/notifications", headers=h).json()["unread"] == L["unread"] - 1

def test_demo_company_is_isolated():
    from scripts import founder_demo as FD
    se = D.SessionLocal(); c = se.get(D.Company, FD.CID); assert c and not c.notify_email and not c.notify_enabled and c.digest_frequency == "off"
    assert se.query(D.Opportunity).filter(D.Opportunity.company_id == FD.CID, D.Opportunity.sam_notice_id.isnot(None)).count() == 0
    assert all("fictional" in o.title for o in se.query(D.Opportunity).filter(D.Opportunity.company_id == FD.CID)); se.close()
    h2 = acct(); assert client.get("/api/opportunities", headers=h2).json() == []
    hd = {"Authorization": "Bearer " + m.ct(FD.UID, FD.CID, 0)}; ks = {o["rec"]["key"] for o in client.get("/api/opportunities", headers=hd).json()}; assert {"strong", "blocker", "sub", "watch", "noloc"} <= ks
    os.environ.pop("FOUNDER_DEMO", None); os.environ.pop("COPY_TARGET_IS_PREVIEW", None); FD.main()                                    # refuses outside staging

def test_a_deploy_never_rebuilds_an_existing_walkthrough_company(monkeypatch):
    from scripts import founder_demo as FD
    assert FD.exists(); called = []
    monkeypatch.setattr(FD, "build", lambda *a, **k: called.append(1)); monkeypatch.setenv("COPY_TARGET_IS_PREVIEW", "1"); monkeypatch.setenv("FOUNDER_DEMO", "1")
    monkeypatch.delenv("FOUNDER_DEMO_REBUILD", raising=False); FD.main(); assert called == []
    monkeypatch.setenv("FOUNDER_DEMO_REBUILD", "1"); FD.main(); assert called == [1]

def test_the_test_clock_starts_at_noon_so_a_run_cannot_cross_midnight():
    from datetime import datetime
    from app import buckets as B
    n = datetime.now(B.ET); assert os.environ["CB_TEST_EPOCH"] and 12 <= n.hour < 23 and n.date().isoformat() == B.today_et() == date.today().isoformat()
