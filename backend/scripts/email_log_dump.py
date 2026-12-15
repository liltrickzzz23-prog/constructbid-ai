"""Staging only: print recent email log rows (masked) and recent admin alerts."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": sys.exit(0)
from app.database import init_db, SessionLocal, EmailLog, AdminAlert
init_db(); se = SessionLocal()
for r in se.query(EmailLog).order_by(EmailLog.created_at.desc()).limit(10):
    print(f"[MAILLOG] {r.created_at:%H:%M:%S} {r.kind} test={r.is_test} {r.status} {r.to_masked} provider={r.provider_id} detail={r.detail!r}", flush=True)
for a in se.query(AdminAlert).order_by(AdminAlert.created_at.desc()).limit(5):
    print(f"[MAILLOG] alert {a.created_at:%H:%M:%S} {a.kind} delivered={a.delivered} {a.message[:200]!r}", flush=True)
