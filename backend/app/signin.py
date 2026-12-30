"""Slows down password guessing without locking a customer out.

In any 15 minutes a sign-in is refused after:
  8 wrong passwords for one email from one internet connection,
 30 for one email from everywhere, or 60 from one connection across every email.
A browser that has signed in to that email before carries a signed cookie. It has its own limit of 8, so nobody else's
guessing, near or far, can lock the owner out of a browser they already use. A right password clears that browser's count.

Counts are kept in memory: nothing is added to the database, a restart clears them, and each running copy counts for itself
(production runs one)."""
import hashlib, os, secrets, threading, time
import jwt
from fastapi import HTTPException

WINDOW, PAIR, EMAIL, CONN, MAX_KEYS = 900, 8, 30, 60, 20000
COOKIE = "cb_known"
MESSAGE = "Too many wrong passwords. Wait 15 minutes and try again, or email support."
_hits, _lock = {}, threading.Lock()

def connection(request):
    """The visitor's address. Railway's edge sets X-Real-IP itself; X-Forwarded-For can be made up by the visitor."""
    return (request.headers.get("x-real-ip") or (request.client.host if request.client else "") or "?").strip()

def _key(): return "known-device|" + os.environ.get("JWT_SECRET", "")
def _who(email): return hashlib.sha256(email.encode()).hexdigest()[:32]

def device(request, email):
    """The id of a browser that has signed in to this email before, or None."""
    try: d = jwt.decode(request.cookies.get(COOKIE) or "", _key(), algorithms=["HS256"])
    except Exception: return None
    return d.get("d") if d.get("w") == _who(email) else None

def remember(request, response, email):
    if device(request, email): return
    token = jwt.encode({"w": _who(email), "d": secrets.token_hex(8), "exp": int(time.time()) + 180 * 86400}, _key(), algorithm="HS256")
    response.set_cookie(COOKIE, token, max_age=180 * 86400, httponly=True, samesite="lax", path="/api/login",
                        secure=request.headers.get("x-forwarded-proto", request.url.scheme) == "https")

def _limits(email, conn, dev):
    if dev: return [(("device", email, dev), PAIR)]
    return [(("pair", email, conn), PAIR), (("email", email), EMAIL), (("conn", conn), CONN)]

def start(request, email):
    """Counts this try as wrong before the password is checked, so tries sent at the same moment are all counted. Returns the
    ticket that `succeeded` takes back, or refuses with 429."""
    now = time.time(); ks = _limits(email, connection(request), device(request, email))
    with _lock:
        if len(_hits) > MAX_KEYS:
            for k in [k for k, v in _hits.items() if now - v[-1] >= WINDOW]: del _hits[k]
            for k in sorted(_hits, key=lambda k: _hits[k][-1])[:max(0, len(_hits) - MAX_KEYS)]: del _hits[k]
        for k, most in ks:
            v = [t for t in _hits.get(k, []) if now - t < WINDOW]
            if len(v) >= most: raise HTTPException(429, MESSAGE, headers={"Retry-After": str(int(WINDOW - (now - v[-most])) + 1)})
        for k, _ in ks: _hits[k] = [t for t in _hits.get(k, []) if now - t < WINDOW] + [now]
    return ks, now

def succeeded(ticket):
    ks, at = ticket
    with _lock:
        _hits.pop(ks[0][0], None)
        for k, _ in ks[1:]:
            v = _hits.get(k)
            if v and at in v: v.remove(at)
            if not v: _hits.pop(k, None)
