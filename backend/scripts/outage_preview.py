"""Read-only: render the four recovery emails from PRODUCTION data exactly as they would be sent (text version). Sends nothing."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": sys.exit(0)
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import app.main as m
from app import email_templates as TPL
from app.database import Company, User
u = os.environ["SOURCE_DATABASE_URL"]
for p in ("postgresql://", "postgres://"):
    if u.startswith(p): u = "postgresql+psycopg://" + u[len(p):]
se = sessionmaker(bind=create_engine(u, connect_args={"options": "-c default_transaction_read_only=on"}))()
for cid in m.OUTAGE_CREDIT_COMPANIES:
    c = se.get(Company, cid); us = se.query(User).filter(User.company_id == cid).order_by(User.created_at).first()
    f = m.outage_facts(se, c, m.c2d(c)); subj, html, text = TPL.outage_credit(m.c2d(c), us.name if us else "", f)
    print(f"[PREVIEW] ===== {cid} situation={f['situation']} subject={subj!r}", flush=True)
    for line in text.split("\n"): print(f"[PREVIEW] {line}", flush=True)
se.close()
