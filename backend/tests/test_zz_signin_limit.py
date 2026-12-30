"""Password guessing is slowed down; customers are not locked out."""
import os, tempfile, time, uuid, concurrent.futures as cf
os.environ.setdefault("DATABASE_URL", "sqlite:///" + os.path.join(tempfile.mkdtemp(), "t.db"))
import pytest, jwt
from fastapi.testclient import TestClient
import app.main as m
from app import signin as S
from app.database import init_db
init_db(); PW = "right-pass-1"

@pytest.fixture(autouse=True)
def clean(): S._hits.clear(); yield; S._hits.clear()

def person():
    e = f"lim-{uuid.uuid4().hex[:8]}@example.invalid"; assert TestClient(m.app).post("/api/signup", json={"email": e, "password": PW, "name": "L", "company_name": "L"}).status_code == 200; return e
def go(e, p, ip="1.1.1.1", c=None, **h): return (c or TestClient(m.app)).post("/api/login", json={"email": e, "password": p}, headers={"X-Real-IP": ip, **h}).status_code

def test_normal_sign_in_and_a_few_mistakes():
    e = person(); assert go(e, PW) == 200; assert [go(e, "nope-nope") for _ in range(7)] == [401] * 7 and go(e, PW) == 200 and [go(e, "nope-nope") for _ in range(7)] == [401] * 7 and go(e, PW) == 200
def test_capitals_and_spaces_share_one_count():
    e = person(); [go(e, "x" * 8) for _ in range(4)]; [go(f"  {e.upper()} ", "x" * 8) for _ in range(4)]; assert go(e, PW) == 429
def test_guessing_stops_and_recovers_by_itself(monkeypatch):
    e = person(); assert [go(e, "nope-nope") for _ in range(8)] == [401] * 8
    r = TestClient(m.app).post("/api/login", json={"email": e, "password": PW}, headers={"X-Real-IP": "1.1.1.1"}); assert r.status_code == 429 and 0 < int(r.headers["retry-after"]) <= 901 and "15 minutes" in r.json()["detail"]
    assert go(e, PW, "2.2.2.2") == 200                       # the owner, elsewhere
    now = time.time(); monkeypatch.setattr(S.time, "time", lambda: now + 901); assert go(e, PW) == 200
def test_refused_tries_do_not_extend_the_wait(monkeypatch):
    e = person(); t = time.time(); [go(e, "nope-nope") for _ in range(8)]; monkeypatch.setattr(S.time, "time", lambda: t + 800); assert go(e, "nope-nope") == 429; monkeypatch.setattr(S.time, "time", lambda: t + 905); assert go(e, PW) == 200
def test_a_browser_that_signed_in_before_is_never_locked_out_by_others():
    e = person(); mine = TestClient(m.app, base_url="https://testserver"); assert go(e, PW, "9.9.9.9", mine) == 200 and mine.cookies.get("cb_known", path="/api/login")
    for i in range(40): go(e, "nope-nope", f"3.3.3.{i}")      # guesses from forty places
    [go(e, "nope-nope", "9.9.9.9") for _ in range(8)]         # and from the owner's own office
    assert go(e, PW, "5.5.5.5") == 429 and go(e, PW, "9.9.9.9", mine) == 200
    assert [go(e, "nope-nope", "9.9.9.9", mine) for _ in range(8)] == [401] * 8 and go(e, PW, "9.9.9.9", mine) == 429      # its own limit still holds
def test_guesses_spread_over_many_connections_stop_at_30():
    e = person(); assert [go(e, "nope-nope", f"4.4.{i}.1") for i in range(31)] == [401] * 30 + [429]
def test_one_connection_trying_many_accounts_stops_at_60(): assert [go(f"a{i}@example.invalid", "nope-nope", "6.6.6.6") for i in range(61)] == [401] * 60 + [429]
def test_an_office_sharing_one_connection_can_all_sign_in():
    team = [person() for _ in range(12)]
    for e in team: assert [go(e, "nope-nope", "7.7.7.7") for _ in range(3)] == [401] * 3 and go(e, PW, "7.7.7.7") == 200      # 36 mistakes, everyone gets in
def test_a_made_up_forwarded_address_does_not_help():
    e = person(); [go(e, "nope-nope", **{"X-Forwarded-For": f"8.8.8.{i}"}) for i in range(8)]; assert go(e, "nope-nope", **{"X-Forwarded-For": "8.8.9.9"}) == 429
def test_a_forged_or_borrowed_cookie_is_ignored():
    a, b = person(), person(); c = TestClient(m.app, base_url="https://testserver"); go(a, PW, c=c); [go(b, "nope-nope") for _ in range(8)]; assert go(b, PW, c=c) == 429
    f = jwt.encode({"w": S._who(b), "d": "x"}, "guess", algorithm="HS256"); assert go(b, PW, Cookie=f"cb_known={f}") == 429
def test_the_cookie_is_not_a_sign_in():
    e = person(); c = TestClient(m.app, base_url="https://testserver"); go(e, PW, c=c); t = c.cookies.get("cb_known", path="/api/login"); assert TestClient(m.app).get("/api/me", headers={"Authorization": "Bearer " + t}).status_code == 401
def test_sessions_already_open_keep_working():
    e = person(); t = TestClient(m.app).post("/api/login", json={"email": e, "password": PW}).json()["token"]; [go(e, "nope-nope") for _ in range(9)]; assert TestClient(m.app).get("/api/me", headers={"Authorization": "Bearer " + t}).status_code == 200
def test_tries_at_the_same_moment_are_all_counted():
    e = person()
    with cf.ThreadPoolExecutor(30) as x: r = list(x.map(lambda _: go(e, "nope-nope"), range(30)))
    assert r.count(401) == 8 and r.count(429) == 22
def test_an_unknown_email_answers_the_same():
    r = TestClient(m.app).post("/api/login", json={"email": "nobody@example.invalid", "password": "x" * 9}); assert (r.status_code, r.json()["detail"]) == (401, "Invalid credentials") and "set-cookie" not in r.headers
def test_the_list_of_counts_cannot_grow_without_end(monkeypatch):
    monkeypatch.setattr(S, "MAX_KEYS", 50); [go(f"z{i}@example.invalid", "nope-nope", f"10.0.0.{i}") for i in range(80)]; assert len(S._hits) <= 60
