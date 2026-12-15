"""Staging only: drop every table in the PREVIEW database so a fresh copy of production can be taken.

Refuses unless COPY_TARGET_IS_PREVIEW=1 and RESET_PREVIEW_DB=1 are set, and the target is not the source
(production) database. Never touches the source database.
"""
import os, sys
from sqlalchemy import MetaData, create_engine
from sqlalchemy.engine import make_url
from app.database import engine as target

def norm(u):
    if u.startswith("postgres://"): return u.replace("postgres://", "postgresql+psycopg://", 1)
    if u.startswith("postgresql://"): return u.replace("postgresql://", "postgresql+psycopg://", 1)
    return u

if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1" or os.environ.get("RESET_PREVIEW_DB") != "1":
    print("[RESET] not requested; skipping"); sys.exit(0)
src = norm(os.environ.get("SOURCE_DATABASE_URL", ""))
if not src or target is None: sys.exit("[RESET] missing database settings; refusing")
a, b = make_url(src), make_url(str(target.url))
if (a.host, a.port, a.database) == (b.host, b.port, b.database): sys.exit("[RESET] target is the source database; refusing")
md = MetaData(); md.reflect(bind=target)
names = sorted(md.tables)
md.drop_all(bind=target)
print(f"[RESET] dropped {len(names)} preview tables: {names}")
