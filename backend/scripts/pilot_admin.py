"""Run a pilot site by hand (PILOT_MODE=1 only).

  python scripts/pilot_admin.py add "Company name" person@company.com     makes the account, prints a first password once
  python scripts/pilot_admin.py reset person@company.com                  new password, signs out every device
  python scripts/pilot_admin.py list                                      companies and what they have used
  python scripts/pilot_admin.py remove <company id> --yes                 deletes the company and everything it saved"""
import os, sys, uuid, secrets
from datetime import datetime, timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def tables(D): return [m.class_ for m in D.Base.registry.mappers]


def add(name, email):
    from app import main as M, database as D
    em = email.lower().strip(); se = D.SessionLocal()
    try:
        if "@" not in em or not name.strip(): return print("Give a company name and an email address")
        if se.query(D.User).filter(D.User.email == em).first(): return print("That email already has an account")
        pw = secrets.token_urlsafe(12); cid, uid = f"co-{uuid.uuid4().hex[:12]}", f"usr-{uuid.uuid4().hex[:12]}"
        se.add(D.Company(id=cid, name=name.strip(), plan_status="trial", trial_ends_at=datetime.utcnow() + timedelta(days=120)))
        se.add(D.User(id=uid, email=em, password_hash=M.hp(pw), name="", company_id=cid)); se.commit()
        print(f"added {cid} {name.strip()}\nfirst password for {em}: {pw}\nGive it by phone, and ask them to change it in Settings."); return cid
    finally: se.close()


def reset(email):
    from app import main as M, database as D
    se = D.SessionLocal()
    try:
        u = se.query(D.User).filter(D.User.email == email.lower().strip()).first()
        if not u: return print("No such account")
        pw = secrets.token_urlsafe(12); u.password_hash = M.hp(pw); M.end_other_sessions(u); se.commit(); print("new password:", pw)
    finally: se.close()


def listing():
    from app import database as D
    se = D.SessionLocal(); out = []
    try:
        for c in se.query(D.Company).order_by(D.Company.name).all():
            n = lambda T: se.query(T).filter(T.company_id == c.id).count()
            last = max([p.updated_at for p in se.query(D.Proposal).filter(D.Proposal.company_id == c.id).all() if getattr(p, "updated_at", None)], default=None)
            out.append((c.id, c.name, n(D.User), n(D.Opportunity), n(D.Proposal), str(last or "")[:10]))
        print("company id | name | people | opportunities | proposals | last proposal edit"); [print(" | ".join(map(str, r))) for r in out]; return out
    finally: se.close()


def remove(cid, yes=False):
    from app import database as D
    se = D.SessionLocal(); gone = {}
    try:
        c = se.query(D.Company).filter(D.Company.id == cid).first()
        if not c: return print("No such company")
        ids = {k: [r[0] for r in se.query(T.id).filter(T.company_id == cid).all()] for k, T in (("user_id", D.User), ("opportunity_id", D.Opportunity), ("proposal_id", D.Proposal))}
        plan = []
        for T in tables(D):
            cols = T.__table__.columns
            if T is D.Company: continue
            if "company_id" in cols: plan.append((T, T.company_id == cid))
            else:
                for k, v in ids.items():
                    if k in cols and v: plan.append((T, getattr(T, k).in_(v)))
        for T, w in plan: gone[T.__tablename__] = gone.get(T.__tablename__, 0) + se.query(T).filter(w).count()
        print(f"{c.name}:", ", ".join(f"{k} {v}" for k, v in sorted(gone.items()) if v) or "nothing saved")
        if not yes: return print("Nothing deleted. Add --yes to delete all of it. It can't be undone.")
        for T, w in [x for x in plan if x[0] is not D.User] + [x for x in plan if x[0] is D.User]: se.query(T).filter(w).delete(synchronize_session=False)
        se.delete(c); se.commit(); print("deleted"); return gone
    finally: se.close()


if __name__ == "__main__":
    from app import pilot
    a = sys.argv[1:]
    if not pilot.on(): sys.exit("This only runs on a pilot site (PILOT_MODE=1).")
    if a[:1] == ["add"] and len(a) == 3: add(a[1], a[2])
    elif a[:1] == ["reset"] and len(a) == 2: reset(a[1])
    elif a[:1] == ["list"]: listing()
    elif a[:1] == ["remove"] and len(a) >= 2: remove(a[1], "--yes" in a)
    else: print(__doc__)
