"""Limits that keep one visitor from hurting everyone else, and sessions that end when they should. Kept in memory: no database change.

Each part can be switched off on its own with a Railway variable (=0), so a problem in one doesn't force a full rollback:
  HARDEN_SIGNUP, HARDEN_BODY, HARDEN_SESSION, HARDEN_PASSWORD, HARDEN_HEADERS"""
import hashlib, hmac, os, re, threading, time
from fastapi import HTTPException

def on(k): return os.environ.get("HARDEN_" + k, "1") != "0"

# ---- 1. sign-ups: 5 an hour and 10 a day from one connection, 100 a day in all
_ups, _lock = {}, threading.Lock()
SIGNUP = ((3600, 5), (86400, 10)); SIGNUP_ALL = (86400, 100)
def signup(request):
    if not on("SIGNUP"): return
    from app import signin
    now = time.time(); c = signin.connection(request)
    with _lock:
        if len(_ups) > 5000:
            for k in [k for k, v in _ups.items() if now - v[-1] > 86400]: del _ups[k]
        mine = [t for t in _ups.get(c, []) if now - t < 86400]; every = [t for t in _ups.get("*", []) if now - t < 86400]
        if any(sum(now - t < w for t in mine) >= n for w, n in SIGNUP): raise HTTPException(429, "Too many new accounts from this connection. Try again later, or email support.", headers={"Retry-After": "3600"})
        if len(every) >= SIGNUP_ALL[1]: raise HTTPException(429, "New accounts are paused for a few hours. Email support and we'll set yours up.", headers={"Retry-After": "7200"})
        _ups[c] = mine + [now]; _ups["*"] = every + [now]

# ---- 2. size of what can be sent: 2 MB, or 16 MB for a document (about a 12 MB file)
SMALL, BIG = 2 << 20, 16 << 20
MAX_DOCS, MAX_DOC_CHARS = 200, 270_000_000                                                # a company's documents, about 200 MB of files
class BodyLimit:
    """Counts bytes as they arrive, whatever the headers claim, and answers 413 without reading the rest."""
    def __init__(self, app): self.app = app
    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not on("BODY") or scope["method"] in ("GET", "HEAD", "OPTIONS"): return await self.app(scope, receive, send)
        most = BIG if scope["path"] == "/api/documents" else SMALL; h = dict(scope.get("headers") or [])
        try: said = int(h.get(b"content-length") or 0)
        except ValueError: said = 0
        async def refuse():
            b = b'{"detail":"That is too large to send. Documents can be up to 12 MB."}'
            await send({"type": "http.response.start", "status": 413, "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(b)).encode()), (b"connection", b"close")]}); await send({"type": "http.response.body", "body": b})
        if said > most: return await refuse()
        parts, n = [], 0
        while True:
            m = await receive()
            if m["type"] != "http.request": return
            n += len(m.get("body") or b"")
            if n > most: return await refuse()
            parts.append(m.get("body") or b"")
            if not m.get("more_body"): break
        body, sent = b"".join(parts), False
        async def again():
            nonlocal sent
            if not sent: sent = True; return {"type": "http.request", "body": body, "more_body": False}
            return await receive()
        await self.app(scope, again, send)

def room_for_document(se, company_id, size):
    if not on("BODY"): return
    from sqlalchemy import func
    from app.database import Document
    n, used = se.query(func.count(Document.id), func.coalesce(func.sum(func.length(Document.file_data)), 0)).filter(Document.company_id == company_id).one()
    if n >= MAX_DOCS or int(used) + size > MAX_DOC_CHARS: raise HTTPException(400, "Your document space is full. Delete some documents first.")

# ---- 3. sessions: a session ends when its owner is removed, moves company or changes the password
def mark(password_hash): return hmac.new(os.environ.get("JWT_SECRET", "").encode(), (password_hash or "").encode(), hashlib.sha256).hexdigest()[:16]
def session(p):
    """p: the decoded token. Refuses it when the person no longer exists here or the password has changed since. Sessions from before
    this release carry no mark; they are still checked for a removed person, and run out by themselves within 30 days."""
    if not on("SESSION"): return
    from app.database import SessionLocal, User
    se = SessionLocal()
    try: u = se.query(User.company_id, User.password_hash).filter(User.id == p["user_id"]).first()
    finally: se.close()
    if not u or u[0] != p["company_id"]: raise HTTPException(401, "This account no longer has access")
    if p.get("pw") and not hmac.compare_digest(p["pw"], mark(u[1])): raise HTTPException(401, "Your password changed. Sign in again.")

# ---- 4. new passwords. Existing ones keep working
COMMON = set("password passw0rd qwertyuiop 1234567890 12345678910 123456789a letmein123 welcome123 iloveyou12 administrator constructbid contractor1 password12 password123 password1234 qwerty12345 abcdefghij 1q2w3e4r5t changeme123 football123 baseball123 construction".split())
def password(pw, email="", company=""):
    if not on("PASSWORD"):
        if len(pw) < 6: raise HTTPException(400, "Password must be 6+ characters")
        return
    low = pw.lower(); plain = re.sub(r"[^a-z0-9]", "", low)
    if len(pw) < 10: raise HTTPException(400, "Use at least 10 characters. Three or four unrelated words work well.")
    if len(pw.encode()) > 72: raise HTTPException(400, "Use 72 characters or fewer.")       # bcrypt ignores the rest
    if low in COMMON or len(set(low)) < 4 or plain in {re.sub(r"[^a-z0-9]", "", x.lower()) for x in (email, email.split("@")[0], company) if x}: raise HTTPException(400, "That password is too easy to guess. Choose another.")

# ---- 5. headers
HEAD = {"X-Frame-Options": "DENY", "Content-Security-Policy": "frame-ancestors 'none'", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "strict-origin-when-cross-origin"}
async def headers(request, call_next):
    r = await call_next(request)
    if on("HEADERS"):
        for k, v in HEAD.items(): r.headers.setdefault(k, v)
    return r
