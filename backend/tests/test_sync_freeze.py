"""The site must keep answering while SAM.gov's file is imported and companies are matched (the same design as the production hotfix)."""
import asyncio, threading, time
import pytest
from test_sync import client, m, SYNC, SessionLocal, Opportunity, PublicNotice, Company, CompanySync, _row, _write_extract, _cid


@pytest.fixture(scope="module")
def auth():
    r = client.post("/api/signup", json={"email": "freeze@example.com", "password": "pw123456", "company_name": "Freeze Co"}); assert r.status_code == 200, r.text
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    assert client.put("/api/company", headers=h, json={"services": ["HVAC"], "certifications": ["SDVOSB"], "naics": ["238220"], "bonding_capacity": 2_000_000, "regions": ["VA"]}).status_code == 200
    return h


async def _longest_gap(job):
    """The longest time the event loop went without running anything else while job ran."""
    gap = [0.0]; stop = [False]
    async def tick():
        last = time.perf_counter()
        while not stop[0]:
            await asyncio.sleep(.01); now = time.perf_counter(); gap[0] = max(gap[0], now - last); last = now
    t = asyncio.create_task(tick()); await asyncio.sleep(.03)
    try: r = await job
    finally: stop[0] = True; await t
    return r, gap[0]


def test_matching_leaves_the_site_answering(auth, monkeypatch):
    seen = {}
    def slow(se, cd, upsert, **k): seen.update(thread=threading.current_thread().name, session=se); time.sleep(.6); return {"candidates": 0, "added": 0, "updated": 0}, []
    monkeypatch.setattr(SYNC, "match_company", slow); se = SessionLocal()
    try: r, gap = asyncio.run(_longest_gap(m.run_matching(se, trigger="test", company_ids={_cid(auth)})))
    finally: se.close()
    assert r["companies"] == 1 and gap < .35 and seen["thread"].startswith("match") and seen["session"] is not se


def test_the_whole_import_runs_off_the_loop_with_its_own_session(tmp_path, monkeypatch):
    path = _write_extract(tmp_path, [_row("fz1", "FZ-1", "HVAC Freeze Test")]); used = {}
    async def fake_download(dest, *a, **k):
        import shutil; shutil.copy(path, dest); return True, 1, {"bytes": 1, "last_modified": "fz"}
    def wrap(name, ret):
        def f(se, *a, **k): used[name] = (threading.current_thread().name, id(se)); time.sleep(.25); return ret
        return f
    monkeypatch.setattr(SYNC, "download_extract", fake_download)
    monkeypatch.setattr(SYNC, "validate_extract", wrap("validate", {"deactivate": False, "parse_errors": 0, "previous_rows": 1, "same_file": False}))
    monkeypatch.setattr(SYNC, "import_extract_file", wrap("import", {"new": 1, "updated": 0, "rows": 1, "with_description": 1})); monkeypatch.setattr(SYNC, "prune_inactive", wrap("prune", 0))
    r, gap = asyncio.run(_longest_gap(SYNC.run_extract_sync("test")))
    assert set(used) == {"validate", "import", "prune"} and all(t.startswith("sam-import") for t, _ in used.values()) and gap < .2, (used, gap)


def test_many_matches_at_once_for_one_company_add_nothing_twice(tmp_path, auth):
    cid = _cid(auth); se = SessionLocal(); SYNC.import_extract_file(se, _write_extract(tmp_path, [_row(f"dup{i}", f"DUP-{i}", f"HVAC Duplicate Check {i}") for i in range(12)])); se.close()
    async def many():
        ss = [SessionLocal() for _ in range(6)]
        try: return await asyncio.gather(*[m.run_matching(s, trigger="test", company_ids={cid}) for s in ss])
        finally: [s.close() for s in ss]
    rs = asyncio.run(many()); se = SessionLocal()
    try:
        ids = [x for (x,) in se.query(Opportunity.sam_notice_id).filter(Opportunity.company_id == cid, Opportunity.sam_notice_id.like("dup%")).all()]
        assert sorted(ids) == sorted({f"dup{i}" for i in range(12)}) and sum(r["added"] for r in rs) == 12 and not any(r["failed_companies"] for r in rs)
    finally: se.close()


def test_a_failed_match_is_recorded_and_the_next_one_works(auth, monkeypatch):
    cid = _cid(auth); real = SYNC.match_company; se = SessionLocal()
    def boom(s, cd, upsert, **k): s.query(Company).first(); raise RuntimeError("database went away")
    try:
        monkeypatch.setattr(SYNC, "match_company", boom); r = asyncio.run(m.run_matching(se, trigger="test", company_ids={cid})); assert r["failed_companies"] == 1
        se.expire_all(); assert "database went away" in (se.get(CompanySync, cid).last_error or "")
        monkeypatch.setattr(SYNC, "match_company", real); r = asyncio.run(m.run_matching(se, trigger="test", company_ids={cid})); assert r["failed_companies"] == 0 and r["companies"] == 1
    finally: se.close()


def test_a_failed_import_rolls_back_its_own_session(monkeypatch):
    def bad(se): se.add(PublicNotice(notice_id="half", naics="238220")); se.flush(); raise ValueError("stopped part way")
    with pytest.raises(ValueError): asyncio.run(SYNC.in_import_thread(bad))
    se = SessionLocal(); assert se.get(PublicNotice, "half") is None; se.close()
