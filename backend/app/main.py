"""
ConstructBid AI v8 — Full SaaS with AI chat, onboarding, weekly digest.
"""
from fastapi import FastAPI,HTTPException,Request,BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse,JSONResponse
from pydantic import BaseModel
from typing import Optional
import json,os,uuid,httpx,asyncio,threading,re,base64,bcrypt,jwt,stripe,hmac,hashlib,math,collections
import re as _re
from datetime import datetime,date,timedelta
from contextlib import asynccontextmanager
from app.database import WatchedRecompete
from app.database import init_db,SessionLocal,User,Company,Opportunity,Project,SavedSearch,Document,Partner,ContentSnippet,EntityCache,OppEvent,IngestStatus,CompanySync,CompanyAccess,CompanySetting,PublicNotice,EmailLog,OutageCredit,SentItem
from app import access as ACCESS
from app import ingest as ING
from app import geo as GEO
from app import signin as SIGNIN

JWT_SECRET=os.environ.get("JWT_SECRET","constructbid-secret")
STRIPE_SECRET=os.environ.get("STRIPE_SECRET_KEY","")
STRIPE_PRICE_ID=os.environ.get("STRIPE_PRICE_ID","")
STRIPE_WEBHOOK_SECRET=os.environ.get("STRIPE_WEBHOOK_SECRET","")
TRIAL_DAYS=14
stripe.api_key=STRIPE_SECRET

def c2d(c):
    return{"id":c.id,"name":c.name,"services":c.services or[],"certifications":c.certifications or[],
    "naics":c.naics or[],"bonding_capacity":c.bonding_capacity or 0,"regions":c.regions or[],
    "sam_api_key":c.sam_api_key or"","notify_email":c.notify_email or"","notify_phone":c.notify_phone or"",
    "notify_enabled":c.notify_enabled or False,"notify_min_score":75 if c.notify_min_score is None else c.notify_min_score,"digest_frequency":c.digest_frequency or "weekly",
    "plan_status":c.plan_status or"trial","stripe_customer_id":c.stripe_customer_id or"",
    "stripe_subscription_id":c.stripe_subscription_id or"","theme":c.theme or"dark-blue","certs_confirmed":bool(getattr(c,"certs_confirmed",False)),
    "trial_ends_at":c.trial_ends_at.isoformat() if c.trial_ends_at else None,
    "work_types":getattr(c,"work_types",None) or [],"business_zip":getattr(c,"business_zip",None) or "","aggregate_bonding":getattr(c,"aggregate_bonding",None) or 0,
    "pref_min_value":getattr(c,"pref_min_value",None) or 0,"pref_max_value":getattr(c,"pref_max_value",None) or 0,"role_pref":getattr(c,"role_pref",None) or "",
    "small_business":getattr(c,"small_business",None),"verified":getattr(c,"verified",None),"uei":getattr(c,"uei",None) or "","cage_code":getattr(c,"cage_code",None) or "","website":getattr(c,"website",None) or "","max_travel_miles":getattr(c,"max_travel_miles",None) or 0,"profile_notes":getattr(c,"profile_notes",None) or {}}
NOTIFY_FROM=os.environ.get("NOTIFY_FROM","ConstructBid AI <onboarding@resend.dev>")   # notifications@constructbidai.com once the domain is verified
SUPPORT_EMAIL=os.environ.get("SUPPORT_EMAIL","")                                         # support@constructbidai.com, used as reply-to

async def _email_result(r):
    """Resend rejections used to be silent. A rejected send now raises an admin alert (recipient not included)."""
    if r is None or r.status_code<300:return
    from app import sync as SYNC
    try:detail=(r.json() or {}).get("message","")
    except Exception:detail=r.text[:200]
    print(f"[EMAIL] Resend rejected a send: HTTP {r.status_code} {SYNC.redact(detail)}")
    se=SessionLocal()
    try:await SYNC.alert(se,"email_rejected",f"An email to a customer was rejected by Resend (HTTP {r.status_code}): {detail}. Customer emails are not being delivered.")
    finally:se.close()

def geo_scope(se,cd):
    st=se.get(CompanySetting,cd.get("id")) if cd.get("id") else None
    return (st.geo_scope if st and st.geo_scope in GEO.SCOPES else None) or default_scope(cd)

def default_scope(cd):
    """Companies that list states see those states by default. (The old default added neighboring states, but the
    recommendation engine rates work in a neighboring state as outside the service area, so the label overpromised.)"""
    return "nationwide" if GEO.is_nationwide(cd) else "area"

def notice_info(se,ids):
    """Central facts for SAM notices: whether still active on SAM.gov, and place of performance."""
    ids=[i for i in ids if i]
    out={}
    for i in range(0,len(ids),500):
        for pn in se.query(PublicNotice).filter(PublicNotice.notice_id.in_(ids[i:i+500])).all():
            d=pn.data or {};out[pn.notice_id]={"active":pn.active!="No","state":d.get("pop_state") or "","country":d.get("pop_country") or "","due":d.get("due_date") or "","raw":d.get("response_deadline_raw") or ""}
    return out

def o2d(o):
    return{"id":o.id,"company_id":o.company_id,"title":o.title or"","agency":o.agency or"",
    "naics":o.naics or"","location":o.location or"","due_date":o.due_date or"","value":o.value or 0,
    "set_aside":o.set_aside or"","scope":o.scope or"","owner":getattr(o,"owner",None) or"","status":o.status or"new","source":o.source or"manual",
    "notes":o.notes or"","outcome":o.outcome or"","outcome_value":o.outcome_value or 0,
    "submitted_at":getattr(o,"submitted_at",None) or "","bid_amount":getattr(o,"bid_amount",None) or 0,"submission_ref":getattr(o,"submission_ref",None) or "","outcome_notes":getattr(o,"outcome_notes",None) or "",
    "sam_notice_id":o.sam_notice_id,"sam_sol_number":o.sam_sol_number or"",
    "sam_posted_date":o.sam_posted_date or"","sam_type":o.sam_type or"","sam_link":o.sam_link or"","poc_name":getattr(o,"poc_name","")or"","poc_email":getattr(o,"poc_email","")or"","poc_phone":getattr(o,"poc_phone","")or"",
    "sam_base_type":getattr(o,"sam_base_type",None),"sam_active":getattr(o,"sam_active",None),"sam_archive_date":getattr(o,"sam_archive_date",None),
    "response_deadline_raw":getattr(o,"response_deadline_raw",None),"pop_city":getattr(o,"pop_city",None),"pop_state":getattr(o,"pop_state",None),
    "pop_zip":getattr(o,"pop_zip",None),"pop_country":getattr(o,"pop_country",None),"psc_code":getattr(o,"psc_code",None),"resource_links":getattr(o,"resource_links",None) or [],
    "contacts":getattr(o,"contacts",None) or [],"description_status":getattr(o,"description_status",None),
    "has_description_text":bool(getattr(o,"description_text",None)),"_text":(getattr(o,"description_text",None) or "")[:4000],"versions":getattr(o,"versions",None) or [],
    "field_sources":getattr(o,"field_sources",None) or {},"superseded_by":getattr(o,"superseded_by",None),"last_changed_at":(o.last_changed_at.isoformat() if getattr(o,"last_changed_at",None) else None),
    "created_at":(o.created_at.isoformat() if o.created_at else None)}
def stage_info(o):
    k=ING.stage_key(o.get("sam_type"),o.get("title"));st=ING.STAGES[k]
    op=ING.is_open(o)
    return{"key":k,"label":st["label"],"means":st["means"],"action":st["action"],"accepting":st["accepting"],
        "open":op,"cancelled":bool(re.search(r"\bcancel+ed\b|\bcancellation\b",o.get("title") or "",re.I))}
def p2d(p):
    return{"id":p.id,"company_id":p.company_id,"name":p.name or"","client":p.client or"",
    "value":p.value or 0,"year":p.year or 0,"scope":p.scope or""}
def env(n):
    v=os.environ.get(n,"")
    if v:return v
    ep=os.path.join(os.path.dirname(__file__),"..",".env")
    if os.path.exists(ep):
        with open(ep) as f:
            for l in f:
                if l.strip().startswith(f"{n}="):return l.strip().split("=",1)[1].strip().strip('"').strip("'")
    return""
def hp(p):return bcrypt.hashpw(p.encode(),bcrypt.gensalt()).decode()
def vp(p,h):return bcrypt.checkpw(p.encode(),h.encode())
def ct(u,c,sv=0):return jwt.encode({"user_id":u,"company_id":c,"sv":int(sv or 0),"exp":datetime.utcnow()+timedelta(days=30)},JWT_SECRET,algorithm="HS256")
_SV={}   # user_id -> (session_version, checked_at); a short cache so every request doesn't need a lookup
def current_sv(uid,fresh=False):
    import time
    hit=_SV.get(uid)
    if hit and not fresh and time.time()-hit[1]<10:return hit[0]
    se=SessionLocal()
    try:
        us=se.get(User,uid);v=(us.session_version or 0) if us else -1
    finally:se.close()
    _SV[uid]=(v,time.time())
    if len(_SV)>20000:_SV.clear()
    return v
def end_other_sessions(us):
    """Every sign-in issued before now stops working (password reset or change). Returns the new version."""
    us.session_version=(us.session_version or 0)+1;_SV.pop(us.id,None);return us.session_version
def gu(r):
    a=r.headers.get("Authorization","")
    if not a.startswith("Bearer "):raise HTTPException(401,"Not logged in")
    try:p=jwt.decode(a[7:],JWT_SECRET,algorithms=["HS256"])
    except jwt.ExpiredSignatureError:raise HTTPException(401,"Session expired")
    except:raise HTTPException(401,"Invalid token")
    cur=current_sv(p["user_id"])
    if cur<0:raise HTTPException(401,"Invalid token")
    if int(p.get("sv",0))<cur:raise HTTPException(401,"Your password was changed. Sign in again.")
    return{"user_id":p["user_id"],"company_id":p["company_id"]}
def check_sub(c):
    """Active access: paid plan, unexpired trial, or admin-granted complimentary access."""
    return ACCESS.has_access(c)
def require_sub(request):
    u=gu(request);se=SessionLocal()
    try:
        c=se.query(Company).filter(Company.id==u["company_id"]).first()
        if not c or not check_sub(c):raise HTTPException(402,ACCESS.TRIAL_ENDED_MSG)
    finally:se.close()
def plan_info(c):
    if not c:return{"plan_status":"trial"}
    s=c.plan_status or"trial";i={"plan_status":s}
    if s=="trial" and c.trial_ends_at:
        secs=(c.trial_ends_at-datetime.utcnow()).total_seconds()
        dl=math.ceil(secs/86400) if secs>0 else 0          # a trial started today shows its full 14 days, never 13
        i["trial_days_left"]=dl;i["trial_ends_at"]=c.trial_ends_at.replace(microsecond=0).isoformat()+"Z"
        if secs<0:i["plan_status"]="expired"
    elif s=="active":i["trial_days_left"]=None
    st=ACCESS.access_state(c);i["access"]=st
    if st["reason"]=="complimentary":i["plan_status"]="complimentary";i["trial_days_left"]=None
    return i

# Customer emails: every one goes through the gateway (app/email_out.py), controlled by CUSTOMER_EMAIL_MODE (default off)
from app import email_out as EMAIL, email_templates as TPL, fit as FIT

HANDLED=("sent","delivered","suppressed_off","suppressed_not_test_address")   # emailed, or deliberately held back by the email switch
NOTIFY_DAILY_CAP=int(os.environ.get("NOTIFY_DAILY_CAP","2"))                    # new-match alerts per company per day; the rest wait for the digest

def _ref(o):return str(o.get("sam_notice_id") or o.get("id") or "")

def _unsent(company_id,kind,opps):
    """Drop opportunities this company was already sent in this kind of email."""
    refs=[_ref(o) for o in opps if _ref(o)]
    if not refs or not company_id:return opps
    se=SessionLocal()
    try:done={r for (r,) in se.query(SentItem.ref).filter(SentItem.company_id==company_id,SentItem.kind==kind,SentItem.ref.in_(refs)).all()}
    finally:se.close()
    return [o for o in opps if _ref(o) not in done]

def _record_sent(company_id,kind,opps,status):
    if status not in HANDLED or not company_id:return
    se=SessionLocal()
    try:
        for o in opps:
            r=_ref(o)
            if r and not se.get(SentItem,(company_id,kind,r)):se.add(SentItem(company_id=company_id,kind=kind,ref=r))
        se.commit()
    except Exception:se.rollback()
    finally:se.close()

def _alerts_today(company_id):
    se=SessionLocal()
    try:return se.query(EmailLog).filter(EmailLog.company_id==company_id,EmailLog.kind=="notification",EmailLog.status.in_(HANDLED),
        EmailLog.created_at>=datetime.combine(date.today(),datetime.min.time()),(EmailLog.is_test==False)|(EmailLog.is_test.is_(None))).count()
    finally:se.close()

async def send_notif(company,opps,test_to=None,self_test=False):
    opps=FIT.email_order(opps or [],company)          # never email opportunities the company isn't eligible for, or closed ones
    real=not(test_to or self_test);cid0=company.get("id")
    if real:
        opps=_unsent(cid0,"notification",opps)          # each opportunity is alerted at most once
        if opps and _alerts_today(cid0)>=NOTIFY_DAILY_CAP:return "capped"   # the rest go out in the next digest
    if not opps or not (test_to or self_test or company.get("notify_enabled")):return None
    cid_=company.get("id");subj,html,txt=TPL.notification(company,opps,unsubscribe_url=EMAIL.unsubscribe_url(cid_,"notification"),test_preview=bool(test_to or self_test))
    st=await EMAIL.send_customer("notification",test_to or company.get("notify_email",""),subj,html,txt,cid_,test=bool(test_to),is_test=self_test,headers=EMAIL.unsub_headers(cid_,"notification"))
    if real:_record_sent(cid_,"notification",opps[:10],st)    # only the cards actually in the email; the rest stay eligible for the digest
    return st

async def send_opportunity_digest(company,opps_list,period_label,test_to=None,test_preview=False):
    opps_list=FIT.email_order(opps_list or [],company);real=not(test_to or test_preview)
    if real:opps_list=_unsent(company.get("id"),"digest",opps_list)   # nothing appears in two digests
    if not opps_list:return None
    cid_=company.get("id");subj,html,txt=TPL.digest(company,opps_list,period_label,unsubscribe_url=EMAIL.unsubscribe_url(cid_,"digest"),test_preview=test_preview)
    st=await EMAIL.send_customer("digest",test_to or company.get("notify_email",""),subj,html,txt,cid_,test=bool(test_to),headers=EMAIL.unsub_headers(cid_,"digest"))
    if real:_record_sent(cid_,"digest",opps_list[:15],st)
    return st

async def send_billing(company_id,kind,ref,amt=None,until=None):
    """Transactional billing email to the company's billing contact, once per subscription (or per invoice for failures).
    Goes through the customer email switch like every other customer email."""
    se=SessionLocal()
    try:
        co=se.get(Company,company_id)
        if not co or not ref or se.get(SentItem,(company_id,kind,str(ref))):return None
        u=se.query(User).filter(User.company_id==company_id).order_by(User.created_at.asc() if hasattr(User,"created_at") else User.id).first()
        to=(co.notify_email or (u.email if u else "") or "").strip();name=co.name
    finally:se.close()
    if not to:return None
    if kind=="billing_started":subj,html,txt=TPL.subscription_started(name,amt,company_id)
    elif kind=="billing_cancelled":subj,html,txt=TPL.subscription_cancelled(name,until,company_id)
    else:subj,html,txt=TPL.payment_failed(name,company_id)
    st=await EMAIL.send_customer(kind,to,subj,html,txt,company_id)
    _record_sent(company_id,kind,[{"id":str(ref)}],st)
    return st

async def send_onboarding(company_name,user_name,to,company_id=None,test=False):
    subj,html,txt=TPL.onboarding(company_name,user_name,company_id)
    return await EMAIL.send_customer("onboarding",to,subj,html,txt,company_id,test=test)

def weekly_stats(se,cid,cd):
    """Real numbers only, from the company's own opportunities."""
    today=date.today().isoformat();soon=(date.today()+timedelta(days=14)).isoformat();week=datetime.utcnow()-timedelta(days=7)
    cs_=se.get(CompanySync,cid);since=max(week,cs_.last_backfill_at) if cs_ and cs_.last_backfill_at else week
    st={"new_this_week":0,"strong_open":0,"due_14":0,"pursuing":0,"submitted":0,"pipeline_value":0.0,"upcoming":[]}
    for o in se.query(Opportunity).filter(Opportunity.company_id==cid).all():
        d=o2d(o);open_=bool(o.due_date) and o.due_date>=today;stt=(o.status or "new").lower()
        if o.created_at and o.created_at>=since:st["new_this_week"]+=1
        if stt=="pursuing":st["pursuing"]+=1
        if stt=="submitted":st["submitted"]+=1
        if stt in("pursuing","submitted") and (o.value or 0)>0:st["pipeline_value"]+=float(o.value)
        if open_ and stt not in("passed","lost","won","archived"):
            d.update(score(d,cd));practical=FIT.assess(d,cd)["practical"]    # same rule as the dashboard's "strong, practical fit"
            if practical:st["strong_open"]+=1
            if o.due_date<=soon and (practical or stt in("pursuing","submitted")):
                st["due_14"]+=1;st["upcoming"].append(d)
    st["upcoming"].sort(key=lambda x:x.get("due_date") or "")
    return st

async def send_weekly_report(se,comp,cd,test_to=None):
    subj,html,txt=TPL.weekly(cd,weekly_stats(se,comp.id,cd),unsubscribe_url=EMAIL.unsubscribe_url(comp.id,"weekly"),test_preview=bool(test_to))
    return await EMAIL.send_customer("weekly",test_to or cd.get("notify_email",""),subj,html,txt,comp.id,test=bool(test_to),headers=EMAIL.unsub_headers(comp.id,"weekly"))

def _emailed_since(se,cid,kind,since):
    """Whether this kind of email was already handled (sent or deliberately suppressed) for the company, so restarts never resend."""
    return se.query(EmailLog).filter(EmailLog.company_id==cid,EmailLog.kind==kind,EmailLog.created_at>=since,
        EmailLog.status.in_(["sent","delivered","suppressed_off","suppressed_not_test_address"]),
        (EmailLog.is_test==False)|(EmailLog.is_test.is_(None))).first() is not None   # test sends never hold back real ones

# Scoring
# Cemetery work keywords only count for companies whose services mention cemetery work.
GENERIC_KW={"construction","renovation","renovate","remodel","repair","repairs","replace","replacement","install","installation","upgrade","upgrades","improve","improvements","maintenance","facilities","facility","expansion","services","service","general","building","buildings","project","work","support","operations","design-build","design build","contractor","construct","site"}
CEMETERY_KW=["cemetery","columbarium","gravesite","burial","headstone","memorial","interment"]
SK=["construction","renovation","remodel","expansion","demolition","design-build","design build","facilities","maintenance","grounds","landscaping","mowing","irrigation","hvac","plumbing","mechanical","electrical","roofing","painting","concrete","masonry","site prep","excavation","grading","paving","drainage","fencing","restoration","historic","rehabilitation","lease","leasing","repair","replace","install","upgrade","improve"]
# Bordering states (50 states + DC). Used to give partial location credit.
STATE_ADJ=GEO.STATE_ADJ  # same table the geographic filter uses
NATIONWIDE_REGIONS={"USA","US","UNITED STATES","NATIONWIDE","ALL","ALL STATES","CONUS"}
def score(o,c):
    s=0;re=[];fl=[]
    cn=c.get("naics",[]);cc=[x.upper() for x in c.get("certifications",[])];cr=c.get("regions",[])
    cs=[x.lower() for x in c.get("services",[])];cb=c.get("bonding_capacity",0)
    on=o.get("naics","")or"";osa=o.get("set_aside","")or"";ol=o.get("location","")or""
    ov=o.get("value",0)or 0;od=o.get("due_date","")or""
    ot=((o.get("title","")or"")+" "+(o.get("scope","")or"")).lower()
    if on in cn:s+=35;re.append(f"✓ NAICS {on} — exact match")
    elif on[:4] and any(n[:4]==on[:4] for n in cn):s+=25;re.append(f"◐ NAICS {on} — related")
    elif on[:3] and any(n[:3]==on[:3] for n in cn):s+=15;re.append(f"○ NAICS {on} — same group")
    else:re.append(f"✗ NAICS {on} — outside capabilities")
    sa=osa.upper().strip();hsd=any("SDVOSB" in x for x in cc)
    if not sa or sa in("FULL & OPEN","FULL AND OPEN","NONE","N/A"):s+=15;re.append("○ Full & open")
    elif "SDVOSB" in sa:
        if hsd:s+=25;re.append("✓ SDVOSB matches")
        else:re.append("✗ SDVOSB required");fl.append("disq")
    elif "SMALL" in sa or "SBA" in sa:s+=20;re.append("✓ Small business")
    elif "8(A)" in sa or "8A" in sa:
        if any("8(A)" in x or "8A" in x for x in cc):s+=25
        else:fl.append("disq")
    elif "HUBZONE" in sa:
        if any("HUBZONE" in x for x in cc):s+=25
        else:fl.append("disq")
    elif "VOSB" in sa:
        if hsd:s+=25
        else:fl.append("disq")
    else:s+=10
    dk={w.lower().strip(",.;:()") for sv in cs for w in _re.split(r"[\s/]+",sv) if len(w)>3}
    does_cem=any(k in " ".join(cs) for k in CEMETERY_KW)
    ak=dk|(set(CEMETERY_KW) if does_cem else set())   # only words from the company's own services: never claim a trade it didn't list
    # Whole-word matches only; generic words alone don't show a specialized fit.
    hit=[k for k in ak if _re.search(r"(?<![a-z])"+_re.escape(k)+r"(?![a-z])",ot)]
    mk=[k for k in hit if k not in GENERIC_KW];generic_hits=[k for k in hit if k in GENERIC_KW]
    hs=[k for k in["cemetery","columbarium","gravesite","burial","memorial"] if k in ot] if does_cem else []
    if hs:kw=min(20,12+len(mk)*2);re.append(f"✓ Strong: {', '.join(hs[:3])}")
    elif len(mk)>=4:kw=min(20,len(mk)*3);re.append(f"✓ Good: {', '.join(list(mk)[:5])}")
    elif len(mk)>=2:kw=min(14,len(mk)*4);re.append(f"◐ Partial: {', '.join(list(mk)[:4])}")
    elif len(mk)==1:kw=5;re.append(f"○ Weak: {mk[0]}")
    elif generic_hits:kw=2;re.append(f"○ Only general terms: {', '.join(sorted(generic_hits)[:4])}")
    elif on in cn:kw=8;re.append("○ NAICS relevant")
    else:kw=0;re.append("✗ No keywords match")
    s+=kw
    ol=ol.strip().upper();cr=[str(r).strip().upper() for r in cr]
    nationwide=any(r in NATIONWIDE_REGIONS for r in cr)
    if not ol:s+=6
    elif ol in cr:s+=10;re.append(f"✓ In {ol}")
    elif nationwide:s+=10;re.append(f"✓ Nationwide service area ({ol})")
    elif any(ol in STATE_ADJ.get(r,[]) for r in cr):s+=5;re.append(f"◐ {ol} adjacent")
    else:s+=1;re.append(f"△ {ol} outside")
    if ov<=0:s+=4
    elif ov<=cb*.5:s+=5
    elif ov<=cb:s+=4
    elif ov<=cb*1.5:s+=2
    else:re.append(f"✗ ${ov/1e6:.1f}M exceeds bonding")
    try:
        if od:
            dl=(datetime.strptime(od,"%Y-%m-%d").date()-date.today()).days
            if dl<0:fl.append("expired")
            elif dl>30:s+=5
            elif dl>14:s+=3
            elif dl>3:s+=1
        else:s+=3
    except:s+=3
    s=min(100,s)
    if "disq" in fl:s=min(s,35);re.insert(0,"⚠ DISQUALIFIED")
    if "expired" in fl:s=min(s,25);re.insert(0,"⚠ EXPIRED")
    rc="PASS" if("disq" in fl or "expired" in fl) else "PURSUE" if s>=75 else "REVIEW" if s>=55 else "PASS"
    return{"score":s,"recommendation":rc,"reasons":re}

# SAM
SAM_URL="https://api.sam.gov/prod/opportunities/v2/search"
SA_MAP={"SBA":"Small Business","SBP":"Small Business","8A":"8(a)","8AN":"8(a)","HZC":"HUBZone","HZS":"HUBZone","SDVOSBC":"SDVOSB","SDVOSBS":"SDVOSB","VOSBC":"VOSB","VOSBS":"VOSB","":"Full & Open",None:"Full & Open"}
SAM_PTYPES="p,o,k,r,s,a"   # presolicitation, solicitation, combined, sources sought, special notice, award
class SamKeyError(Exception):pass

async def fetch_sam(company,days=30,status=None):
    """Search SAM.gov for the company's NAICS codes. Returns parsed notices (see app/ingest.py).
    Raises SamKeyError when SAM.gov rejects the key, so callers can tell the user instead of failing silently."""
    status=status if status is not None else {}
    ak=company.get("sam_api_key","")
    if not ak:status["error"]="No SAM.gov API key saved";return[]
    pf=(date.today()-timedelta(days=days)).strftime("%m/%d/%Y");pt=date.today().strftime("%m/%d/%Y")
    nc=[n for n in company.get("naics",[]) if re.fullmatch(r"\d{2,6}",str(n).strip())];pp=["8122","2362","5617","2382","5612","2379","2389"]
    pri=[n for n in nc if any(n.startswith(p) for p in pp)];oth=[n for n in nc if n not in pri]
    codes=(pri+oth)[:8];opps=[];seen=set();calls=0;errors=[]
    async with httpx.AsyncClient(timeout=30) as cl:
        for naics in codes:
            offset=0
            while True:
                if calls>0:await asyncio.sleep(1.5)
                try:r=await cl.get(SAM_URL,params={"api_key":ak,"limit":1000,"offset":offset,"postedFrom":pf,"postedTo":pt,"ncode":naics,"ptype":SAM_PTYPES})
                except Exception as e:errors.append(f"{naics}: {str(e)[:80]}");break
                calls+=1
                if r.status_code in(401,403):
                    status["error"]="SAM.gov rejected the API key (it may have expired; keys expire every 90 days)";raise SamKeyError(status["error"])
                if r.status_code==429:status["error"]="SAM.gov daily request limit reached";status["partial"]=True;return opps
                if r.status_code!=200:errors.append(f"{naics}: HTTP {r.status_code}");break
                d=r.json();batch=d.get("opportunitiesData",[]) or []
                for x in batch:
                    nid=x.get("noticeId","")
                    if not nid or nid in seen:continue
                    seen.add(nid);opps.append(ING.parse_notice(x,company["id"],naics))
                total=d.get("totalRecords") or 0;offset+=len(batch)
                if not batch or offset>=total or offset>=3000:break
    status["calls"]=calls;status["errors"]=errors;status["fetched"]=len(opps)
    return opps

def _event(se,cid,oid,kind,detail=None):
    se.add(OppEvent(id=uuid.uuid4().hex[:16],company_id=cid,opportunity_id=oid,kind=kind,detail=detail or {}))

def upsert_notices(se,cd,notices,min_score=40,event_kind="discovered"):
    """Insert new procurements and fold new notice versions into existing rows. Returns (added, updated, to_notify)."""
    rows=se.query(Opportunity).filter(Opportunity.company_id==cd["id"]).all()
    known_nids=set();groups={};current={}
    for r in rows:
        if r.sam_notice_id:known_nids.add(r.sam_notice_id)
        if r.sam_notice_id and not r.superseded_by:current.setdefault(r.sam_notice_id,[]).append(r)   # duplicates sharing a notice id all get corrections
        for v in (r.versions or []):
            if v.get("sam_notice_id"):known_nids.add(v["sam_notice_id"])
        if not r.superseded_by:groups.setdefault(ING.group_key(o2d(r)|{"sam_sol_number":r.sam_sol_number}),[]).append(r)
    added=0;updated=0;nfy=[]
    # oldest first, so a presolicitation is applied before the solicitation that follows it
    for n in sorted(notices,key=lambda x:x.get("sam_posted_date") or ""):
        holders=current.get(n["sam_notice_id"])
        if holders:
            # The row's current notice, edited in place on SAM.gov: copy SAM.gov's changed fields (never blanking data,
            # never touching status, notes or outcome). Unchanged notices are left alone.
            for cur in holders:
                old_due=cur.due_date or "";changed=False
                for k in ING.UPDATABLE:
                    v=n.get(k)
                    if v in (None,"",[],{}):continue
                    if getattr(cur,k,None)!=v:setattr(cur,k,v);changed=True
                if n.get("description_text") and cur.description_text!=n["description_text"]:cur.description_text=n["description_text"];cur.description_status="fetched";changed=True
                if changed:
                    cur.last_changed_at=datetime.utcnow();updated+=1
                    if (cur.due_date or "")!=old_due:_event(se,cd["id"],cur.id,"deadline_changed",{"from":old_due,"to":cur.due_date,"notice_id":n["sam_notice_id"]})
            continue
        if n["sam_notice_id"] in known_nids:continue   # an older version already folded into a procurement
        known_nids.add(n["sam_notice_id"])
        g=ING.group_key(n);row=None
        for r in reversed(groups.get(g,[])):
            # Same number is not enough: the office must match and the titles agree, or the notices stay separate.
            if g.startswith("nid:") or ING.same_procurement({"agency":r.agency,"title":r.title},n):row=r;break
        if row is not None:
            ch=ING.apply_new_version(row,n);updated+=1
            if n.get("description_text"):row.description_text=n["description_text"];row.description_status="fetched"   # full text already came with the notice
            if "stage" in ch:_event(se,cd["id"],row.id,"stage_changed",{"from":ch["stage"][0],"to":ch["stage"][1],"notice_id":n["sam_notice_id"]})
            if "deadline" in ch:_event(se,cd["id"],row.id,"deadline_changed",{"from":ch["deadline"][0],"to":ch["deadline"][1],"notice_id":n["sam_notice_id"]})
            if ch.get("updated"):_event(se,cd["id"],row.id,"updated",{"type":n.get("sam_type"),"notice_id":n["sam_notice_id"],"title":n.get("title")})
            continue
        if ING.stage_key(n.get("sam_type"))=="award":continue   # awards only update procurements we already track
        if ING.is_past(n) or (n.get("sam_active") or "").lower()=="no":continue   # closed: never a new discovery or alert
        sc=score(n,cd)
        if sc["score"]<min_score and not n.get("_trade_match"):continue
        if n.get("description_text"):n["description_status"]="fetched"
        elif str(n.get("scope","")).startswith("http"):n["description_status"]="pending"
        elif n.get("scope"):n["description_status"]="fetched";n["description_text"]=n["scope"]
        else:n["description_status"]="unavailable"
        row=Opportunity(**{k:v for k,v in n.items() if not k.startswith("_") and hasattr(Opportunity,k)});se.add(row);groups.setdefault(g,[]).append(row);added+=1
        _event(se,cd["id"],row.id,event_kind,{"score":sc["score"],"type":n.get("sam_type")})
        nfy.append({**n,**sc})
    return added,updated,nfy

async def pregenerate_intel(se,cd,limit=5,min_score=75):
    """Analyze the best unanalyzed open matches ahead of time so the detail panel opens with intelligence ready."""
    from app import intel as _I
    from app.database import CompanyAnalysis as _CA
    # Selective: only the company's best deterministic matches get paid analysis, a few a day, and never the last
    # part of the monthly budget (kept for contractors who open a notice themselves). The public reading of a notice
    # is shared by every company and reused until the notice changes, so it is paid for once.
    from sqlalchemy import func as _f
    start=datetime.utcnow().replace(day=1,hour=0,minute=0,second=0,microsecond=0)
    spent=se.query(_f.coalesce(_f.sum(_I.AIUsage.cost_usd),0)).filter(_I.AIUsage.created_at>=start).scalar() or 0
    if spent>=_I.MONTHLY_BUDGET*float(os.environ.get("AI_PREGEN_BUDGET_SHARE","0.7")):return 0
    per_day=int(os.environ.get("AI_PREGEN_PER_DAY","5"))
    today_n=se.query(_I.AIUsage).filter(_I.AIUsage.company_id==cd["id"],_I.AIUsage.kind=="company_analysis",_I.AIUsage.created_at>=datetime.utcnow()-timedelta(days=1)).count()
    limit=max(0,min(limit,per_day-today_n))
    if not limit:return 0
    done={c.opportunity_id for c in se.query(_CA).filter(_CA.company_id==cd["id"]).all()}
    cands=[]
    for o in se.query(Opportunity).filter(Opportunity.company_id==cd["id"],Opportunity.superseded_by.is_(None),Opportunity.status=="new").all():
        if o.id in done:continue
        d=o2d(o);sc=score(d,cd)
        if ING.is_open(d) is False and ING.stage_key(d.get("sam_type"))!="presolicitation":continue
        try:rec=rec_for({**d,"stage":stage_info(d)},cd,text=o.description_text or "")
        except Exception:continue
        if rec["key"]=="strong" or (rec["key"]=="review" and (rec.get("geo") or {}).get("class") in("in_area","adjacent")):
            cands.append((REC.sort_key({"rec":rec,"due_date":d.get("due_date")}),o,sc))
    n=0
    for _,o,sc in sorted(cands,key=lambda x:x[0])[:limit]:
        try:
            pub=await _I.ensure_public_analysis(se,o,cd.get("sam_api_key") or os.environ.get("SAM_PLATFORM_API_KEY",""))
            if pub.status in("done","partial"):await _I.ensure_company_analysis(se,cd,o,pub,sc)
            se.commit();n+=1
        except _I.BudgetExceeded as e:se.rollback();print(f"[AI] {e}");break
        except Exception as e:se.rollback();print(f"[AI] {o.id}: {str(e)[:120]}")
    return n

def record_ingest(se,cid,ok,status):
    st=se.query(IngestStatus).filter(IngestStatus.company_id==cid).first()
    if not st:st=IngestStatus(company_id=cid);se.add(st)
    st.last_attempt_at=datetime.utcnow()
    if ok:st.last_success_at=datetime.utcnow();st.last_error=None
    else:st.last_error=(status.get("error") or "Unknown error")[:300]
    st.last_counts={k:status.get(k) for k in("fetched","added","updated","calls","partial")}

# Auto-refresh + weekly digest
ARH=6;ars={"last_run":None,"next_run":None,"last_result":None,"running":False}
digest_tracker={}

async def ar_loop():
    """Every ARH hours: refresh the central copy of SAM.gov's daily extract (once a day), match it to every
    company, pre-generate public summaries, and run the watchdog. Companies never need their own SAM.gov key."""
    from app import sync as SYNC
    await asyncio.sleep(10)
    while True:
        se=SessionLocal();lock=SYNC.job_lock("scheduled-loop")
        try:
            if not lock.acquire():                       # another instance (e.g. an overlapping deploy) is already running it
                print("[SYNC] another instance holds the scheduled-job lock; skipping this round");se.close();await asyncio.sleep(ARH*3600);continue
            ars["running"]=True;ars["last_run"]=datetime.utcnow().isoformat()
            h=SYNC.health(se)
            if h["hours_since_success"] is None or h["hours_since_success"]>=20:
                se.close();await SYNC.run_extract_sync("scheduled");se=SessionLocal()
            await run_matching(se,trigger="scheduled")
            try:                                          # weekly: SAM.gov's archived notices, for history only (never matched or emailed)
                from app import archive as ARCH
                go,days=ARCH.due(se)
                if go:print("[ARCHIVE]",await ARCH.run(se,days))
            except Exception as e:print(f"[ARCHIVE] {SYNC.redact(e)}")
            try:                                          # Washington, DC open data: off unless DC_SOURCE=1; its failure never touches SAM.gov data
                from app import dcsource as DCS
                if DCS.due(se):print("[DC]",await SYNC.in_import_thread(DCS.run))
            except Exception as e:print(f"[DC] {SYNC.redact(e)}")
            for comp in se.query(Company).all():
                cd=c2d(comp)
                if cd.get("naics") and check_sub(comp):
                    await pregenerate_intel(se,cd,limit=int(os.environ.get("AI_PREGEN_PER_RUN","0")))
                try:await maybe_send_digest(se,comp,cd)
                except Exception as e:print(f"[DIGEST] {comp.id}: {SYNC.redact(e)}")
                try:await maybe_send_weekly_report(se,comp,cd)
                except Exception as e:print(f"[WEEKLY] {comp.id}: {SYNC.redact(e)}")
            await SYNC.watchdog(se)
            ars["last_result"]="ok"
        except Exception as e:
            se.rollback();ars["last_result"]=SYNC.redact(str(e))[:100];print(f"[SYNC] loop error: {SYNC.redact(e)}")
            try:await SYNC.alert(se,"loop_error",f"Scheduled sync loop error: {e}")
            except Exception:pass
        finally:
            ars["running"]=False;lock.release();se.close()
        ars["next_run"]=(datetime.utcnow()+timedelta(hours=ARH)).isoformat()
        await asyncio.sleep(ARH*3600)

async def run_matching(se,trigger="scheduled",company_ids=None):
    """Match the central SAM.gov data to each company that has active access.
    - Without access (trial ended, cancelled): no new matches or notifications; matching is marked paused.
    - First match ever, or first match after access returns: a silent backfill of currently active, relevant
      notices (no notifications), so the dashboard fills immediately without a flood of emails.
    - Otherwise: only notices that changed since the last match, with normal notifications."""
    from app import sync as SYNC
    run=SYNC.start_run(se,"match",trigger);totals={"companies":0,"added":0,"updated":0,"backfilled_companies":0,"paused_companies":0,"failed_companies":0}
    try:
        for comp in se.query(Company).all():
            if company_ids and comp.id not in company_ids:continue
            cd=c2d(comp)
            cs=se.get(CompanySync,comp.id)
            if not cs:cs=CompanySync(company_id=comp.id,last_counts={});se.add(cs)
            if not check_sub(comp):
                if not cs.paused_since:cs.paused_since=datetime.utcnow()
                se.commit();totals["paused_companies"]+=1;continue
            if not cd.get("naics"):se.commit();continue
            backfill=not cs.first_matched_at or bool(cs.paused_since)
            since=None if backfill else (cs.last_success_at-timedelta(hours=2) if cs.last_success_at else None)
            cs.last_attempt_at=datetime.utcnow();se.commit()          # hold no connection while the worker thread matches
            try:
                c,nfy=await SYNC.match_off_loop(cd["id"],lambda s,cd=cd,since=since,backfill=backfill:SYNC.match_company(s,cd,upsert_notices,since=since,recovery=backfill))      # off the event loop: other people's pages keep loading
            except Exception as e:
                se.rollback();cs=se.get(CompanySync,comp.id)
                if cs:cs.last_error=SYNC.redact(str(e));se.commit()
                totals["failed_companies"]+=1;print(f"[SYNC] match failed for {comp.id}: {SYNC.redact(e)}");continue
            now=datetime.utcnow()
            c.update(backfill=backfill,trigger=trigger)
            try:
                from app import dcsource as DCS
                if DCS.on():c["dc_added"]=(await SYNC.match_off_loop(cd["id"],lambda s,cd=cd:DCS.match(s,cd)))["added"]
            except Exception as e:print(f"[DC] match failed for {cd['id']}: {SYNC.redact(e)}")
            if not cs.first_matched_at:cs.first_matched_at=now
            if backfill:se.flush();cs.last_backfill_at=datetime.utcnow()
            cs.paused_since=None;cs.last_success_at=now;cs.last_error=None;cs.last_counts=c
            record_ingest(se,comp.id,True,c);se.commit()
            nm=cd.get("notify_min_score",75);sc_=geo_scope(se,cd)
            nfy=[x for x in nfy if _rec_ok(x,cd,nm) and GEO.visible(sc_ if sc_!="outside" else default_scope(cd),GEO.geo_class(x.get("pop_state") or x.get("location"),cd,x.get("pop_country","")))]
            if nfy and background_jobs_enabled():await send_notif(cd,nfy)
            totals["companies"]+=1;totals["added"]+=c["added"];totals["updated"]+=c["updated"];totals["backfilled_companies"]+=1 if backfill else 0
        if totals["failed_companies"]:
            await SYNC.alert(se,"match_partial",f"Matching failed for {totals['failed_companies']} companies; see admin health.")
        SYNC.finish_run(se,run,True,totals,new_count_key="added")
    except Exception as e:
        se.rollback();SYNC.finish_run(se,run,False,totals,SYNC.classify(e) or "other",str(e))
        await SYNC.alert(se,"match_failed",f"Matching failed: {e}")
    return totals

def _rec_ok(o,cd,min_score):
    """Alerts and digests use the same recommendation as the dashboard: strong fits, plus worth-reviewing ones
    when the company lowered its alert threshold below 75."""
    o=dict(o);o.setdefault("stage",stage_info(o))
    k=rec_for(o,cd)["key"]
    return k=="strong" or (k=="review" and (min_score or 75)<75)

async def match_one_company(cid,trigger):
    """Background job: match one company now (after upgrading, reactivation, or a NAICS change).
    If the company uses NAICS codes no stored notices cover yet, import those codes from SAM.gov's file first."""
    from app import sync as SYNC
    if os.environ.get("SKIP_BACKGROUND_MATCH")=="1":return   # tests: no network download on profile changes
    se=SessionLocal()
    try:
        c=se.get(Company,cid)
        new=SYNC.uncovered_naics(se,(c.naics or []) if c else [])
        await run_matching(se,trigger=trigger,company_ids={cid})        # what is already stored shows right away; fetching other codes can take a minute
        if new:
            se.close();r=await SYNC.run_extract_sync("naics_added",add_naics=new);se=SessionLocal()
            if (r or {}).get("status")!="failed":
                cs=se.get(CompanySync,cid)
                if cs and cs.first_matched_at:cs.paused_since=datetime.utcnow();se.commit()      # the second pass is part of the same setup: silent, and over everything stored
                await run_matching(se,trigger=trigger,company_ids={cid})
    except Exception as e:print(f"[SYNC] {trigger} for {cid} failed: {e}")
    finally:se.close()
async def maybe_send_digest(se,comp,cd):
    cid=comp.id;today=date.today()
    freq=cd.get("digest_frequency","weekly")
    if not(freq and freq!="off" and cd.get("notify_email")) or not background_jobs_enabled() or not check_sub(comp):return
    day0=datetime.combine(today,datetime.min.time())
    should=(digest_tracker.get(cid)!=str(today)) if freq=="daily" else (today.weekday()==0 and digest_tracker.get(cid)!=str(today))
    if not should or _emailed_since(se,cid,"digest",day0):return
    nm=cd.get("notify_min_score",75);lookback=datetime.utcnow()-timedelta(days=1 if freq=="daily" else 7);fresh=[];scope_=geo_scope(se,cd)
    cs_=se.get(CompanySync,cid)
    if cs_ and cs_.last_backfill_at and cs_.last_backfill_at>lookback:lookback=cs_.last_backfill_at   # backfilled rows never go out in a digest
    for o in se.query(Opportunity).filter(Opportunity.company_id==cid,Opportunity.superseded_by.is_(None),Opportunity.created_at>=lookback).all():
        od=o2d(o);od.update(score(od,cd))
        if _rec_ok(od,cd,nm) and GEO.visible(scope_ if scope_!="outside" else default_scope(cd),GEO.geo_class(o.location,cd)):fresh.append(od)
    fresh.sort(key=lambda x:x["score"],reverse=True)
    if fresh:await send_opportunity_digest(cd,fresh,"Daily Digest" if freq=="daily" else "Weekly Digest")
    digest_tracker[cid]=str(today)

def background_jobs_enabled():
    """Notifications, digests and SAM.gov syncs only run in the production environment.
    On Railway, any other environment (forks, previews, staging) has them off unless
    ENABLE_BACKGROUND_JOBS=1 is set. DISABLE_BACKGROUND_JOBS=1 turns them off anywhere."""
    if os.environ.get("DISABLE_BACKGROUND_JOBS","").lower() in("1","true","yes"):return False
    if os.environ.get("ENABLE_BACKGROUND_JOBS","").lower() in("1","true","yes"):return True
    rn=os.environ.get("RAILWAY_ENVIRONMENT_NAME")
    return rn is None or rn=="production"

async def maybe_send_weekly_report(se,comp,cd):
    """Monday weekly report for accounts with alerts on and active access; at most once per 6 days, restart-safe."""
    if not(cd.get("notify_enabled") and cd.get("notify_email")) or not background_jobs_enabled() or not check_sub(comp):return
    if date.today().weekday()!=0 or _emailed_since(se,comp.id,"weekly",datetime.utcnow()-timedelta(days=6)):return
    cs_=se.get(CompanySetting,comp.id)
    if cs_ is not None and cs_.weekly_report is False:return
    await send_weekly_report(se,comp,cd)

@asynccontextmanager
async def lifespan(app):
    _p=staging_protection_problem()
    if _p:raise RuntimeError(f"Refusing to start: {_p}. Staging holds a copy of production data and must stay password-protected.")
    PILOT.check_start()     # an invitation-only pilot copy won't start with paid AI, payments or customer email configured
    init_db()
    try:await EMAIL.ensure_webhook()   # registers this environment's Resend delivery webhook once; secret fetched at runtime, never logged
    except Exception as e:print(f"[EMAIL] webhook setup: {type(e).__name__}")
    print(f"[EMAIL] customer email mode at startup: {EMAIL.mode()}")
    if not os.environ.get("PYTEST_CURRENT_TEST") and os.environ.get("SKIP_BACKGROUND_MATCH")!="1":
        from app import coverage as COV
        COV._refresh_later()   # the market check's copy of the notices is ready before the first visitor asks
    if not(background_jobs_enabled() or os.environ.get("SYNC_SCHEDULER","")=="1"):
        print("[BG] Background jobs disabled for this environment");yield;return
    task=asyncio.create_task(ar_loop());yield;task.cancel()

_docs=os.environ.get("API_DOCS")=="1" or not os.environ.get("RAILWAY_ENVIRONMENT_NAME")      # the hosted sites don't publish a map of every address
app=FastAPI(title="ConstructBid AI",version="8.0.0",lifespan=lifespan,openapi_url="/openapi.json" if _docs else None)
from app import pilot as PILOT
from starlette.middleware.gzip import GZipMiddleware
app.add_middleware(GZipMiddleware,minimum_size=2000,compresslevel=5)   # the contract list is megabytes of repetitive JSON; phones wait for it
app.add_middleware(CORSMiddleware,allow_origins=["*"],allow_methods=["*"],allow_headers=["*"])

@app.middleware("http")
async def premium_gate(request:Request,call_next):
    """Premium features need active access. Accounts keep their existing data either way."""
    if ACCESS.is_premium_path(request.method,request.url.path):
        from starlette.responses import JSONResponse
        try:
            u=gu(request)
        except HTTPException as e:
            return JSONResponse({"detail":e.detail},status_code=e.status_code)
        se=SessionLocal()
        try:
            c=se.query(Company).filter(Company.id==u["company_id"]).first()
            if not c or not check_sub(c):
                return JSONResponse({"detail":ACCESS.TRIAL_ENDED_MSG,"code":"access_required"},status_code=402)
        finally:se.close()
    return await call_next(request)

# Staging access restriction: when PREVIEW_PASSWORD is set, every request needs HTTP Basic auth.
import base64 as _b64,secrets as _secrets
from starlette.responses import Response as _Resp
PREVIEW_OPEN_PATHS={("POST","/api/webhooks/resend"),("POST","/api/stripe-webhook"),("GET","/preview/start")}   # signature-checked by the handlers themselves
@app.middleware("http")
async def preview_gate(request,call_next):
    pw=os.environ.get("PREVIEW_PASSWORD","")
    if pw and (request.method,request.url.path) not in PREVIEW_OPEN_PATHS:
        h=request.headers.get("authorization","") if request.headers.get("authorization","").lower().startswith("basic ") else request.headers.get("x-preview-auth","")
        ok=False
        try:
            raw=_b64.b64decode(h.split(" ",1)[1] if " " in h else h).decode()
            ok=_secrets.compare_digest(raw.split(":",1)[1] if ":" in raw else "",pw)
        except Exception:ok=False
        if not ok and not _secrets.compare_digest(request.cookies.get("cb_preview",""),_hash_pw(pw)):
            return _Resp("Preview access only",status_code=401,headers={"WWW-Authenticate":'Basic realm="ConstructBid preview"'})
        resp=await call_next(request)
        resp.set_cookie("cb_preview",_hash_pw(pw),httponly=True,secure=(request.headers.get("x-forwarded-proto",request.url.scheme)=="https"),samesite="lax",max_age=7*86400)
        return resp
    return await call_next(request)
SEC_HEADERS={"X-Content-Type-Options":"nosniff","X-Frame-Options":"DENY","Referrer-Policy":"strict-origin-when-cross-origin","Permissions-Policy":"camera=(), geolocation=(), payment=()",
    "Content-Security-Policy":"frame-ancestors 'none'; base-uri 'self'; object-src 'none'"}
@app.middleware("http")
async def security_headers(request,call_next):
    """No other site can put these pages in a frame, browsers don't guess file types, and links to other sites don't carry private addresses."""
    r=await call_next(request)
    for k,v in SEC_HEADERS.items():
        if k not in r.headers:r.headers[k]=v
    if request.headers.get("x-forwarded-proto")=="https":r.headers.setdefault("Strict-Transport-Security","max-age=15552000")
    return r
PREVIEW_DEMO_USER="usr-verify-a"   # the internal verification user of co-verify-a; staging copy only, holds no customer data
def preview_link_ok(t):
    """Staging only. A preview link is '<expiry unix>.<sha256 hmac>' signed with PREVIEW_LINK_SECRET. Valid for at most 14 days;
    removing or changing PREVIEW_LINK_SECRET revokes every link at once. Never valid on production."""
    key=os.environ.get("PREVIEW_LINK_SECRET","")
    if len(key)<32 or os.environ.get("COPY_TARGET_IS_PREVIEW")!="1" or not os.environ.get("PREVIEW_PASSWORD"):return False
    try:exp_s,sig=str(t or "").split(".",1);exp=int(exp_s)
    except Exception:return False
    import time as _t
    now=_t.time()
    if exp<now or exp>now+14*86400:return False
    return hmac.compare_digest(hmac.new(key.encode(),f"preview.{exp}".encode(),hashlib.sha256).hexdigest(),sig)
@app.get("/preview/start",response_class=HTMLResponse)
def preview_start(request:Request,t:str=""):
    if not preview_link_ok(t):
        return HTMLResponse("<p style='font-family:sans-serif;padding:40px'>This preview link is not valid or has expired.</p>",status_code=403)
    se=SessionLocal()
    try:
        u=se.get(User,PREVIEW_DEMO_USER);demo=None
        if u and u.company_id=="co-verify-a":demo=ct(u.id,u.company_id,getattr(u,"session_version",0) or 0)
        w=se.get(User,"usr-demo-founder");tour=ct(w.id,w.company_id,getattr(w,"session_version",0) or 0) if w and w.company_id=="co-demo-tidewater" else None
    finally:se.close()
    demo_js=json.dumps(demo or "");tour_js=json.dumps(tour or "")
    page=f"""<!doctype html><html><head><meta name=viewport content="width=device-width,initial-scale=1"><title>ConstructBid preview</title>
<style>body{{font-family:system-ui,sans-serif;max-width:520px;margin:48px auto;padding:0 20px;color:#1d1d1f}}a,button{{display:block;width:100%;box-sizing:border-box;margin:12px 0;padding:16px;border-radius:12px;font-size:16px;font-weight:600;text-align:center;text-decoration:none;border:0;cursor:pointer}}
.p{{background:#c2410c;color:#fff}}.s{{background:#f2f2f2;color:#1d1d1f}}p{{line-height:1.5;color:#555}}</style></head><body>
<h1 style="font-size:24px">ConstructBid private preview</h1>
<p>This browser can now open the staging site for 7 days. Staging is a copy of the product with no customer emails and Stripe in test mode, so nothing you do here charges money or reaches customers.</p>
<button class=p id=tour>Open the walkthrough company</button>
<p style="font-size:14px;margin-top:-4px">A made-up contractor with every stage filled in: matches, proposals, a submission package, notifications, wins and losses.</p>
<button class=s id=fresh>Start as a new contractor</button>
<p style="font-size:14px;margin-top:-4px">Landing page, free checker, sign up, onboarding and your own dashboard.</p>
<button class=s id=demo>Open the demo company</button>
<p style="font-size:14px;margin-top:-4px">A demo general contractor in VA, MD and DC with real public opportunities already matched.</p>
<script>
const demo={demo_js},tour={tour_js};
const w=document.getElementById('tour'); if(!tour){{w.disabled=true;w.textContent='Walkthrough company not ready yet'}}
w.onclick=()=>{{if(!tour)return;try{{localStorage.setItem('cb_token',tour)}}catch(e){{}};location.href='/dashboard'}};
document.getElementById('fresh').onclick=()=>{{try{{localStorage.removeItem('cb_token')}}catch(e){{}};location.href='/'}};
const b=document.getElementById('demo'); if(!demo){{b.disabled=true;b.textContent='Demo company not ready yet'}}
b.onclick=()=>{{if(!demo)return;try{{localStorage.setItem('cb_token',demo)}}catch(e){{}};location.href='/dashboard'}};
</script></body></html>"""
    r=HTMLResponse(page,headers={"Cache-Control":"no-store","Referrer-Policy":"no-referrer"})
    r.set_cookie("cb_preview",_hash_pw(os.environ.get("PREVIEW_PASSWORD","")),httponly=True,secure=True,samesite="lax",max_age=7*86400)
    return r
def _hash_pw(pw):
    import hashlib
    return hashlib.sha256(("cb-preview:"+pw+os.environ.get("JWT_SECRET","")).encode()).hexdigest()


def staging_protection_problem():
    """A staging/preview service must never serve without its password gate. Returns a reason, or None when fine.
    Staging is recognised by COPY_TARGET_IS_PREVIEW=1 or a Railway service name other than the live 'web' service."""
    svc=os.environ.get("RAILWAY_SERVICE_NAME","");is_staging=os.environ.get("COPY_TARGET_IS_PREVIEW")=="1" or bool(svc and svc!="web")
    if not is_staging:return None
    if not os.environ.get("PREVIEW_PASSWORD"):return "PREVIEW_PASSWORD is not set on a staging service"
    if not any(getattr(m,"kwargs",{}).get("dispatch") is preview_gate for m in app.user_middleware):return "the staging password gate is not installed"
    return None

# Models
class SignupReq(BaseModel):
    email:str;password:str;company_name:str;name:Optional[str]=""
class LoginReq(BaseModel):
    email:str;password:str
class CompanyUpd(BaseModel):
    """Only the fields sent are changed. (Defaults used to reset alerts, the minimum score, the theme and the saved SAM.gov
    key whenever a form left them out.)"""
    name:Optional[str]=None;services:Optional[list[str]]=None;certifications:Optional[list[str]]=None;naics:Optional[list[str]]=None
    bonding_capacity:Optional[float]=None;regions:Optional[list[str]]=None
    sam_api_key:Optional[str]=None;notify_email:Optional[str]=None;notify_phone:Optional[str]=None;digest_frequency:Optional[str]=None
    notify_enabled:Optional[bool]=None;notify_min_score:Optional[int]=None;theme:Optional[str]=None;certs_confirmed:Optional[bool]=None
    work_types:Optional[list[str]]=None;business_zip:Optional[str]=None;aggregate_bonding:Optional[float]=None
    pref_min_value:Optional[float]=None;pref_max_value:Optional[float]=None;role_pref:Optional[str]=None;small_business:Optional[bool]=None;clear_small_business:Optional[bool]=None
    profile_notes:Optional[dict]=None;uei:Optional[str]=None;cage_code:Optional[str]=None;website:Optional[str]=None;max_travel_miles:Optional[int]=None
class OppCreate(BaseModel):
    title:str;agency:str;naics:str;location:str;due_date:str;value:float;set_aside:str;scope:str;due_time:Optional[str]=None;due_zone:Optional[str]=None
class OppUpdate(BaseModel):
    status:Optional[str]=None;notes:Optional[str]=None;outcome:Optional[str]=None;outcome_value:Optional[float]=None;value:Optional[float]=None
    submitted_at:Optional[str]=None;bid_amount:Optional[float]=None;submission_ref:Optional[str]=None;outcome_notes:Optional[str]=None;owner:Optional[str]=None
class FRReq(BaseModel):
    project_name:str;notes:str
class PropReq(BaseModel):
    section:str;opportunity_id:str
class SAMReq(BaseModel):
    days_back:Optional[int]=30;min_score:Optional[int]=40
class VoiceIn(BaseModel):
    transcript:str
class AIChatReq(BaseModel):
    opportunity_id:str;question:str

# Proposals
def gen_prop(sec,o,c,past):
    """Classic dashboard drafts, now from app/proposal.py: confirmed facts only, everything else a visible marker.
    (The old template claimed 'certified' status, 'proven experience' and being 'well-positioned' with no basis.)"""
    from app import proposal as PR
    rv={"sol_number":o.get("sam_sol_number",""),"title":o.get("title",""),"agency":o.get("agency",""),"deadline":{"date":o.get("due_date","")},"amendments":[],"forms":[],"qualifications":[]}
    key={"executive":"overview","technical":"technical","pastPerformance":"past_performance","staffing":"staffing","compliance":"documents"}.get(sec)
    if not key:return "Not found."
    pps=[{"project_name":p.get("name"),"customer":p.get("client"),"contract_value":p.get("value"),"start_date":str(p.get("year") or ""),"scope":p.get("scope")} for p in (past or [])]
    head={"executive":"EXECUTIVE SUMMARY — DRAFT","technical":"TECHNICAL APPROACH — DRAFT","pastPerformance":"PAST PERFORMANCE — DRAFT","staffing":"STAFFING PLAN — DRAFT","compliance":"COMPLIANCE CHECKLIST — DRAFT"}[sec]
    return head+"\n\n"+PR.draft_section(key,head,rv,c,{"past_performance":pps})+"\n\nItems in [[ADD: ...]] and [[CONFIRM: ...]] need you. Nothing here was assumed about your company."

# ═══ ROUTES ═══
def _landing_html():
    for p in[os.path.join(os.path.dirname(__file__),"..","landing.html"),os.path.join(os.path.dirname(__file__),"..","..","landing.html")]:   # backend/landing.html is the deployed page
        if os.path.exists(p):
            with open(p) as f:return f.read()
    return None
LEGAL_FOOTER_OLD='<p>© 2026 ConstructBid AI. All rights reserved.</p>'
LEGAL_FOOTER_NEW='<p>© 2026 ConstructBid AI. All rights reserved. &nbsp;·&nbsp; <a href="/terms" style="color:inherit">Terms of Service</a> &nbsp;·&nbsp; <a href="/privacy" style="color:inherit">Privacy Policy</a></p>'
def legal_pages_on():
    """Drafts: shown on staging only, until Mac approves them and LEGAL_PAGES_LIVE=1 is set on production."""
    return os.environ.get("COPY_TARGET_IS_PREVIEW")=="1" or os.environ.get("LEGAL_PAGES_LIVE")=="1"
@app.get("/",response_class=HTMLResponse)
def landing():
    h=_landing_html()
    if h is None:return HTMLResponse('<meta http-equiv="refresh" content="0;url=/dashboard">')
    if legal_pages_on():h=h.replace(LEGAL_FOOTER_OLD,LEGAL_FOOTER_NEW)
    if advertised_price()!=299:h=h.replace("$299",f"${advertised_price()}")
    return HTMLResponse(h)
LEGAL_CSS="""<style>.legal{max-width:780px;margin:0 auto;padding:120px 24px 64px;line-height:1.7}.legal h1{font-size:2.2rem;margin:0 0 6px}.legal h2{font-size:1.25rem;margin:36px 0 8px}
.legal h3{font-size:1.02rem;margin:22px 0 6px}.legal p,.legal li{opacity:.88}.legal ul{padding-left:22px}.legal li{margin:6px 0}.legal a{color:inherit;text-decoration:underline}
.legal-meta{font-size:.9rem;opacity:.7!important;margin-bottom:24px}.ph{background:rgba(255,196,0,.18);border:1px dashed rgba(255,196,0,.7);border-radius:4px;padding:0 4px;font-weight:600}
.draft-banner{position:fixed;left:0;right:0;bottom:0;z-index:99;background:#7c2d12;color:#fff;text-align:center;padding:10px 16px;font-size:.92rem;font-weight:600}</style>"""
def _legal_page(name):
    if not legal_pages_on():raise HTTPException(404,"Not found")
    land=_landing_html() or "<html><head></head><body><nav></nav><footer></footer></body></html>"
    head=land.split("</head>",1)[0]
    nav=land[land.find("<nav"):land.find("</nav>")+6] if "<nav" in land else ""
    foot=land[land.find("<footer"):land.find("</footer>")+9] if "<footer" in land else ""
    with open(os.path.join(os.path.dirname(__file__),"..","legal",name+".html")) as f:body=f.read()
    approved=os.environ.get("LEGAL_PAGES_APPROVED")=="1"
    banner="" if approved else '<div class="draft-banner">Draft for review. Not yet reviewed by a lawyer and not in effect. Highlighted items still need to be confirmed.</div>'
    robots="" if approved else '<meta name="robots" content="noindex,nofollow">'
    title={"terms":"Terms of Service","privacy":"Privacy Policy"}[name]
    head=re.sub(r"<title>.*?</title>",f"<title>{title} · ConstructBid AI</title>",head,count=1,flags=re.S)
    return HTMLResponse(head+robots+LEGAL_CSS+"</head><body>"+nav+'<main class="legal">'+body+"</main>"+foot.replace(LEGAL_FOOTER_OLD,LEGAL_FOOTER_NEW)+banner+"</body></html>")
@app.get("/terms",response_class=HTMLResponse)
def terms_page():return _legal_page("terms")
@app.get("/privacy",response_class=HTMLResponse)
def privacy_page():return _legal_page("privacy")

@app.get("/api/public-config")
def public_config():
    """What the signed-out pages need to show accurately: the advertised price, the trial length, and whether the
    Terms and Privacy pages are available (drafts are staging-only until Mac approves them)."""
    return{"price_usd":advertised_price() if os.environ.get("PRICE_FINAL")=="1" else None,"price_final":os.environ.get("PRICE_FINAL")=="1","trial_days":TRIAL_DAYS,"legal_pages":legal_pages_on(),"support_email":SUPPORT_EMAIL or "","attachments":os.environ.get("ATTACHMENTS_PROTOTYPE")=="1"}

@app.get("/api/status")
def status():return{"app":"ConstructBid AI","version":"8.0.0","status":"running","build":(os.environ.get("RAILWAY_GIT_COMMIT_SHA") or "")[:7] or None}

@app.get("/dashboard",response_class=HTMLResponse)
def dashboard():
    """The customer dashboard. Serves the redesigned app unless UI_DEFAULT=classic, which is the one-variable rollback.
    Email links, Stripe return URLs and the home page all point here, so they follow the switch."""
    if os.environ.get("UI_DEFAULT","redesign").strip().lower()!="classic":return app_ui()
    return classic_dashboard()

@app.get("/classic",response_class=HTMLResponse)
def classic_dashboard():
    for p in[os.path.join(os.path.dirname(__file__),"..","..","constructbid-ai-dashboard.html"),os.path.join(os.path.dirname(__file__),"..","constructbid-ai-dashboard.html")]:
        if os.path.exists(p):
            with open(p) as f:return HTMLResponse(f.read())
    return HTMLResponse("<h1>Dashboard not found</h1>",status_code=404)

# Auth
# Redesigned interface (Phase 1). Runs alongside the classic dashboard at /dashboard and uses the same API.
@app.get("/check",response_class=HTMLResponse)
def check_page():
    """Market coverage check for prospects, before sign-up (the redesigned app opens on it)."""
    return app_ui()

@app.get("/app",response_class=HTMLResponse)
def app_ui():
    p=os.path.join(os.path.dirname(__file__),"..","app_ui","index.html")
    if os.path.exists(p):
        with open(p) as f:return HTMLResponse(PILOT.banner(f.read()),headers={"Cache-Control":"no-cache"})
    return HTMLResponse("<h1>App not found</h1>",status_code=404)

@app.get("/app/v3.js")
def app_ui_v3():
    from fastapi.responses import Response as _R
    p=os.path.join(os.path.dirname(__file__),"..","app_ui","v3.js")
    with open(p) as f:return _R(f.read(),media_type="application/javascript",headers={"Cache-Control":"no-cache"})

@app.post("/api/signup")
def signup(d:SignupReq,background_tasks:BackgroundTasks,request:Request):
    PILOT.no_signup()
    if len(d.password)<8:raise HTTPException(400,"Use at least 8 characters for the password")
    if not _cov_ok(_ip(request),limit=int(os.environ.get("SIGNUPS_PER_HOUR","20")),kind="signup"):raise HTTPException(429,"Too many new accounts from this connection. Try again in an hour.")
    se=SessionLocal()
    try:
        if se.query(User).filter(User.email==d.email.lower().strip()).first():raise HTTPException(400,"Email taken")
        cid=f"co-{uuid.uuid4().hex[:8]}";uid=f"usr-{uuid.uuid4().hex[:8]}"
        te=datetime.utcnow()+timedelta(days=TRIAL_DAYS)
        co=Company(id=cid,name=d.company_name or"My Company",plan_status="trial",trial_ends_at=te)
        us=User(id=uid,email=d.email.lower().strip(),password_hash=hp(d.password),name=d.name or"",company_id=cid)
        se.add(co);se.add(us);se.commit()
        background_tasks.add_task(send_onboarding,co.name,us.name or "",us.email,cid)   # gated by CUSTOMER_EMAIL_MODE
        return{"token":ct(uid,cid),"user":{"id":uid,"email":us.email,"name":us.name,"company_id":cid},"company":{"id":cid,"name":co.name,"plan_status":"trial","trial_days_left":TRIAL_DAYS},"is_new":True}
    finally:se.close()

_NOBODY=hp(uuid.uuid4().hex)     # an unknown email takes as long to answer as a known one

@app.post("/api/login")
def login(d:LoginReq,request:Request,response:_Resp):
    em=d.email.lower().strip();ticket=SIGNIN.start(request,em);se=SessionLocal()    # refuses after too many wrong passwords
    try:
        u=se.query(User).filter(User.email==em).first()
        if not vp(d.password,u.password_hash if u else _NOBODY) or not u:raise HTTPException(401,"Invalid credentials")
        SIGNIN.succeeded(ticket);SIGNIN.remember(request,response,em)
        co=se.query(Company).filter(Company.id==u.company_id).first()
        pi=plan_info(co)
        return{"token":ct(u.id,u.company_id,u.session_version),"user":{"id":u.id,"email":u.email,"name":u.name,"company_id":u.company_id},"company":{"id":co.id,"name":co.name,"theme":co.theme or"dark-blue",**pi} if co else None}
    finally:se.close()

@app.get("/api/me")
def me(request:Request):
    u=gu(request);se=SessionLocal()
    try:
        us=se.query(User).filter(User.id==u["user_id"]).first()
        co=se.query(Company).filter(Company.id==u["company_id"]).first()
        if not us:raise HTTPException(404)
        pi=plan_info(co) if co else{}
        return{"user":{"id":us.id,"email":us.email,"name":us.name,"company_id":us.company_id},"company":{"id":co.id,"name":co.name,"theme":co.theme or"dark-blue",**pi} if co else None}
    finally:se.close()

class PasswordReq(BaseModel):
    current_password:str;new_password:str

@app.post("/api/account/password")
def change_password(d:PasswordReq,request:Request):
    """Change the signed-in user's password. The current password is required; nothing is logged."""
    u=gu(request);se=SessionLocal()
    try:
        us=se.query(User).filter(User.id==u["user_id"]).first()
        if not us or not vp(d.current_password,us.password_hash):raise HTTPException(400,"Your current password is not correct")
        if len(d.new_password)<8:raise HTTPException(400,"Use at least 8 characters for the new password")
        if d.new_password==d.current_password:raise HTTPException(400,"The new password is the same as the current one")
        us.password_hash=hp(d.new_password);sv=end_other_sessions(us);se.commit()
        return{"ok":True,"token":ct(us.id,us.company_id,sv)}     # this device stays signed in; every other sign-in ends
    finally:se.close()

class ForgotReq(BaseModel):
    email:str
class ResetReq(BaseModel):
    token:str;new_password:str

_RESET_IP_HITS={}
def _reset_ip_ok(ip,limit=10,window=3600):
    """At most `limit` reset requests per address and hour from one IP (in memory; a restart clears it)."""
    import time
    now=time.time();h=[t for t in _RESET_IP_HITS.get(ip,[]) if now-t<window]
    ok=len(h)<limit
    if ok:h.append(now)
    _RESET_IP_HITS[ip]=h
    if len(_RESET_IP_HITS)>5000:
        for k in list(_RESET_IP_HITS)[:2500]:_RESET_IP_HITS.pop(k,None)
    return ok

# ---- Market coverage check (public, before sign-up). Read only; uses stored public SAM.gov notices.
_COV_HITS={}
def _ip(request):return SIGNIN.connection(request)
def _cov_ok(ip,limit=30,window=3600,kind="check"):
    import time
    k=kind+":"+ip;now=time.time();h=[t for t in _COV_HITS.get(k,[]) if now-t<window];ok=len(h)<limit
    if ok:h.append(now)
    _COV_HITS[k]=h
    if len(_COV_HITS)>5000:_COV_HITS.clear()
    return ok

@app.get("/api/coverage/options")
def coverage_options():
    from app import coverage as COV, fit as FIT
    return{"trades":[{**t,"naics":COV.TRADE_NAICS[t["key"]]} for t in COV.TRADE_CHOICES],"certifications":COV.CERT_CHOICES,"states":[{"code":k,"name":v} for k,v in sorted(FIT.STATES.items(),key=lambda x:x[1])]}

@app.post("/api/coverage/check")
def coverage_check(d:dict,request:Request):
    from app import coverage as COV
    if not _cov_ok(_ip(request)):raise HTTPException(429,"Too many checks from this connection. Try again in an hour.")
    se=SessionLocal()
    try:
        procs,meta=COV.get_pool(se)
        out=COV.assess(procs,meta,d or {})
        if out.get("error"):raise HTTPException(400,out["error"])
        return out
    finally:se.close()

WAITLIST_PRIVACY=("We keep your email and the answers you entered only to tell you when ConstructBid covers more of your market. "
    "No marketing emails, never sold or shared. Remove it any time with the code shown after you join.")

@app.post("/api/coverage/waitlist")
def coverage_waitlist(d:dict,request:Request):
    """Voluntary waitlist. Needs explicit consent; one entry per email (a repeat updates it); rate limited; a hidden
    field catches bots. Sends nothing. Returns a removal code once; only its hash is stored."""
    import hashlib,secrets as _sec
    from app.database import CoverageLead
    if not _cov_ok(_ip(request),limit=10,kind="wait"):raise HTTPException(429,"Too many requests. Try again later.")
    d=d or {}
    if str(d.get("website") or "").strip():return{"ok":True,"message":"You're on the list."}      # honeypot: bots fill every field
    if d.get("consent") is not True:raise HTTPException(400,"Tick the box to agree to how we use your email")
    email=str(d.get("email") or "").strip().lower()[:200]
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[a-z]{2,}",email):raise HTTPException(400,"Enter a valid email address")
    p=d.get("profile") or {}
    prof={"trades":[str(x)[:30] for x in (p.get("trades") or [])][:12],"services":str(p.get("services") or "")[:300],
          "states":[str(x)[:12] for x in (p.get("states") or [])][:60],"nationwide":bool(p.get("nationwide")),
          "certifications":[str(x)[:20] for x in (p.get("certifications") or [])][:8],"bonding_capacity":str(p.get("bonding_capacity") or "")[:20]}
    r_=d.get("result") or {}
    res={"level":str(r_.get("level") or "")[:12],"strong_per_month":r_.get("strong_per_month") if isinstance(r_.get("strong_per_month"),(int,float)) else None,
         "open_now":r_.get("open_now") if isinstance(r_.get("open_now"),int) else None}
    code=_sec.token_urlsafe(12);h=hashlib.sha256(code.encode()).hexdigest()
    se=SessionLocal()
    try:
        row=se.query(CoverageLead).filter(CoverageLead.email==email).first()
        if row:row.profile=prof;row.result=res;row.consent_at=datetime.utcnow();row.removal_hash=h;row.updated_at=datetime.utcnow()
        else:se.add(CoverageLead(id=str(uuid.uuid4()),email=email,profile=prof,result=res,consent_at=datetime.utcnow(),removal_hash=h))
        se.commit()
        return{"ok":True,"message":"You're on the list. We'll only email you if we start covering more of your market.","removal_code":code}
    finally:se.close()

@app.post("/api/coverage/waitlist/remove")
def coverage_waitlist_remove(d:dict,request:Request):
    """Remove a waitlist entry with the code shown at sign-up. The same answer whether or not it existed."""
    import hashlib
    from app.database import CoverageLead
    if not _cov_ok(_ip(request),limit=20,kind="remove"):raise HTTPException(429,"Too many requests. Try again later.")
    code=str((d or {}).get("code") or "").strip()[:64]
    if code:
        se=SessionLocal()
        try:
            se.query(CoverageLead).filter(CoverageLead.removal_hash==hashlib.sha256(code.encode()).hexdigest()).delete();se.commit()
        finally:se.close()
    return{"ok":True,"message":"If that code matched an entry, it's been deleted."}

@app.get("/api/admin/coverage-demand")
def coverage_demand(request:Request):
    """Admin only: waitlist demand by trade, state and verdict. Counts only, no emails."""
    from app.database import CoverageLead
    import collections
    _require_admin(request);se=SessionLocal()
    try:
        tr=collections.Counter();st=collections.Counter();lv=collections.Counter();pair=collections.Counter();n=0
        for (p,r_) in se.query(CoverageLead.profile,CoverageLead.result).all():
            n+=1;p=p or {};lv[(r_ or {}).get("level") or "?"]+=1
            states=["Nationwide"] if p.get("nationwide") else (p.get("states") or ["?"])
            for t in p.get("trades") or ["?"]:
                tr[t]+=1
                for s_ in states:pair[f"{t} / {s_}"]+=1
            for s_ in states:st[s_]+=1
        return{"entries":n,"by_trade":tr.most_common(),"by_state":st.most_common(),"by_verdict":lv.most_common(),"top_trade_state":pair.most_common(25)}
    finally:se.close()

@app.get("/api/sources")
def data_sources(request:Request):
    """Which places opportunities come from, how fresh each is, and the credit a licence asks for."""
    gu(request);from app import dcsource as DCS
    se=SessionLocal()
    try:return{"federal":{"on":True,"name":"SAM.gov"},"dc":DCS.status(se)}
    finally:se.close()
@app.post("/api/admin/dc-run")
async def dc_run(request:Request):
    _require_admin(request);from app import dcsource as DCS,sync as SYNC
    if not DCS.on():raise HTTPException(409,"The DC source is off")
    return await SYNC.in_import_thread(DCS.run,"manual")
# ---- Forwarded-email intake (prototype; off unless INTAKE_ENABLED=1, which only staging sets)
INTAKE_DOMAIN=os.environ.get("INTAKE_DOMAIN","intake.constructbid.invalid")
_INTAKE_HITS={}
def _intake_on():return os.environ.get("INTAKE_ENABLED")=="1"

@app.post("/api/intake/address")
def intake_address(request:Request):
    """Create (or replace) the company's private forwarding address. Shown once; only its hash is kept."""
    import secrets as _sec
    from app.database import IntakeAddress
    if not _intake_on():raise HTTPException(404,"Not available")
    u=gu(request);tok=_sec.token_urlsafe(9).replace("-","x").replace("_","y").lower()
    se=SessionLocal()
    try:
        row=se.get(IntakeAddress,u["company_id"]) or IntakeAddress(company_id=u["company_id"])
        row.token_hash=hashlib.sha256(tok.encode()).hexdigest();row.created_at=datetime.utcnow();se.merge(row);se.commit()
        return{"address":f"in+{tok}@{INTAKE_DOMAIN}","note":"Forward bid emails here from the email address you sign in with. Making a new address turns off the old one."}
    finally:se.close()

@app.post("/api/intake/inbound")
async def intake_inbound(request:Request):
    """What an inbound-email provider would call. Needs the shared provider secret, a known intake address, and a sender
    who is a user of that company with SPF or DKIM pass. Adds to that company only."""
    from app import intake as INT
    from app.database import IntakeAddress
    if not _intake_on():raise HTTPException(404,"Not available")
    want=os.environ.get("INTAKE_WEBHOOK_SECRET","")
    if not want or not hmac.compare_digest(request.headers.get("x-intake-secret",""),want):raise HTTPException(401,"Not allowed")
    d=await request.json()
    m=re.search(r"in\+([a-z0-9]{8,40})@",str(d.get("to","")).lower())
    if not m:raise HTTPException(400,"Unknown address")
    se=SessionLocal()
    try:
        row=se.query(IntakeAddress).filter(IntakeAddress.token_hash==hashlib.sha256(m.group(1).encode()).hexdigest()).first()
        if not row:raise HTTPException(400,"Unknown address")
        import time as _t
        h=[t for t in _INTAKE_HITS.get(row.company_id,[]) if _t.time()-t<86400]
        if len(h)>=200:raise HTTPException(429,"Too many forwarded emails today")
        h.append(_t.time());_INTAKE_HITS[row.company_id]=h
        users=[x.email for x in se.query(User).filter(User.company_id==row.company_id).all()]
        ok,why=INT.sender_ok(str(d.get("from","")),str(d.get("auth_results","")),users)
        if not ok:return JSONResponse({"accepted":False,"reason":why},status_code=422)
        try:raw=base64.b64decode(str(d.get("raw_b64","")),validate=True)
        except Exception:raise HTTPException(400,"Bad email")
        try:f=INT.parse(raw)
        except INT.Rejected as e:return JSONResponse({"accepted":False,"reason":str(e)},status_code=422)
        if f.get("several"):return JSONResponse({"accepted":False,"reason":"This email lists several bids. Open the one you want and forward its own notice, so the dates can't be mixed up"},status_code=422)
        oid,what=INT.store(se,row.company_id,f)
        return{"accepted":True,"result":what,"opportunity_id":oid,"title":f["title"],"deadline":f["deadline"],"deadline_note":f["deadline_note"],
               "solicitation_number":f["solicitation_number"],"source_link":f["source_link"],"links_dropped":f["links_dropped"],"eligibility":f["eligibility"]}
    finally:se.close()

@app.post("/api/password/forgot")
async def forgot_password(d:ForgotReq,request:Request):
    """Email a one-hour, one-time reset link. The answer, and its timing, are the same whether or not the address has
    an account: the lookup and email happen after the response. Limits: 3 links per account per hour, 10 requests per
    IP per hour, 60 reset emails per hour in total. Reset emails are the one kind allowed while customer email is off."""
    ip=(request.headers.get("x-forwarded-for") or (request.client.host if request.client else "") or "?").split(",")[0].strip()
    msg={"ok":True,"message":"If that email has an account, we've sent a reset link. It expires in one hour."}
    if not _reset_ip_ok(ip):return msg
    email=(d.email or "").lower().strip()
    async def work():
        import hashlib,secrets
        from app.database import PasswordReset
        from app import links as LINKS, email_templates as ET, sync as SYNC
        se=SessionLocal()
        try:
            us=se.query(User).filter(User.email==email).first()
            if not us:return
            hour=datetime.utcnow()-timedelta(hours=1)
            if se.query(PasswordReset).filter(PasswordReset.user_id==us.id,PasswordReset.created_at>=hour).count()>=3:return
            if se.query(PasswordReset).filter(PasswordReset.created_at>=hour).count()>=60:
                try:await SYNC.alert(se,"reset_flood","More than 60 password reset requests in the last hour. Reset emails are paused for the rest of the hour.")
                except Exception:pass
                return
            tok=secrets.token_urlsafe(32)
            se.add(PasswordReset(id=hashlib.sha256(tok.encode()).hexdigest(),user_id=us.id,expires_at=datetime.utcnow()+timedelta(hours=1),created_at=datetime.utcnow()));se.commit()
            url=f"{LINKS.base_url()}/app#reset={tok}"
            html=ET.layout("Reset your password",f'<p style="margin:0 0 12px">Someone asked to reset the password for {us.email}. The link works once and expires in one hour.</p>',
                           '<p style="margin:0 0 12px">If you didn\'t ask for this, ignore this email; your password stays the same.</p>',cta_label="Choose a new password",cta_url=url)
            txt=f"Reset your ConstructBid AI password (works once, expires in one hour): {url}\nIf you didn't ask for this, ignore this email."
            await EMAIL.send_customer("password_reset",us.email,"Reset your ConstructBid AI password",html,txt,us.company_id,requested_reset=True)
        except Exception as e:print(f"[RESET] {type(e).__name__}")   # never the address or the token
        finally:se.close()
    if os.environ.get("RESET_INLINE")=="1":await work()       # tests
    else:asyncio.create_task(work())
    return msg

@app.post("/api/password/reset")
def reset_password(d:ResetReq):
    import hashlib
    from app.database import PasswordReset
    se=SessionLocal()
    try:
        pr=se.get(PasswordReset,hashlib.sha256((d.token or "").encode()).hexdigest())
        if not pr or pr.used_at or pr.expires_at<datetime.utcnow():raise HTTPException(400,"This reset link has expired or was already used. Ask for a new one.")
        if len(d.new_password)<8:raise HTTPException(400,"Use at least 8 characters for the new password")
        us=se.get(User,pr.user_id)
        if not us:raise HTTPException(400,"This reset link has expired or was already used. Ask for a new one.")
        us.password_hash=hp(d.new_password);pr.used_at=datetime.utcnow();sv=end_other_sessions(us)
        for other in se.query(PasswordReset).filter(PasswordReset.user_id==us.id,PasswordReset.used_at.is_(None)).all():other.used_at=datetime.utcnow()
        se.commit()
        co=se.get(Company,us.company_id)
        return{"token":ct(us.id,us.company_id,sv),"user":{"id":us.id,"email":us.email,"name":us.name,"company_id":us.company_id},"company":{"id":co.id,"name":co.name,"theme":co.theme or"dark-blue",**plan_info(co)} if co else None}
    finally:se.close()

# Onboarding status
@app.get("/api/onboarding")
def onboarding(request:Request):
    u=gu(request);se=SessionLocal()
    try:
        co=se.query(Company).filter(Company.id==u["company_id"]).first()
        if not co:return{"steps":[],"complete":0,"total":5}
        cd=c2d(co)
        cid=u["company_id"]
        has_docs=se.query(Document).filter(Document.company_id==cid).first() is not None
        has_snippet=se.query(ContentSnippet).filter(ContentSnippet.company_id==cid).first() is not None
        profile_done=bool(cd["name"] and cd["name"]!="New Company" and cd["name"]!="My Company") and len(cd["naics"])>0
        steps=[
            {"key":"profile","label":"Complete your company profile","done":profile_done,"tip":"Add your company name and NAICS codes so we know what contracts to find"},
            {"key":"sam","label":"Review your first SAM.gov matches","done":se.query(Opportunity).filter(Opportunity.company_id==cid,Opportunity.source=="sam.gov").first() is not None,"tip":"ConstructBid searches SAM.gov for you once your NAICS codes are in your profile"},
            {"key":"docs","label":"Upload a capability statement","done":has_docs,"tip":"Library → Documents. Keep your key documents in one place"},
            {"key":"snippet","label":"Save a Content Library snippet","done":has_snippet,"tip":"Library → Snippets. Save reusable proposal content once, reuse it everywhere"},
            {"key":"notify","label":"Set your notification preferences","done":bool(cd.get("notify_email")),"tip":"Settings → Email alerts. Get emailed when strong-fit contracts are posted"},
        ]
        complete=sum(1 for s in steps if s["done"])
        return{"steps":steps,"complete":complete,"total":len(steps)}
    finally:se.close()

SETASIDE_MAP={"SDVOSB":"QF","8(a)":"8A","8A":"8A","HUBZone":"XX","WOSB":"A2","EDWOSB":"A2","Small Business":""}

@app.get("/api/competition/{oid}")
async def competition(oid:str,request:Request):
    u=gu(request);se=SessionLocal()
    try:
        o=se.query(Opportunity).filter(Opportunity.id==oid,Opportunity.company_id==u["company_id"]).first()
        if not o:raise HTTPException(404,"Opportunity not found")
        naics=(o.naics or "").strip()
        state=(o.location or "").strip().upper()
        if not naics:return{"competitors":[],"cached":False,"note":"No NAICS code on this opportunity to match against."}
        ck=naics+"|"+state
        # cache check (7 days)
        cached=se.query(EntityCache).filter(EntityCache.cache_key==ck).first()
        if cached and cached.fetched_at and (datetime.utcnow()-cached.fetched_at).days<7:
            return{"competitors":cached.payload or [],"cached":True}
        key=env("SAM_ENTITY_API_KEY")
        if not key:return{"competitors":[],"cached":False,"note":"Competitor lookup not configured."}
        params={"api_key":key,"primaryNaics":naics,"registrationStatus":"A","includeSections":"entityRegistration,coreData","size":10,"physicalAddressCountryCode":"USA"}
        if state and len(state)==2:params["physicalAddressProvinceOrStateCode"]=state
        try:
            async with httpx.AsyncClient(timeout=20) as c:
                r=await c.get("https://api.sam.gov/entity-information/v3/entities",params=params)
            if r.status_code!=200:
                return{"competitors":[],"cached":False,"note":"Competitor data temporarily unavailable. Try again after 8 PM ET (daily quota resets)."}
            data=r.json()
            if "entityData" not in data:
                return{"competitors":[],"cached":False,"note":"Competitor data temporarily unavailable. Try again after 8 PM ET (daily quota resets)."}
            comps=[]
            for e in data.get("entityData",[])[:10]:
                reg=e.get("entityRegistration",{}) or {}
                core=e.get("coreData",{}) or {}
                addr=(core.get("physicalAddress",{}) or {})
                biz=(core.get("businessTypes",{}) or {})
                bt=[b.get("businessTypeDesc","") for b in (biz.get("businessTypeList",[]) or []) if b.get("businessTypeDesc")]
                comps.append({
                    "name":reg.get("legalBusinessName",""),
                    "uei":reg.get("ueiSAM",""),
                    "cage":reg.get("cageCode",""),
                    "city":addr.get("city",""),
                    "state":addr.get("stateOrProvinceCode",""),
                    "types":bt[:6]
                })
            # upsert cache
            import uuid as uu
            if cached:
                cached.payload=comps;cached.fetched_at=datetime.utcnow()
            else:
                se.add(EntityCache(id=uu.uuid4().hex[:12],cache_key=ck,payload=comps,fetched_at=datetime.utcnow()))
            se.commit()
            return{"competitors":comps,"cached":False}
        except HTTPException:raise
        except Exception as ex:
            print(f"[COMPETITION] Error: {ex}")
            return{"competitors":[],"cached":False,"note":"Competitor lookup failed. Please try again later."}
    finally:se.close()

# ---------------- Recompetes ----------------
# USAspending has no filter on period-of-performance end date (time_period.date_type only covers
# action_date, date_signed, last_modified_date and new_awards_only), so we cannot ask it directly for
# "contracts ending in the next 12 months". Instead we search recent contracts in the company's NAICS
# codes, split into contract-size bands so small contracts are not crowded out by large ones, read up
# to RECOMPETE_PAGES pages per band, and filter end dates ourselves. The response reports what was
# filtered and whether any band hit the page limit, so the UI never implies "nothing exists".
USASPENDING_AWARDS="https://api.usaspending.gov/api/v2/search/spending_by_award/"
RECOMPETE_DEFAULT_CAP=25_000_000
RECOMPETE_PAGES=4
RECOMPETE_PAGE_SIZE=100
# Narrow bands: within each band results come largest first, so wide bands showed mostly contracts near the band's
# top (Mac saw values clustered just under each edge). Narrow bands spread the sample across sizes.
RECOMPETE_BAND_EDGES=[0,150_000,350_000,750_000,1_500_000,3_000_000,6_000_000,12_000_000,25_000_000,50_000_000,100_000_000,None]
def recompete_cap(bonding,override=None):
    """'Fits my bonding' means award values up to the company's single-project bonding capacity (1x). A multi-year
    contract can total more than one project, so the page says what the limit is and offers 'Any size'."""
    if override and override>0:return float(override)
    if bonding and bonding>0:return float(bonding)
    return float(RECOMPETE_DEFAULT_CAP)
def recompete_bands(lo,hi):
    """Split [lo, hi] (hi None = no limit) into the standard size bands."""
    out=[]
    for a,b in zip(RECOMPETE_BAND_EDGES[:-1],RECOMPETE_BAND_EDGES[1:]):
        a2=max(a,lo);b2=b if hi is None else (hi if b is None else min(b,hi))
        if b2 is not None and b2<=a2:continue
        out.append((float(a2),None if b2 is None else float(b2)))
    return out

async def _fetch_band(client,naics_list,today,lo,hi,states=None):
    amt={"lower_bound":lo}
    if hi is not None:amt["upper_bound"]=hi
    rows=[];complete=True;error=None
    for page in range(1,RECOMPETE_PAGES+1):
        try:
            r=await client.post(USASPENDING_AWARDS,json={
                "filters":{"award_type_codes":["A","B","C","D"],"naics_codes":naics_list,"award_amounts":[amt],
                    "time_period":[{"start_date":(today-timedelta(days=1825)).isoformat(),"end_date":today.isoformat(),"date_type":"action_date"}],
                    **({"place_of_performance_locations":[{"country":"USA","state":st} for st in states]} if states else {})},
                "fields":["Award ID","Recipient Name","Award Amount","Awarding Agency","Awarding Sub Agency","Start Date","End Date","NAICS","generated_internal_id","Place of Performance State Code","Description","Contract Award Type"],
                "sort":"Award Amount","order":"desc","limit":RECOMPETE_PAGE_SIZE,"page":page})
        except Exception as ex:
            error=str(ex)[:120];complete=False;break
        if r.status_code!=200:error=f"HTTP {r.status_code}";complete=False;break
        d=r.json();batch=d.get("results",[]) or []
        rows.extend(batch)
        more=(d.get("page_metadata") or {}).get("hasNext")
        if more is None:more=len(batch)>=RECOMPETE_PAGE_SIZE
        if not more:break
        if page==RECOMPETE_PAGES:complete=False
    return{"lo":lo,"hi":hi,"rows":rows,"scanned":len(rows),"complete":complete,"error":error}

def recompete_description(t):
    """USAspending descriptions are often all caps with procurement prefixes. Clean, never invent."""
    t=re.sub(r"\s+"," ",str(t or "")).strip()
    if not t:return ""
    t=re.sub(r"^(IGF::\w+::IGF\s*)+","",t,flags=re.I)
    if t.isupper():t=t.capitalize()
    return t[:240]

def contract_length(start,end):
    try:
        a=datetime.strptime(str(start)[:10],"%Y-%m-%d").date();b=datetime.strptime(str(end)[:10],"%Y-%m-%d").date()
    except Exception:return ""
    m=round((b-a).days/30.4)
    if m<=0:return ""
    return f"{m}-month contract" if m<24 else f"{round(m/12)}-year contract"

RC_SERVICE=re.compile(r"\b(maintenance|janitorial|custodial|grounds|mowing|preventive|preventative|o&m|operations? and maintenance|services?\b|inspections?|testing|monitoring|recurring|annual|base (year|period)|option (year|period)s?)\b",re.I)
RC_VEHICLE=re.compile(r"\b(idiq|indefinite[- ]delivery|matoc|satoc|macc|bpa|blanket purchase)\b",re.I)
RC_PROJECT=re.compile(r"\b(construct(ion)?|construction only|renovat\w*|replac\w*|repair|install\w*|upgrade|roof\w*|demoli\w*|build(ing)?|addition|alteration|paving|rehabilitat\w*|modernization)\b",re.I)
def recurrence_label(x,n):
    """What kind of work this was, from the award's own description and type. Only evidence-backed labels; never
    "confirmed upcoming" or "announced" without a linked notice (none are linked yet). One-time construction is never
    described as likely to be re-solicited."""
    d=(x.get("description") or "")+" "+(x.get("award_type") or "")
    if RC_VEHICLE.search(d):
        return["Multiple-order contract (IDIQ, MATOC or BPA): when it ends, the agency may or may not set up a new one. Not confirmed."]
    if RC_SERVICE.search(d) and not re.search(r"construction only",d,re.I):
        return["Recurring maintenance or service: this kind of work is often competed again when the contract ends. Not confirmed."]
    if RC_PROJECT.search(d):
        return["One-time construction project: finished work isn't usually competed again. Useful mainly to see who wins this work and at what size."]
    return["Not enough information to say whether this work recurs."]

RC_STOP=set("the and for with from this that work project services service contract building bldg repair repairs replace replacement construction department office agency of to at in on".split())
def rc_followons(w,opps):
    """Notices in the company's list that may be the follow-on to a watched contract: same NAICS, same buying office
    (words of the sub-agency in the notice's agency), and at least two shared words with the award description.
    Labeled possible, never confirmed: an award and a new notice aren't linked in public data."""
    naics=str(w.get("naics") or ""); office=set(re.findall(r"[a-z]{4,}",(w.get("sub_agency") or w.get("agency") or "").lower()))-RC_STOP
    words=set(re.findall(r"[a-z]{4,}",(w.get("description") or "").lower()))-RC_STOP
    out=[]
    for o in opps:
        if naics and (o.naics or "")!=naics:continue
        ag=set(re.findall(r"[a-z]{4,}",(o.agency or "").lower()))
        if office and not (office&ag):continue
        shared=words&set(re.findall(r"[a-z]{4,}",(o.title or "").lower()))
        if len(shared)<2:continue
        out.append({"id":o.id,"title":o.title,"posted":(o.sam_posted_date or "")[:10],"due":o.due_date or "","shared_words":sorted(shared)[:6]})
    return out[:5]

@app.get("/api/recompetes/watch")
def rc_watch_list(request:Request):
    u=gu(request);se=SessionLocal()
    try:
        ws=se.query(WatchedRecompete).filter(WatchedRecompete.company_id==u["company_id"]).order_by(WatchedRecompete.created_at).all()
        opps=se.query(Opportunity.id,Opportunity.title,Opportunity.agency,Opportunity.naics,Opportunity.sam_posted_date,Opportunity.due_date).filter(Opportunity.company_id==u["company_id"]).all() if ws else []
        return[{"award_id":w.award_id,**(w.data or {}),"watched_at":w.created_at.isoformat() if w.created_at else None,"possible_followons":rc_followons(w.data or {},opps)} for w in ws]
    finally:se.close()

class RcWatch(BaseModel):
    award_id:str;data:Optional[dict]=None

@app.post("/api/recompetes/watch")
def rc_watch_add(w:RcWatch,request:Request):
    u=gu(request);se=SessionLocal()
    try:
        aid=w.award_id.strip()[:80]
        if not aid:raise HTTPException(400,"Missing award")
        keep={k:(w.data or {}).get(k) for k in ("incumbent","agency","sub_agency","value","end_date","state","naics","description","usaspending_url")}
        ex=se.query(WatchedRecompete).filter(WatchedRecompete.company_id==u["company_id"],WatchedRecompete.award_id==aid).first()
        if not ex:
            if se.query(WatchedRecompete).filter(WatchedRecompete.company_id==u["company_id"]).count()>=200:raise HTTPException(400,"You can watch up to 200 contracts")
            se.add(WatchedRecompete(id=uuid.uuid4().hex[:12],company_id=u["company_id"],award_id=aid,data=keep));se.commit()
        return{"ok":True}
    finally:se.close()

@app.delete("/api/recompetes/watch/{award_id}")
def rc_watch_del(award_id:str,request:Request):
    u=gu(request);se=SessionLocal()
    try:
        se.query(WatchedRecompete).filter(WatchedRecompete.company_id==u["company_id"],WatchedRecompete.award_id==award_id).delete();se.commit()
        return{"ok":True}
    finally:se.close()

def still_ending(rows,today=None):
    """A saved list is kept up to 7 days: contracts that ended meanwhile drop out and the days left are counted from today."""
    t=today or datetime.utcnow().date();out=[]
    for x in rows or []:
        try:n=(datetime.strptime(x["end_date"][:10],"%Y-%m-%d").date()-t).days
        except(KeyError,TypeError,ValueError):continue
        if n>=0:out.append({**x,"days_out":n,"months_out":round(n/30.4,1)})
    return out

@app.get("/api/recompetes")
async def recompetes(request:Request,size:Optional[str]="fit",where:Optional[str]=None,max_value:Optional[float]=None,min_value:Optional[float]=None,refresh:Optional[bool]=False):
    """size: 'fit' (default, up to 3x bonding), 'custom' (min_value/max_value) or 'any' (no limit, for teaming or subcontracting)."""
    u=gu(request);se=SessionLocal()
    try:
        co=se.query(Company).filter(Company.id==u["company_id"]).first()
        if not co:raise HTTPException(404,"Company not found")
        raw=co.naics if isinstance(co.naics,list) else [x.strip() for x in str(co.naics or "").replace(";",",").split(",")];naics_list=[str(n).strip() for n in (raw or []) if str(n).strip()]
        if not naics_list:return{"recompetes":[],"note":"Add NAICS codes to your company profile to see expiring contracts in your space.","filters":{"naics":[]}}
        invalid=[n for n in naics_list if not re.fullmatch(r"\d{6}",n)]
        valid=[n for n in naics_list if re.fullmatch(r"\d{6}",n)]
        if not valid:return{"recompetes":[],"filters":{"naics":[],"invalid_naics":invalid},"note":"Your NAICS codes need to be 6 digits to search expiring contracts. Check them in your company profile."}
        naics_used=valid[:6];naics_left_out=valid[6:]
        size=(size or "fit").lower()
        lo=float(min_value or 0)
        if size=="any":hi=None
        elif size=="custom":hi=float(max_value) if max_value and max_value>0 else None
        else:size="fit";hi=recompete_cap(co.bonding_capacity or 0)
        my_states=[] if GEO.is_nationwide({"regions":co.regions}) else sorted({r for r in GEO.regions({"regions":co.regions}) if r in FIT.STATES})
        where=(where or ("area" if my_states else "all")).lower()
        if where!="area" or not my_states:where="all"
        states=my_states if where=="area" else []
        filters={"size":size,"min_value":lo,"max_value":hi,"naics":naics_used,"naics_left_out":naics_left_out,"invalid_naics":invalid,"window_months":12,"where":where,"states":states,"my_states":my_states}
        ck="recompete4|"+"|".join(sorted(naics_used))+f"|{int(lo)}-{'inf' if hi is None else int(hi)}|"+",".join(states)
        cached=se.query(EntityCache).filter(EntityCache.cache_key==ck).first()
        if cached and not refresh and cached.fetched_at and (datetime.utcnow()-cached.fetched_at).days<7 and isinstance(cached.payload,dict):
            return{**cached.payload,"recompetes":still_ending(cached.payload.get("recompetes")),"cached":True,"fetched_at":cached.fetched_at.isoformat()}
        today=datetime.utcnow().date();horizon=today+timedelta(days=365)
        async with httpx.AsyncClient(timeout=25) as c:
            bands=await asyncio.gather(*[_fetch_band(c,naics_used,today,a,b,states) for a,b in recompete_bands(lo,hi)])
        if all(b["error"] and not b["rows"] for b in bands):
            return{"recompetes":[],"filters":filters,"note":"Recompete data is temporarily unavailable from USAspending. Try again shortly.","error":True}
        seen=set();recs=[];bad_dates=0
        for b in bands:
            for a in b["rows"]:
                aid=a.get("generated_internal_id") or a.get("Award ID")
                if aid in seen:continue
                seen.add(aid)
                ed=a.get("End Date")
                if not ed:continue
                try:edd=datetime.strptime(ed[:10],"%Y-%m-%d").date()
                except:bad_dates+=1;continue
                try:val=float(a.get("Award Amount") or 0)
                except:val=0
                if val<lo or (hi is not None and val>hi):continue
                if states and (a.get("Place of Performance State Code") or "") not in states:continue
                if today<=edd<=horizon:
                    n=a.get("NAICS") or {}
                    recs.append({"award_id":a.get("Award ID",""),"incumbent":a.get("Recipient Name",""),
                        "agency":a.get("Awarding Agency",""),"sub_agency":a.get("Awarding Sub Agency",""),"value":val,
                        "start_date":a.get("Start Date",""),"end_date":ed[:10],"days_out":(edd-today).days,
                        "months_out":round((edd-today).days/30.4,1),"state":a.get("Place of Performance State Code") or "","naics":n.get("code","") if isinstance(n,dict) else str(n),
                        "description":recompete_description(a.get("Description")),"award_type":a.get("Contract Award Type") or "",
                        "length":contract_length(a.get("Start Date"),ed[:10]),
                        "usaspending_url":f"https://www.usaspending.gov/award/{a['generated_internal_id']}" if a.get("generated_internal_id") else ""})
        recs.sort(key=lambda x:x["end_date"])
        rep=collections.Counter((x["sub_agency"] or x["agency"],x["naics"]) for x in recs)
        for x in recs:
            n=rep[(x["sub_agency"] or x["agency"],x["naics"])]
            x["recurrence"]=recurrence_label(x,n);x["same_office_ending"]=n-1
        retrieval={"scanned":sum(b["scanned"] for b in bands),"complete":all(b["complete"] for b in bands),
            "bands":[{"min":b["lo"],"max":b["hi"],"scanned":b["scanned"],"complete":b["complete"],"error":b["error"]} for b in bands],
            "pages_per_band":RECOMPETE_PAGES,"bad_end_dates":bad_dates}
        payload={"recompetes":recs[:100],"total_found":len(recs),"filters":filters,"retrieval":retrieval}
        import uuid as uu
        if cached:cached.payload=payload;cached.fetched_at=datetime.utcnow()
        else:se.add(EntityCache(id=uu.uuid4().hex[:12],cache_key=ck,payload=payload,fetched_at=datetime.utcnow()))
        se.commit()
        return{**payload,"cached":False}
    finally:se.close()

# AI Chat
@app.post("/api/ask-ai")
async def ask_ai(req:AIChatReq,request:Request):
    u=gu(request);se=SessionLocal()
    try:
        o=se.query(Opportunity).filter(Opportunity.id==req.opportunity_id,Opportunity.company_id==u["company_id"]).first()
        if not o:raise HTTPException(404)
        co=se.query(Company).filter(Company.id==u["company_id"]).first()
        cd=c2d(co) if co else{};od=o2d(o);sc=score(od,cd)
        desc=(o.description_text or "")[:12000]
        pa=se.query(NoticeAnalysis).filter(NoticeAnalysis.notice_id==o.sam_notice_id).order_by(NoticeAnalysis.created_at.desc()).first() if o.sam_notice_id else None
        pa_txt=json.dumps({k:(pa.data or {}).get(k) for k in("summary","requirements","key_dates","not_found","documents")})[:12000] if pa else "Not available"
    finally:se.close()

    ak=env("ANTHROPIC_API_KEY")
    if not ak:raise HTTPException(400,"AI not configured. Add ANTHROPIC_API_KEY to environment.")

    prompt=f"""You are an expert government contracting advisor helping a contractor evaluate a bid opportunity.

Company Profile:
- Name: {cd.get('name','')}
- Services: {', '.join(cd.get('services',[]))}
- Certifications: {', '.join(cd.get('certifications',[])) or 'none listed (do not claim any)'}
- NAICS Codes: {', '.join(cd.get('naics',[]))}
- Bonding: ${cd.get('bonding_capacity',0)/1e6:.1f}M
- Regions: {', '.join(cd.get('regions',[]))}

Opportunity:
- Title: {od.get('title','')}
- Agency: {od.get('agency','')}
- NAICS: {od.get('naics','')}
- Set-Aside: {od.get('set_aside','')}
- Location: {od.get('location','')}
- Value: {('$%.1fM' % (od.get('value',0)/1e6)) if od.get('value') else 'Not listed in the notice'}
- Due Date: {od.get('response_deadline_raw') or od.get('due_date') or 'Not listed'}
- Notice type: {od.get('sam_type','')}
- Scope field: {od.get('scope','') if not str(od.get('scope','')).startswith('http') else 'Description stored separately below'}

Notice description from SAM.gov (may be empty if it could not be retrieved):
{desc or 'Not retrieved'}

Document analysis with sources (may be partial):
{pa_txt}

Fit Score (rule-based profile match, not a win probability): {sc['score']}/100 ({sc['recommendation']})
Reasons: {'; '.join(sc['reasons'])}

Answer the user's question concisely and specifically about this opportunity. Be direct and actionable.
The fit score above is a rule-based match between the company profile and the notice. It is NOT a probability of winning, and you have no data on competing bids, pricing or evaluation results.
Never give odds, percentages or a likelihood of winning, even if asked. If they ask "can we win this?", explain the strengths that help, the gaps or eligibility risks that could hurt, and what they should verify before bidding.
Only state facts that appear in the company profile or opportunity data above. If something is unknown (for example the contract value or bonding requirement), say it is not listed.

User question: {req.question}"""

    try:
        async with httpx.AsyncClient(timeout=30) as c:
            r=await INTEL.ai_post({"model":INTEL.PRIVATE_MODEL,"max_tokens":800,"messages":[{"role":"user","content":prompt}]},u["company_id"],"ask_ai")
            if r.status_code==200:
                txt="".join(b["text"] for b in r.json().get("content",[]) if b.get("type")=="text")
                return{"answer":txt,"score":sc["score"],"recommendation":sc["recommendation"]}
            else:
                raise HTTPException(500,f"AI error: {r.status_code}")
    except HTTPException:raise
    except INTEL.BudgetExceeded as e:raise HTTPException(503 if "turned off" in str(e) else 429,"The AI assistant is turned off." if "turned off" in str(e) else str(e))
    except Exception as e:raise HTTPException(500,f"AI error: {str(e)[:100]}")

# Company
@app.get("/api/company")
def get_co(request:Request):
    u=gu(request);se=SessionLocal()
    try:
        c=se.query(Company).filter(Company.id==u["company_id"]).first()
        if not c:raise HTTPException(404)
        d=c2d(c);k=d.pop("sam_api_key","") or "";d["sam_api_key_set"]=bool(k)   # the key itself never goes to the browser
        d.pop("stripe_customer_id",None);d.pop("stripe_subscription_id",None)
        d.update(plan_info(c));return d
    finally:se.close()

@app.put("/api/company")
def upd_co(data:CompanyUpd,request:Request,bg:BackgroundTasks):
    u=gu(request);se=SessionLocal()
    try:
        c=se.query(Company).filter(Company.id==u["company_id"]).first()
        if not c:raise HTTPException(404)
        before=sorted(c.naics or []);before_svc=sorted(c.services or [])
        for k,v in data.dict().items():
            if v is None:continue
            if k=="sam_api_key" and not str(v).strip():continue      # the key is never sent to the browser, so a blank field means "keep it"
            if k=="name" and not str(v).strip():raise HTTPException(400,"Company name can't be empty")
            if k=="digest_frequency" and v not in("off","daily","weekly"):raise HTTPException(400,"Digest must be off, daily or weekly")
            if k=="notify_min_score" and not 0<=int(v)<=100:raise HTTPException(400,"Minimum score must be 0 to 100")
            if k=="work_types":
                v=[x for x in v if x in ASSESS.SCOPE_LABEL and x!="unknown"][:12]
            if k=="profile_notes":      # questions answered "I don't know" or "doesn't apply", so they aren't asked again or guessed
                v={**(c.profile_notes or {}),**{a:b for a,b in v.items() if a in("bonding","aggregate","certs","zip","small","size","travel") and b in("unknown","na","")}}
            if k=="business_zip":
                v=str(v).strip()[:5]
                if v and not re.fullmatch(r"\d{5}",v):raise HTTPException(400,"ZIP code must be 5 digits")
            if k=="max_travel_miles":
                v=int(v)
                if not 0<=v<=3000:raise HTTPException(400,"Travel radius must be 0 to 3,000 miles (0 means no limit)")
            if k=="role_pref" and v not in("","prime","sub","both"):raise HTTPException(400,"Choose prime, sub or both")
            if k=="uei":
                v=str(v).strip().upper()
                if v and not re.fullmatch(r"[A-Z0-9]{12}",v):raise HTTPException(400,"A UEI is 12 letters and numbers")
            if k=="cage_code":
                v=str(v).strip().upper()
                if v and not re.fullmatch(r"[A-Z0-9]{5}",v):raise HTTPException(400,"A CAGE code is 5 letters and numbers")
            if k=="website":
                v=str(v).strip()[:200]
                if v and not re.match(r"^(https?://)?[\w.-]+\.[a-z]{2,}(/.*)?$",v,re.I):raise HTTPException(400,"Enter a website like example.com")
            if k=="clear_small_business":
                if v:c.small_business=None
                continue
            if k in("aggregate_bonding","pref_min_value","pref_max_value","bonding_capacity") and v is not None and float(v)<0:raise HTTPException(400,"Amounts can't be negative")
            setattr(c,k,v)
        c.updated_at=datetime.utcnow();se.commit()
        rematch=(sorted(c.naics or [])!=before or sorted(c.services or [])!=before_svc) and (c.naics or c.services) and check_sub(c)
        if rematch:bg.add_task(match_one_company,c.id,"profile_change")
        d=c2d(c);k=d.pop("sam_api_key","") or "";d["sam_api_key_set"]=bool(k);d.pop("stripe_customer_id",None);d.pop("stripe_subscription_id",None)
        d["rematching"]=bool(rematch)   # new trades or codes: new notices are being looked up now; other changes apply on the next page load
        return d
    finally:se.close()

# Opportunities
@app.get("/api/links/mine")
def my_link(request:Request,opp:str):
    """The exact email link for one of the signed-in company's own opportunities (used by the verification checks)."""
    from app import links as LINKS
    u=gu(request);se=SessionLocal()
    try:
        o=se.query(Opportunity).filter(Opportunity.company_id==u["company_id"],Opportunity.id==opp).first()
        if not o:raise HTTPException(404,"Not found")
        return{"url":LINKS.opp_link(u["company_id"],o2d(o)),"settings_url":LINKS.settings_link(u["company_id"])}
    finally:se.close()

@app.get("/api/links/resolve")
def resolve_link(request:Request,opp:str="",n:str="",c:str="",s:str="",view:str="",d:str=""):
    """Where an email link should take the signed-in user. Never returns anything about another company:
    for a link meant for a different account it says only that, plus the signed-in company's own name."""
    from app import links as LINKS
    u=gu(request);se=SessionLocal()
    try:
        mine=se.get(Company,u["company_id"]);me={"signed_in_as":mine.name if mine else ""}
        if view:
            if view!="settings":return{"status":"invalid",**me}
            if c and not LINKS.verify_view("settings",c,s):return{"status":"invalid",**me}
            if c and c!=u["company_id"]:return{"status":"wrong_account",**me}
            return{"status":"ok","view":"settings",**me}
        if not opp:return{"status":"invalid",**me}
        if c or s:                                   # signed email link
            if not(c and LINKS.verify_opp(c,opp,n,s)):return{"status":"invalid",**me}
            if c!=u["company_id"]:return{"status":"wrong_account",**me}
        q=se.query(Opportunity).filter(Opportunity.company_id==u["company_id"])
        o=q.filter(Opportunity.id==opp).first();moved=False
        if not o and n:
            o=q.filter(Opportunity.sam_notice_id==n).order_by(Opportunity.created_at.desc()).first();moved=bool(o)
        if not o:return{"status":"removed",**me}
        due=(o.due_date or"")[:10];closed=bool(due) and due<date.today().isoformat()
        changed={"due_date":due} if d and due and d[:10]!=due else{}
        return{"status":"closed" if closed else "ok","id":o.id,"moved":moved,"changed":changed,"due_date":due,**me}
    finally:se.close()

@app.get("/api/opportunities")
def list_opps(request:Request):
    u=gu(request);se=SessionLocal()
    try:
        c=se.query(Company).filter(Company.id==u["company_id"]).first();cd=c2d(c) if c else{}
        opps=se.query(Opportunity).filter(Opportunity.company_id==u["company_id"]).all()
        merged={}
        for o in opps:
            if o.superseded_by:merged.setdefault(o.superseded_by,[]).append(o.id)
        nids=[o.sam_notice_id for o in opps if o.sam_notice_id and not o.superseded_by]
        pubs={}
        for a in se.query(NoticeAnalysis).filter(NoticeAnalysis.notice_id.in_(nids)).order_by(NoticeAnalysis.created_at).all() if nids else []:
            pubs[a.notice_id]=a
        comps={c.opportunity_id:c for c in se.query(CompanyAnalysis).filter(CompanyAnalysis.company_id==u["company_id"]).all()}
        info=notice_info(se,[o.sam_notice_id for o in opps if o.source=="sam.gov"])
        from app import sync as SYNC
        cov=SYNC.covered_naics(se)   # NAICS codes today's file was imported for (None = every notice stored)
        texts=notice_texts(se,[o for o in opps if not o.superseded_by])
        official=SOURCES.official_matches(se,[o for o in opps if not o.superseded_by])
        out=[]
        for o in opps:
            if o.superseded_by:continue
            d=o2d(o);d.update(score(d,cd));d["stage"]=stage_info(d);d["merged_ids"]=merged.get(o.id,[])
            ni=info.get(o.sam_notice_id) or {}
            if o.source!="sam.gov":d["sam_active"]=True
            elif ni:d["sam_active"]=ni["active"]
            else:d["sam_active"]=not (o.sam_notice_id and (cov is None or (cov and SYNC._naics_match(o.naics or "",cov))))
            d["geo"]=GEO.geo_class(ni.get("state") or o.location,cd,ni.get("country",""))
            d["deadline_raw"]=ni.get("raw") if ni.get("raw") and ni.get("due")==(o.due_date or "") else ""
            d["expired"]=bool(o.due_date) and (o.due_date or "")[:10]<BUCKETS.today_et()
            pa=pubs.get(o.sam_notice_id)
            if pa and pa.data:
                mags=[r for r in pa.data.get("requirements",[]) if r.get("category")=="magnitude"]
                d["ai"]={"display_title":pa.data.get("display_title"),"what":(pa.data.get("summary") or {}).get("what"),
                    "magnitude":mags[0]["text"] if mags else None,"status":pa.status}
            ca=comps.get(o.id)
            if ca and ca.data:d.setdefault("ai",{}).update(verdict=ca.data.get("verdict"),headline=ca.data.get("headline"))
            if not d.get("pop_country"):d["pop_country"]=ni.get("country") or ""
            d["rec"]=rec_cached(d,cd,pa.data if pa and pa.data else None,ca.data if ca and ca.data else None,text=texts.get(o.id) or "")
            d["origin"]=SOURCES.origin(o.source);d["prov"]=SOURCES.field_sources(d);d["official"]=official.get(o.id)
            d["base_bucket"]=BUCKETS.base_bucket(d);d["bucket"]=BUCKETS.bucket(d);d["insight_group"]=BUCKETS.insight_group(d)
            if d["bucket"]=="review":d["rec"]["focus"]=FOCUS.focus(d["rec"],d,cd)
            d.pop("_text",None);out.append(d)
        return FOCUS.mark_start(sorted(out,key=REC.sort_key))
    finally:se.close()

@app.get("/api/summary")
def opp_summary(request:Request):
    """The counts every page shows, from the same definition (app/buckets.py)."""
    return BUCKETS.summary(list_opps(request))

@app.post("/api/opportunities")
def create_opp(data:OppCreate,request:Request):
    u=gu(request);se=SessionLocal()
    try:
        dup=se.query(Opportunity).filter(Opportunity.company_id==u["company_id"],Opportunity.source=="manual",Opportunity.title==data.title,Opportunity.due_date==data.due_date,Opportunity.created_at>=datetime.utcnow()-timedelta(seconds=20)).first()
        if dup:                                                    # the same form sent twice
            c=se.query(Company).filter(Company.id==u["company_id"]).first();return{**o2d(dup),**score(o2d(dup),c2d(c) if c else{})}
        o=Opportunity(id=f"opp-{uuid.uuid4().hex[:16]}",company_id=u["company_id"],**{k:v for k,v in data.dict().items() if k not in("due_time","due_zone")},response_deadline_raw=ROWN.raw_deadline(data.due_date,data.due_time or"",data.due_zone or"") or None,source="manual")
        se.add(o);se.commit()
        c=se.query(Company).filter(Company.id==u["company_id"]).first()
        return{**o2d(o),**score(o2d(o),c2d(c) if c else{})}
    finally:se.close()

IMPORT_COLS={"title":("title","name","project","opportunity","bid title","solicitation title","description of work"),
             "agency":("agency","owner","buyer","department","issuing agency","organization"),
             "sol":("solicitation","solicitation number","sol","bid number","rfp number","ifb number","number","reference"),
             "due_date":("due","due date","deadline","closing date","close date","bid date","response date","opening date"),
             "location":("location","state","place","place of performance","city","county"),
             "naics":("naics","naics code"),"value":("value","estimate","estimated value","amount","budget"),
             "set_aside":("set-aside","set aside","setaside","certification"),"scope":("scope","description","details","notes","summary")}
def _import_date(v):
    v=(v or "").strip()
    if not v:return "",None
    for fmt in("%Y-%m-%d","%m/%d/%Y","%m/%d/%y","%B %d, %Y","%b %d, %Y","%m-%d-%Y"):
        try:return datetime.strptime(v.split("T")[0].split(" ")[0] if fmt in("%Y-%m-%d","%m/%d/%Y","%m/%d/%y","%m-%d-%Y") else v,fmt).date().isoformat(),None
        except Exception:pass
    return "",f"couldn't read the date \"{v[:30]}\""
def _cell_safe(v):
    """Spreadsheet formula injection: a cell that starts with =, +, -, @, tab or carriage return could run as a formula
    when opened in Excel. Imported text keeps its words but loses that leading character (plain numbers are kept)."""
    v=str(v or "")
    while v and (v[0] in "=@\t\r" or (v[0] in "+-" and not re.fullmatch(r"[+-]?[\d.,]+",v))):
        v=v[1:].lstrip()
    return v.replace("\x00","")[:4000]
def _csv_out(v):
    v="" if v is None else str(v)
    return "'"+v if v[:1] in ("=","+","-","@","\t","\r") else v
def parse_import(text):
    """Rows from a CSV the contractor already has (a state or local bid list, a GC's list). Columns are matched by
    their header names; nothing is guessed from position. Returns (rows, header mapping)."""
    import csv,io
    rd=csv.reader(io.StringIO(text.lstrip("\ufeff")))
    hdr=next(rd,None) or []
    norm=[re.sub(r"\s+"," ",h.strip().lower()) for h in hdr]
    mp={}
    for k,names in IMPORT_COLS.items():
        for i,h in enumerate(norm):
            if h in names and k not in mp:mp[k]=i
    rows=[]
    for n,r in enumerate(rd,start=2):
        if not any(c.strip() for c in r):continue
        g=lambda k:_cell_safe(r[mp[k]].strip() if k in mp and mp[k]<len(r) else "")
        rows.append({"row":n,**{k:g(k) for k in IMPORT_COLS}})
        if len(rows)>=500:break
    return rows,{k:hdr[i] for k,i in mp.items()}

class ImportReq(BaseModel):
    csv:str;dry_run:Optional[bool]=False;filename:Optional[str]=None

@app.post("/api/opportunities/import")
def import_opps(req:ImportReq,request:Request):
    """Add opportunities from a CSV. Each row is checked; rows already in the list (same solicitation number, or same
    title and agency) are skipped, and every skipped or rejected row is reported with its row number."""
    u=gu(request)
    if len(req.csv)>2_000_000:raise HTTPException(413,"That file is too large. Import up to 500 rows at a time.")
    rows,mp=parse_import(req.csv)
    if "title" not in mp:raise HTTPException(400,"No title column found. Name one column Title (or Project, or Opportunity).")
    se=SessionLocal()
    try:
        have=se.query(Opportunity.title,Opportunity.agency,Opportunity.sam_sol_number).filter(Opportunity.company_id==u["company_id"]).all()
        keyset={("sol",(x.sam_sol_number or "").strip().lower()) for x in have if x.sam_sol_number}|{("ta",(x.title or "").strip().lower(),(x.agency or "").strip().lower()) for x in have}
        out={"added":0,"duplicates":[],"errors":[],"columns":mp,"rows":len(rows),"preview":[]}
        for r in rows:
            if not r["title"]:out["errors"].append({"row":r["row"],"error":"no title"});continue
            due,err=_import_date(r["due_date"])
            if err:out["errors"].append({"row":r["row"],"error":err});continue
            k1=("sol",r["sol"].lower()) if r["sol"] else None;k2=("ta",r["title"].lower(),r["agency"].lower())
            if (k1 and k1 in keyset) or k2 in keyset:out["duplicates"].append({"row":r["row"],"title":r["title"][:80]});continue
            try:val=float(re.sub(r"[^0-9.]","",r["value"]) or 0)
            except Exception:val=0.0
            naics=r["naics"] if re.fullmatch(r"\d{6}",r["naics"] or "") else ""
            if len(out["preview"])<5:out["preview"].append({"row":r["row"],"title":r["title"][:120],"agency":r["agency"][:80],"due_date":due,"location":r["location"][:60]})
            if not req.dry_run:
                se.add(Opportunity(id=f"opp-{uuid.uuid4().hex[:16]}",company_id=u["company_id"],title=r["title"][:300],agency=r["agency"][:200],naics=naics,
                                   location=r["location"][:100],due_date=due,value=val,set_aside=r["set_aside"][:60],scope=r["scope"][:4000],source=("csv:"+re.sub(r"[^A-Za-z0-9 ._-]","",req.filename or "")[:50]).rstrip(":"),sam_sol_number=r["sol"][:80] or None))
            if k1:keyset.add(k1)
            keyset.add(k2);out["added"]+=1
        if not req.dry_run:se.commit()
        out["dry_run"]=bool(req.dry_run)
        return out
    finally:se.close()

@app.put("/api/opportunities/{oid}")
def update_opp(oid:str,data:OppUpdate,request:Request):
    u=gu(request);se=SessionLocal()
    try:
        o=se.query(Opportunity).filter(Opportunity.id==oid,Opportunity.company_id==u["company_id"]).first()
        if not o:raise HTTPException(404)
        if data.status is not None:
            if data.status not in("new","pursuing","submitted","passed","won","lost"):raise HTTPException(400,"Unknown status")
            prev=o.status or "new";o.status=data.status
            if data.status=="submitted" and not getattr(o,"submitted_at",None) and data.submitted_at is None:o.submitted_at=BUCKETS.today_et()
            o.outcome=data.status if data.status in("won","lost") else None      # the outcome always follows the pipeline status
            if prev in("submitted","won","lost") and data.status in("new","pursuing","passed"):
                # moved back before submission (a correction): the proposal goes back to draft; its submission record is kept for history
                from app.database import Proposal
                for pr in se.query(Proposal).filter(Proposal.company_id==u["company_id"],Proposal.opportunity_id==o.id,Proposal.status=="submitted").all():pr.status="draft"
        if data.submitted_at is not None:
            if data.submitted_at and not re.fullmatch(r"\d{4}-\d{2}-\d{2}",data.submitted_at):raise HTTPException(400,"Submission date must be YYYY-MM-DD")
            o.submitted_at=data.submitted_at or None
        if data.bid_amount is not None:
            if data.bid_amount<0:raise HTTPException(400,"Bid amount can't be negative")
            o.bid_amount=data.bid_amount or None
        if data.submission_ref is not None:o.submission_ref=data.submission_ref.strip()[:200] or None
        if data.notes is not None:o.notes=data.notes
        if data.owner is not None:
            if data.owner and not se.query(User).filter(User.id==data.owner,User.company_id==u["company_id"]).first():raise HTTPException(400,"That person is not on your team")
            o.owner=data.owner or None
        if data.outcome is not None and data.status is None:
            if data.outcome not in("","won","lost"):raise HTTPException(400,"Outcome is won or lost")
            o.outcome=data.outcome or None
            if data.outcome:o.status=data.outcome
        if data.outcome_value is not None:
            if data.outcome_value<0:raise HTTPException(400,"Award amount can't be negative")
            o.outcome_value=data.outcome_value
        if data.outcome_notes is not None:o.outcome_notes=data.outcome_notes.strip()[:4000] or None
        if data.value is not None and data.value!=(o.value or 0):
            fs_=dict(o.field_sources or {});fs_["value"]={"k":"manual","was":(fs_.get("value") or {}).get("was",o.value or 0),"at":datetime.utcnow().isoformat(timespec="seconds")}
            o.value=data.value;o.field_sources=fs_          # the company's own number never keeps the SAM.gov label
        se.commit();return o2d(o)
    finally:se.close()

class OfficialReq(BaseModel):
    action:str;fields:list[str]=[]
@app.post("/api/opportunities/{oid}/official")
def official_fields(oid:str,data:OfficialReq,request:Request):
    """For a record the contractor added that shares a solicitation number with an official notice: use the official value
    for chosen fields, or go back to their own. Either way both values and their sources are kept."""
    u=gu(request);se=SessionLocal()
    try:
        o=se.query(Opportunity).filter(Opportunity.id==oid,Opportunity.company_id==u["company_id"]).first()
        if not o:raise HTTPException(404)
        if data.action=="restore":done=SOURCES.restore_yours(o,data.fields)
        elif data.action=="use":
            m=SOURCES.official_matches(se,[o]).get(o.id)
            if not m:raise HTTPException(404,"No matching SAM.gov notice is stored")
            done=SOURCES.use_official(o,m,data.fields)
        else:raise HTTPException(400,"action must be use or restore")
        se.commit();return{"changed":done}
    finally:se.close()

@app.delete("/api/opportunities/{oid}")
def del_opp(oid:str,request:Request):
    u=gu(request);se=SessionLocal()
    try:
        o=se.query(Opportunity).filter(Opportunity.id==oid,Opportunity.company_id==u["company_id"]).first()
        if not o:raise HTTPException(404)
        from app.database import Proposal,OppDocument
        if se.query(Proposal).filter(Proposal.company_id==u["company_id"],Proposal.opportunity_id==oid).first():raise HTTPException(409,"This contract has a proposal. Pass on it instead, so your writing isn't lost.")
        se.query(OppDocument).filter(OppDocument.company_id==u["company_id"],OppDocument.opportunity_id==oid).delete()
        se.delete(o);se.commit();return{"deleted":True}
    finally:se.close()

# Analytics
@app.get("/api/analytics")
def analytics(request:Request):
    u=gu(request);se=SessionLocal()
    try:
        c=se.query(Company).filter(Company.id==u["company_id"]).first();cd=c2d(c) if c else{}
        opps=se.query(Opportunity).filter(Opportunity.company_id==u["company_id"]).all()
        total=len(opps);by_status={};by_outcome={};pipeline_value=0;wv=0
        for o in opps:
            st=o.status or"new";oc=o.outcome or(st if st in("won","lost")else"")   # the pipeline's Won/Lost status is the outcome
            by_status[st]=by_status.get(st,0)+1
            if oc:by_outcome[oc]=by_outcome.get(oc,0)+1
            if st=="pursuing":pipeline_value+=o.value or 0
            if oc=="won":wv+=o.outcome_value or o.value or 0
        scored=[score(o2d(o),cd) for o in opps]
        pursue=sum(1 for s in scored if s["recommendation"]=="PURSUE")
        review=sum(1 for s in scored if s["recommendation"]=="REVIEW")
        potential_value=sum((o.value or 0) for o,s in zip(opps,scored) if s["recommendation"]=="PURSUE")
        won=by_outcome.get("won",0);lost=by_outcome.get("lost",0)
        wr=round(won/(won+lost)*100) if(won+lost)>0 else 0
        return{"total":total,"by_status":by_status,"by_outcome":by_outcome,"pursue":pursue,"review":review,"total_pipeline_value":pipeline_value,"potential_value":potential_value,"won_value":wv,"win_rate":wr,"won":won,"lost":lost,"submitted":by_status.get("submitted",0)}
    finally:se.close()

# SAM
@app.post("/api/sam-refresh")
async def sam_refresh(req:SAMReq,request:Request):
    """Manual 'Check SAM.gov': match the latest central copy of SAM.gov data to this company now.
    Customers don't need their own SAM.gov key. If the central copy is more than a day old and no download
    ran in the last hour, a fresh download is started first."""
    from app import sync as SYNC
    u=gu(request);se=SessionLocal()
    try:
        h=SYNC.health(se)
        recent=se.query(SYNC.SyncRun).filter(SYNC.SyncRun.kind=="extract",SYNC.SyncRun.started_at>=datetime.utcnow()-timedelta(hours=1)).first()
        if (h["hours_since_success"] is None or h["hours_since_success"]>24) and not recent:
            se.close();await SYNC.run_extract_sync("manual");se=SessionLocal();h=SYNC.health(se)
        totals=await run_matching(se,trigger="manual",company_ids={u["company_id"]})
        st=se.query(IngestStatus).filter(IngestStatus.company_id==u["company_id"]).first()
        c=(st.last_counts if st else {}) or {}
        msg=None
        if h["last_success_at"] is None:msg="ConstructBid couldn't download SAM.gov data yet. The team has been alerted."
        elif h["stale_for_customers"]:msg=f"SAM.gov data was last updated {int(h['hours_since_success'])} hours ago. The team has been alerted."
        return{"fetched":c.get("candidates",0),"added":c.get("added",0),"updated":c.get("updated",0),"message":msg,"data_as_of":h["last_success_at"]}
    finally:se.close()

class GeoReq(BaseModel):
    scope:str

@app.get("/api/settings/geo")
def get_geo(request:Request):
    u=gu(request);se=SessionLocal()
    try:
        c=se.query(Company).filter(Company.id==u["company_id"]).first();cd=c2d(c) if c else{}
        st=se.get(CompanySetting,u["company_id"])
        return{"scope":geo_scope(se,cd),"saved":bool(st and st.geo_scope),"default":default_scope(cd),"nationwide_coverage":GEO.is_nationwide(cd),
               "options":[{"value":k,"label":GEO.SCOPE_LABELS[k]} for k in GEO.SCOPES],"regions":GEO.regions(cd)}
    finally:se.close()

@app.put("/api/settings/geo")
def put_geo(req:GeoReq,request:Request):
    """Save which part of the country a company sees by default and is alerted about. Fit Scores are unchanged."""
    if req.scope not in GEO.SCOPES:raise HTTPException(400,"Unknown setting")
    u=gu(request);se=SessionLocal()
    try:
        st=se.get(CompanySetting,u["company_id"]) or CompanySetting(company_id=u["company_id"])
        st.geo_scope=req.scope;st.updated_at=datetime.utcnow();se.merge(st);se.commit()
        return{"scope":req.scope}
    finally:se.close()
@app.get("/api/data-status")
def data_status(request:Request):
    """Freshness of SAM.gov data for the signed-in customer. No error details or credentials."""
    from app import sync as SYNC
    gu(request);se=SessionLocal()
    try:
        h=SYNC.health(se)
        return{"last_success_at":h["last_success_at"],"hours_since_success":h["hours_since_success"],"stale":h["stale_for_customers"]}
    finally:se.close()

@app.get("/api/health/sync")
def sync_health_public():
    """For an external uptime monitor: 200 when SAM.gov data is fresh, 503 when stale. No details."""
    from app import sync as SYNC
    from starlette.responses import JSONResponse
    se=SessionLocal()
    try:
        h=SYNC.health(se);ok=not h["stale_for_admin"]
        return JSONResponse({"ok":ok,"hours_since_success":h["hours_since_success"]},status_code=200 if ok else 503)
    finally:se.close()

def _require_admin(request):
    u=gu(request);se=SessionLocal()
    try:
        us=se.query(User).filter(User.id==u["user_id"]).first()
        admins={e.strip().lower() for e in os.environ.get("ADMIN_EMAILS","").split(",") if e.strip()}
        if not us or us.email.lower() not in admins:raise HTTPException(403,"Admins only")
        return us
    finally:se.close()

@app.get("/api/admin/health")
async def admin_health(request:Request):
    _require_admin(request)
    from app import sync as SYNC
    from app.database import AdminAlert,PublicNotice
    se=SessionLocal()
    try:
        h=await SYNC.watchdog(se)
        runs=se.query(SYNC.SyncRun).order_by(SYNC.SyncRun.started_at.desc()).limit(30).all()
        alerts=se.query(AdminAlert).order_by(AdminAlert.created_at.desc()).limit(20).all()
        comps=[]
        for c in se.query(Company).all():
            st=se.query(IngestStatus).filter(IngestStatus.company_id==c.id).first()
            n=se.query(Opportunity).filter(Opportunity.company_id==c.id,Opportunity.superseded_by.is_(None)).count()
            newest=se.query(Opportunity.created_at).filter(Opportunity.company_id==c.id).order_by(Opportunity.created_at.desc()).first()
            lsa=st.last_success_at if st else None
            cs=se.get(CompanySync,c.id)
            comps.append({"id":c.id,"name":(c.name or "").strip(),"plan":c.plan_status,"access":ACCESS.access_state(c,se),"naics":c.naics or [],
                "matching_paused_since":cs.paused_since.isoformat() if cs and cs.paused_since else None,"opportunities":n,
                "newest_opportunity_at":newest[0].isoformat() if newest and newest[0] else None,
                "last_match_at":lsa.isoformat() if lsa else None,"last_error":st.last_error if st else None,"last_counts":st.last_counts if st else None,
                "affected":(not lsa) or (datetime.utcnow()-lsa).total_seconds()>36*3600 or not c.naics})
        start=datetime.utcnow().replace(day=1,hour=0,minute=0,second=0,microsecond=0)
        usage=se.query(AIUsage).filter(AIUsage.created_at>=start).all()
        return{"health":h,"public_notices":{"total":se.query(PublicNotice).count(),"active":se.query(PublicNotice).filter(PublicNotice.active!="No").count()},
            "runs":[{"kind":r.kind,"trigger":r.trigger,"status":r.status,"started_at":r.started_at.isoformat(),"finished_at":r.finished_at.isoformat() if r.finished_at else None,
                "counts":r.counts,"error":(r.error_kind+": "+(r.error_detail or "")) if r.error_kind else None,"attempts":r.attempts} for r in runs],
            "alerts":[{"kind":a.kind,"message":a.message,"at":a.created_at.isoformat(),"delivered":a.delivered} for a in alerts],
            "companies":comps,
            "ai":{"month_cost_usd":round(sum(x.cost_usd for x in usage),4),"budget_usd":INTEL.MONTHLY_BUDGET,
                "by_kind":{k:{"calls":sum(1 for x in usage if x.kind==k),"cost_usd":round(sum(x.cost_usd for x in usage if x.kind==k),4),
                    "avg_in":int(sum(x.input_tokens for x in usage if x.kind==k)/max(1,sum(1 for x in usage if x.kind==k))),
                    "avg_out":int(sum(x.output_tokens for x in usage if x.kind==k)/max(1,sum(1 for x in usage if x.kind==k)))} for k in {x.kind for x in usage}}},
            "alerting":{"email_configured":bool(os.environ.get("RESEND_API_KEY") and os.environ.get("ADMIN_ALERT_EMAIL")),"scheduler_on":background_jobs_enabled() or os.environ.get("SYNC_SCHEDULER","")=="1"}}
    finally:se.close()

class AccessReq(BaseModel):
    complimentary:bool;note:Optional[str]="";days:Optional[int]=None   # days: complimentary for N days from now; none = no end date

@app.put("/api/admin/companies/{cid}/access")
async def admin_set_access(cid:str,req:AccessReq,request:Request):
    """Grant or remove complimentary access (internal accounts, partners, approved exceptions). Admins only."""
    us=_require_admin(request);se=SessionLocal()
    try:
        c=se.get(Company,cid)
        if not c:raise HTTPException(404,"Company not found")
        was=check_sub(c)
        ca=se.get(CompanyAccess,cid)
        if not ca:ca=CompanyAccess(company_id=cid,granted_at=datetime.utcnow());se.add(ca)
        if req.days is not None and not (1<=req.days<=366):raise HTTPException(400,"days must be 1 to 366")
        ca.complimentary=req.complimentary;ca.note=(req.note or "")[:200];ca.granted_by=us.email;ca.updated_at=datetime.utcnow()
        ca.expires_at=(datetime.utcnow()+timedelta(days=req.days)) if (req.complimentary and req.days) else None
        se.commit();se.refresh(c);now=check_sub(c)
        if now and not was:asyncio.create_task(match_one_company(cid,"complimentary_granted"))
        return{"company_id":cid,"complimentary":ca.complimentary,"note":ca.note,"expires_at":ca.expires_at.isoformat() if ca.expires_at else None,"access":ACCESS.access_state(c)}
    finally:se.close()

@app.get("/api/admin/email/status")
async def admin_email_status(request:Request):
    _require_admin(request);se=SessionLocal()
    try:
        since=datetime.utcnow()-timedelta(days=7)
        rows=se.query(EmailLog).filter(EmailLog.created_at>=since).all()
        from collections import Counter as _C
        return{"mode":EMAIL.mode(),"test_addresses":sorted(EMAIL.mask(a) for a in EMAIL.test_addresses()),"from":EMAIL.sender(),
               "reply_to":EMAIL.reply_to(),"key_configured":bool(os.environ.get("RESEND_API_KEY")),
               "webhook_configured":bool(await EMAIL.webhook_secret()),"webhook_url":os.environ.get("RESEND_WEBHOOK_URL",""),"last_7_days":dict(_C(r.status for r in rows))}
    finally:se.close()

@app.get("/api/admin/email/log")
def admin_email_log(request:Request,limit:int=100):
    _require_admin(request);se=SessionLocal()
    try:
        return[{"at":r.created_at.isoformat(),"kind":r.kind,"company_id":r.company_id,"to":r.to_masked,"subject":r.subject,"status":r.status,
                "detail":r.detail,"mode":r.mode} for r in se.query(EmailLog).order_by(EmailLog.created_at.desc()).limit(max(1,min(limit,500))).all()]
    finally:se.close()

class EmailTestReq(BaseModel):
    kind:str;to:str;company_id:Optional[str]=None

@app.post("/api/admin/email/test")
async def admin_email_test(req:EmailTestReq,request:Request):
    """Render a real email from a company's real data and send it ONLY to an approved test address (any mode)."""
    us=_require_admin(request)
    if req.to.strip().lower() not in EMAIL.test_addresses():raise HTTPException(400,"Not an approved test address (CUSTOMER_EMAIL_TEST_ADDRESSES)")
    se=SessionLocal()
    try:
        comp=se.get(Company,req.company_id or us.company_id)
        if not comp:raise HTTPException(404,"Company not found")
        cd=c2d(comp);k=req.kind
        if k=="onboarding":st=await send_onboarding(comp.name,us.name or "",req.to,comp.id,test=True)
        elif k=="weekly":st=await send_weekly_report(se,comp,cd,test_to=req.to)
        elif k in("notification","digest"):
            today=date.today().isoformat()
            opps=[o2d(o)|score(o2d(o),cd) for o in se.query(Opportunity).filter(Opportunity.company_id==comp.id).all() if (o.due_date or "")>=today]
            opps=sorted(opps,key=lambda x:-x["score"])[:5 if k=="notification" else 12]
            if not opps:raise HTTPException(400,"This company has no open opportunities to show")
            st=await (send_notif(cd,opps,test_to=req.to) if k=="notification" else send_opportunity_digest(cd,opps,"Daily Digest",test_to=req.to,test_preview=True))
        else:raise HTTPException(400,"kind must be notification, onboarding, digest or weekly")
        return{"kind":k,"to":EMAIL.mask(req.to),"status":st}
    finally:se.close()

OUTAGE_CREDIT_COMPANIES=[c.strip() for c in os.environ.get("OUTAGE_CREDIT_COMPANIES","co-47174cf3,co-5ee82118,co-f462e76e,co-e2654562").split(",") if c.strip()]

def outage_facts(se,comp,cd):
    """Real numbers and the account's verified timeline for the recovery email, computed at send time."""
    soon=(date.today()+timedelta(days=3)).isoformat();two=(date.today()+timedelta(days=14)).isoformat();scope_=geo_scope(se,cd)
    rank={"in_area":0,"adjacent":1,"unknown":2,"outside":3};opp=[];first=None
    for o in se.query(Opportunity).filter(Opportunity.company_id==comp.id).all():
        if o.source=="sam.gov" and o.created_at and o.created_at<datetime(2026,12,15) and (first is None or o.created_at<first):first=o.created_at
        if (o.due_date or "")<soon:continue
        g=GEO.geo_class(o.location,cd)
        if not GEO.visible(scope_,g):continue
        d=o2d(o);d.update(score(d,cd));d["_geo"]=rank.get(g,2);d["_practical"]=FIT.assess(d,cd)["practical"];opp.append(d)
    opp.sort(key=lambda x:(not x["_practical"],x["_geo"] if scope_!="nationwide" else 0,-x["score"]))
    signed=(comp.created_at or datetime.utcnow()).date();trial=(comp.trial_ends_at or comp.created_at or datetime.utcnow()).date()
    return{"open":len(opp),"due_14":sum(1 for o in opp if o["due_date"]<=two),"top":[o for o in opp if o["score"]>=60 and not FIT.assess(o,cd)["flags"]["disq"] and o["due_date"]<=(date.today()+timedelta(days=120)).isoformat() and TPL.readable_title(o["title"])][:3],
           "signed_up":signed,"trial_end":trial,"first_match":first.date() if first else None,
           "situation":TPL.outage_situation(signed,trial,first.date() if first else None)}

class OutageSendReq(BaseModel):
    company_id:str;test_to:Optional[str]=None;force:Optional[bool]=False

@app.post("/api/admin/outage-credit/send")
async def admin_outage_send(req:OutageSendReq,request:Request):
    """Send one approved account its recovery email. Goes through the customer email switch; a test_to address must be an
    approved test address. Real sends happen once per account (force to resend after a failure)."""
    _require_admin(request)
    if req.company_id not in OUTAGE_CREDIT_COMPANIES:raise HTTPException(400,"Not an approved outage-credit account")
    if req.test_to and req.test_to.strip().lower() not in EMAIL.test_addresses():raise HTTPException(400,"Not an approved test address")
    se=SessionLocal()
    try:
        comp=se.get(Company,req.company_id)
        if not comp:raise HTTPException(404,"Company not found")
        cd=c2d(comp);us=se.query(User).filter(User.company_id==comp.id).order_by(User.created_at).first()
        oc=se.get(OutageCredit,comp.id)
        if not req.test_to and oc and oc.status in("sent","delivered") and not req.force:raise HTTPException(409,"Already sent to this account")
        subj,html,txt=TPL.outage_credit(cd,(us.name if us else "") or "",outage_facts(se,comp,cd))
        to=req.test_to or (us.email if us else "")
        st=await EMAIL.send_customer("outage_credit",to,subj,html,txt,comp.id,test=bool(req.test_to))
        row=se.query(EmailLog).filter(EmailLog.company_id==comp.id,EmailLog.kind=="outage_credit").order_by(EmailLog.created_at.desc()).first()
        if not oc:oc=OutageCredit(company_id=comp.id);se.add(oc)
        if not req.test_to or os.environ.get("OUTAGE_CREDIT_TEST_EXTENDS")=="1":   # only a real send (or a staging rehearsal) is tracked for the extension
            oc.email_log_id=row.id if row else None;oc.provider_id=row.provider_id if row else None
            oc.sent_at=datetime.utcnow();oc.status=st if not oc.delivered_at else "delivered";oc.updated_at=datetime.utcnow()   # an extension already earned is never re-earned
        se.commit()
        return{"company_id":comp.id,"status":st,"to":EMAIL.mask(to),"subject":subj}
    finally:se.close()

def _unsub_apply(cid,kind):
    se=SessionLocal()
    try:
        c=se.get(Company,cid)
        if not c:return False
        if kind=="notification":c.notify_enabled=False
        elif kind=="digest":c.digest_frequency="off"
        elif kind=="weekly":
            cs_=se.get(CompanySetting,cid) or CompanySetting(company_id=cid);cs_.weekly_report=False;cs_.updated_at=datetime.utcnow();se.merge(cs_)
        se.commit();return True
    finally:se.close()

_UNSUB_LABEL={"notification":"new-match alerts","digest":"digest emails","weekly":"weekly reports"}
def _unsub_page(msg,form=""):
    return HTMLResponse(f'''<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"><title>Email preferences</title></head>
<body style="margin:0;background:#F4F3EF;font-family:Inter,Segoe UI,Helvetica,Arial,sans-serif;color:#15171B"><div style="max-width:480px;margin:48px auto;padding:0 16px">
<div style="background:#16191E;color:#fff;border-radius:12px 12px 0 0;padding:14px 20px;font-weight:700">ConstructBid AI</div>
<div style="background:#fff;border:1px solid #E2E0DA;border-top:0;border-radius:0 0 12px 12px;padding:24px">{msg}{form}
<p style="margin:16px 0 0;font-size:13px;color:#5E636B">You can change all email settings any time in <a href="/dashboard?view=settings" style="color:#C2410C">Settings</a>.</p></div></div></body></html>''')

@app.get("/email/unsubscribe")
def unsubscribe_page(c:str="",k:str="",s:str=""):
    """Shows a confirmation button (link scanners only GET, so they never unsubscribe anyone)."""
    if k not in EMAIL.UNSUB_KINDS or not _secrets.compare_digest(s,EMAIL.unsub_sig(c,k)):return _unsub_page("<p>This unsubscribe link isn't valid. You can change your email settings in your dashboard.</p>")
    form=f'<form method="post"><input type="hidden" name="c" value="{c}"><input type="hidden" name="k" value="{k}"><input type="hidden" name="s" value="{s}"><button style="background:#C2410C;color:#fff;border:0;border-radius:8px;padding:11px 20px;font-size:15px;font-weight:600;cursor:pointer">Unsubscribe</button></form>'
    return _unsub_page(f"<p style='margin:0 0 16px'>Stop receiving {_UNSUB_LABEL[k]} from ConstructBid AI?</p>",form)

@app.post("/email/unsubscribe")
async def unsubscribe_post(request:Request,c:str="",k:str="",s:str=""):
    """Confirmation button and RFC 8058 one-click (List-Unsubscribe-Post) both land here."""
    if not(c and k and s):
        from urllib.parse import parse_qs
        f={a:b[0] for a,b in parse_qs((await request.body()).decode("utf-8","ignore")).items()}
        c,k,s=f.get("c",c),f.get("k",k),f.get("s",s)
    if k not in EMAIL.UNSUB_KINDS or not _secrets.compare_digest(s or "",EMAIL.unsub_sig(c,k)):return _unsub_page("<p>This unsubscribe link isn't valid.</p>")
    _unsub_apply(c,k)
    return _unsub_page(f"<p style='margin:0'>Done. You won't receive {_UNSUB_LABEL[k]} anymore.</p>")

@app.get("/api/export/opportunities.csv")
def export_opps(request:Request):
    """Your opportunity list as a spreadsheet: what each one is, its list, recommendation, dates and your own records."""
    import csv,io
    rows=list_opps(request)
    buf=io.StringIO();w=csv.writer(buf)
    w.writerow(["Title","Agency","Solicitation","NAICS","Set-aside","Place","Due date","List","Recommendation","Reason","Status","Submitted","Bid amount","Result value","SAM.gov link","Record source","Due date source","Set-aside source","Recommendation source"])
    for d in rows:
        rec=d.get("rec") or {}
        w.writerow([_csv_out(x) for x in [d.get("title",""),d.get("agency",""),d.get("sam_sol_number",""),d.get("naics",""),d.get("set_aside",""),
                    ", ".join(x for x in (d.get("pop_city") or "",d.get("pop_state") or d.get("location") or "") if x),d.get("due_date",""),
                    BUCKETS.LABELS.get(d.get("bucket"),d.get("bucket","")),rec.get("label",""),(rec.get("blocker") or {}).get("text","") or rec.get("headline",""),
                    d.get("status","new"),d.get("submitted_at",""),d.get("bid_amount") or "",d.get("outcome_value") or "",d.get("sam_link",""),d["origin"]["label"]+(f" ({d['origin']['file']})" if d["origin"]["file"] else ""),
                    SOURCES.KINDS[d["prov"]["due_date"]][0],SOURCES.KINDS[d["prov"]["set_aside"]][0],"Calculated by ConstructBid"]])
    from fastapi.responses import Response
    return Response(buf.getvalue(),media_type="text/csv",headers={"Content-Disposition":"attachment; filename=constructbid-opportunities.csv"})

@app.get("/api/settings/email")
def get_email_settings(request:Request):
    u=gu(request);se=SessionLocal()
    try:
        from app import email_out as EO
        cs_=se.get(CompanySetting,u["company_id"])
        return{"weekly_report":True if cs_ is None or cs_.weekly_report is None else bool(cs_.weekly_report),"delivery":"active" if EO.mode()=="on" else "paused"}
    finally:se.close()

class EmailSettingsReq(BaseModel):
    weekly_report:bool

@app.put("/api/settings/email")
def put_email_settings(req:EmailSettingsReq,request:Request):
    u=gu(request);se=SessionLocal()
    try:
        cs_=se.get(CompanySetting,u["company_id"]) or CompanySetting(company_id=u["company_id"]);cs_.weekly_report=req.weekly_report;cs_.updated_at=datetime.utcnow();se.merge(cs_);se.commit()
        return{"weekly_report":req.weekly_report}
    finally:se.close()

@app.post("/api/webhooks/resend")
async def resend_webhook(request:Request):
    """Resend delivery events (delivered, bounced, complained, delayed, failed). Signature-checked."""
    body=await request.body();h=request.headers
    if not EMAIL.verify_webhook(await EMAIL.webhook_secret(),h.get("svix-id"),h.get("svix-timestamp"),h.get("svix-signature"),body):
        raise HTTPException(401,"Invalid signature")
    import json as _j
    try:ev=_j.loads(body)
    except Exception:raise HTTPException(400,"Bad payload")
    return{"handled":await EMAIL.handle_webhook(ev,h.get("svix-id"))}

@app.post("/api/admin/sync-now")
async def admin_sync_now(request:Request):
    _require_admin(request)
    from app import sync as SYNC
    r=await SYNC.run_extract_sync("manual");se=SessionLocal()
    try:t=await run_matching(se,trigger="manual")
    finally:se.close()
    return{"extract_status":r["status"],"match":t}

@app.post("/api/clear-expired")
def clear_exp(request:Request):
    u=gu(request);se=SessionLocal()
    try:
        ts=date.today().strftime("%Y-%m-%d");opps=se.query(Opportunity).filter(Opportunity.company_id==u["company_id"],Opportunity.due_date<ts,Opportunity.due_date!="").all()
        rm=len(opps)
        for o in opps:se.delete(o)
        se.commit();return{"removed":rm}
    finally:se.close()

@app.post("/api/clear-passes")
def clear_pass(request:Request):
    u=gu(request);se=SessionLocal()
    try:
        c=se.query(Company).filter(Company.id==u["company_id"]).first();cd=c2d(c) if c else{}
        opps=se.query(Opportunity).filter(Opportunity.company_id==u["company_id"],Opportunity.source=="sam.gov").all()
        rm=0
        for o in opps:
            if score(o2d(o),cd)["recommendation"]=="PASS":se.delete(o);rm+=1
        se.commit();return{"removed":rm}
    finally:se.close()

SECTION_GUIDE={
    "executive":"an Executive Summary that opens with the agency's mission need, states how this company uniquely solves it, and highlights 2-3 concrete differentiators. Avoid generic 'we are pleased to submit' filler.",
    "technical":"a Technical Approach broken into clear phases. For EACH major task, state HOW the work will be done AND WHY that approach reduces risk or delivers value to the agency's mission. Never just restate the scope back.",
    "pastPerformance":"a Past Performance narrative. For each project, connect what was delivered to the OUTCOME and relevance to this specific opportunity. If no past projects exist, write a brief framework the contractor can fill in.",
    "staffing":"a Staffing Plan describing key roles, the qualifications that matter for THIS contract, and why this team structure reduces performance risk for the agency.",
    "compliance":"a Compliance summary mapping the company's certifications, NAICS, bonding, and licenses to the solicitation requirements, noting any gaps to address."}

@app.post("/api/proposal")
async def proposal(req:PropReq,request:Request):
    u=gu(request);se=SessionLocal()
    try:
        o=se.query(Opportunity).filter(Opportunity.id==req.opportunity_id,Opportunity.company_id==u["company_id"]).first()
        if not o:raise HTTPException(404)
        c=se.query(Company).filter(Company.id==u["company_id"]).first()
        ps=[p2d(p) for p in se.query(Project).filter(Project.company_id==u["company_id"]).all()]
        od=o2d(o);cd=c2d(c) if c else{}
    finally:se.close()

    ak=env("ANTHROPIC_API_KEY")
    if not ak:
        return{"section":req.section,"content":gen_prop(req.section,od,cd,ps)}

    guide=SECTION_GUIDE.get(req.section,"a clear, professional proposal section")
    past_txt="\n".join([f"- {p['name']} ({p['client']}, {p.get('year','')}): ${p.get('value',0):,.0f} — {p.get('scope','')}" for p in ps]) or "None on file yet."
    prompt=f"""You are an expert federal proposal writer who has won competitive government contracts. Write {guide}

CRITICAL RULES (from former Contracting Officers and evaluators):
1. Do NOT echo or restate the RFP/scope back at the evaluator. They wrote it and have read it a hundred times. Show how the company will EXECUTE it.
2. For every technical claim, connect the HOW to the WHY — tie specifications and methods to mission impact, risk reduction, or measurable outcomes. Source selection boards are not experts in the contractor's field; spell out why each choice matters.
3. Be specific and differentiated, but stay within what a risk-averse evaluator expects to see. Innovative is good; alien is penalized.
4. Write in confident, professional prose. Mark any company-specific detail the contractor must fill in with [[ADD: ...]].
5. NEVER state or imply certifications, socioeconomic status, registration status, licenses, insurance, bonding, years in business, past projects, personnel, equipment ownership, safety records, financial capacity or compliance that are not listed under COMPANY below. Where the section needs one, write [[ADD: ...]] or [[CONFIRM: ...]] instead. Do not invent differentiators or staffing.

COMPANY:
- Name: {cd.get('name','')}
- Certifications: {', '.join(cd.get('certifications',[])) or 'none listed (do not claim any)'}
- NAICS: {', '.join(cd.get('naics',[]))}
- Services: {', '.join(cd.get('services',[]))}
- Bonding: ${cd.get('bonding_capacity',0)/1e6:.1f}M
- Regions: {', '.join(cd.get('regions',[]))}

OPPORTUNITY:
- Title: {od.get('title','')}
- Agency: {od.get('agency','')}
- NAICS: {od.get('naics','')}
- Set-Aside: {od.get('set_aside','')}
- Value: {('$%.1fM' % (od.get('value',0)/1e6)) if od.get('value') else 'Not listed in the notice'}
- Scope: {od.get('scope','')[:1500]}

PAST PERFORMANCE ON FILE:
{past_txt}

Write only the proposal section content. No preamble, no meta-commentary."""

    try:
        async with httpx.AsyncClient(timeout=45) as client:
            r=await INTEL.ai_post({"model":INTEL.PRIVATE_MODEL,"max_tokens":1500,"messages":[{"role":"user","content":prompt}]},u["company_id"],"proposal")
            if r.status_code==200:
                txt="".join(b["text"] for b in r.json().get("content",[]) if b.get("type")=="text")
                return{"section":req.section,"content":txt}
            else:
                return{"section":req.section,"content":gen_prop(req.section,od,cd,ps)}
    except Exception:
        return{"section":req.section,"content":gen_prop(req.section,od,cd,ps)}

# ---------------- Contract intelligence (Phase 2) ----------------
from app import intel as INTEL
from app import recommend as REC
from app import assess as ASSESS
from app import buckets as BUCKETS
from app import checklist as CHECKLIST

from app import sources as SOURCES, focus as FOCUS
import pickle as _pk,collections as _cl,threading as _th,hashlib as _hl
_REC=_cl.OrderedDict();_REC_LOCK=_th.Lock();_REC_MAX=3000
def rec_cached(d,cd,pub=None,ca=None,text=""):
    """rec_for, remembered while nothing it depends on has changed: the record, the company profile, the notice text, the
    AI notes, the day and the build are all in the key, so a change to any of them is a new reading. Each caller gets its own copy."""
    k=_hl.sha256(json.dumps([d,cd,pub,ca,text,date.today().isoformat()],sort_keys=True,default=str).encode()).digest()
    with _REC_LOCK:
        v=_REC.get(k)
        if v is not None:_REC.move_to_end(k)
    if v is None:
        v=_pk.dumps(rec_for(d,cd,pub,ca,text=text),protocol=5)
        with _REC_LOCK:
            _REC[k]=v
            while len(_REC)>_REC_MAX:_REC.popitem(last=False)
    return _pk.loads(v)

def rec_for(d,cd,pub=None,ca=None,text=None):
    """The one recommendation every screen, alert and digest uses: the frozen engine (app/recommend.py, under benchmark)
    followed by the deterministic second-stage assessment (app/assess.py) that reads the notice text for requirements."""
    t=text if text is not None else (d.get("_text") or "")
    from app import engine as ENGINE, notice_facts as NF
    pub,mag=NF.enrich(pub,t)                 # the job size, when the notice's own text states it
    r=NF.label(ENGINE.recommend(d,cd,pub,ca,text=t),mag)
    st=d.get("status") or "new"   # the frozen engine doesn't know the company's own stage; "Decide now" is wrong once pursued
    if st=="pursuing":r["next"]="Work through the bid checklist, then mark it submitted."
    elif st=="submitted":r["next"]="Wait for the award decision, then record won or lost."
    elif st=="passed":r["next"]="You passed. Move it back to review if anything changes."
    elif st in("won","lost"):r["next"]="Result recorded."
    return SOURCES.relabel(r,d)   # adds where each statement came from; never changes the recommendation
from app.database import NoticeAnalysis,CompanyAnalysis,AIUsage,UserVisit,BidChecklist

def _sam_key_for(cd):
    # The company's own key for its own request, else the platform key. Never another customer's key.
    return cd.get("sam_api_key") or os.environ.get("SAM_PLATFORM_API_KEY","")

def notice_texts(se,opps):
    """The notice text to judge each opportunity by: its own copy, else the shared public notice's text. A company's
    copy can be empty while the stored notice has the full text (staging walk, Dec 26: the NIH MACC copy in five
    companies had no text, so its $3M small business bonding minimum was never checked)."""
    from app.database import PublicNotice
    # a record the contractor added has no notice text: judge it by the description they gave
    out={o.id:(o.description_text or ("" if o.source=="sam.gov" or o.sam_notice_id else o.scope) or "") for o in opps}
    need={o.sam_notice_id for o in opps if not o.description_text and o.sam_notice_id}
    if need:
        got={n.notice_id:(n.description_text or "") for n in se.query(PublicNotice.notice_id,PublicNotice.description_text).filter(PublicNotice.notice_id.in_(list(need))).all()}
        for o in opps:
            if not out[o.id] and o.sam_notice_id:out[o.id]=got.get(o.sam_notice_id,"")
    return out

def _intel_payload(opp,pub,comp,cd=None):
    rec=None
    if cd is not None:
        d=o2d(opp);d.update(score(d,cd));d["stage"]=stage_info(d)
        txt=opp.description_text or ("" if opp.source=="sam.gov" or opp.sam_notice_id else opp.scope) or ""
        if not txt and opp.sam_notice_id:
            _se=SessionLocal()
            try:txt=notice_texts(_se,[opp])[opp.id]
            finally:_se.close()
        rec=rec_for(d,cd,pub.data if pub and pub.data else None,comp.data if comp and comp.data else None,text=txt)
    return{"opportunity_id":opp.id,"rec":rec,"description_status":opp.description_status,
        "public":({"status":pub.status,"model":pub.model,"created_at":pub.created_at.isoformat() if pub.created_at else None,**(pub.data or {})} if pub else None),
        "company":({"model":comp.model,"created_at":comp.created_at.isoformat() if comp.created_at else None,**(comp.data or {})} if comp else None)}

def winners_cap(bonding):
    """Similar-size awards: up to twice the company's single-project bonding (at least $2M), so the list shows firms
    winning work the company could bid, not only the largest primes."""
    return float(max(2*(bonding or 0),2_000_000))

def aggregate_winners(rows):
    agg={}
    for a in rows:
        n=(a.get("Recipient Name") or "").strip()
        if not n or n.upper() in ("MULTIPLE RECIPIENTS","REDACTED DUE TO PII"):continue
        g=agg.setdefault(n.upper(),{"name":n,"awards":0,"total":0.0,"largest":0.0,"latest":"","agencies":set(),"example":""})
        v=float(a.get("Award Amount") or 0);d=(a.get("Start Date") or "")[:10]
        g["awards"]+=1;g["total"]+=v;g["agencies"].add(a.get("Awarding Agency") or "")
        if v>g["largest"]:g["largest"]=v
        if d>g["latest"]:
            g["latest"]=d
            if a.get("generated_internal_id"):g["example"]=f"https://www.usaspending.gov/award/{a['generated_internal_id']}"
    top=sorted(agg.values(),key=lambda g:(-g["awards"],-g["total"]))[:8]
    return[{"name":g["name"],"awards":g["awards"],"total":round(g["total"]),"largest":round(g["largest"]),"latest":g["latest"],
            "agencies":sorted(x for x in g["agencies"] if x)[:2],"example_url":g["example"]} for g in top]

@app.get("/api/opportunities/{oid}/past-winners")
async def past_winners(oid:str,request:Request,size:Optional[str]="similar"):
    """Firms that won federal contracts under this NAICS code performed in this state in the last 3 years, from
    USAspending.gov (no API key). size=similar (default) reads awards up to winners_cap(bonding); size=all reads the
    largest awards of any size. The response says exactly what was read, so the list is never presented as complete."""
    u=gu(request);se=SessionLocal()
    try:
        o=se.query(Opportunity).filter(Opportunity.id==oid,Opportunity.company_id==u["company_id"]).first()
        if not o:raise HTTPException(404)
        co=se.query(Company).filter(Company.id==u["company_id"]).first()
        naics=(o.naics or "").strip();st=((o.pop_state or o.location or "").strip().upper())
        if not re.fullmatch(r"\d{6}",naics):return{"winners":[],"note":"This notice has no NAICS code to compare against."}
        size="all" if size=="all" else "similar"
        cap=winners_cap(co.bonding_capacity if co else 0) if size=="similar" else None
        ck=f"winners2|{naics}|{st if len(st)==2 else 'US'}|{size}|{int(cap or 0)}"
        cached=se.query(EntityCache).filter(EntityCache.cache_key==ck).first()
        if cached and cached.fetched_at and (datetime.utcnow()-cached.fetched_at).days<7:return cached.payload
        today=date.today()
        filters={"award_type_codes":["A","B","C","D"],"naics_codes":[naics],
            "time_period":[{"start_date":(today-timedelta(days=1095)).isoformat(),"end_date":today.isoformat(),"date_type":"action_date"}]}
        if cap:filters["award_amounts"]=[{"lower_bound":0,"upper_bound":cap}]
        if len(st)==2 and st in GEO.STATE_ADJ or st=="DC":filters["place_of_performance_locations"]=[{"country":"USA","state":st}]
        rows=[];complete=True
        try:
            async with httpx.AsyncClient(timeout=25) as c:
                for page in (1,2):
                    r=await c.post(USASPENDING_AWARDS,json={"filters":filters,"fields":["Recipient Name","Award Amount","Awarding Agency","Start Date","generated_internal_id"],
                        "sort":"Award Amount","order":"desc","limit":100,"page":page})
                    if r.status_code!=200:
                        if not rows:return{"winners":[],"note":"USAspending.gov didn't answer. Try again later."}
                        complete=False;break
                    d=r.json();rows+=d.get("results") or []
                    if not (d.get("page_metadata") or {}).get("hasNext"):break
                    if page==2:complete=False
        except Exception:
            if not rows:return{"winners":[],"note":"USAspending.gov didn't answer. Try again later."}
            complete=False
        out={"winners":aggregate_winners(rows),
             "scope":{"naics":naics,"state":st if "place_of_performance_locations" in filters else None,"since":(today-timedelta(days=1095)).isoformat(),
                      "awards_read":len(rows),"complete":complete,"size":size,"max_value":cap},
             "method":"Firms are ranked by how many of the awards read they won, then by total value. Awards are read largest first, "
                      +("so when the search isn't complete, smaller awards are under-represented. " if not complete else "")
                      +"Values are total obligations over each contract's life.",
             "source":"USAspending.gov"}
        import uuid as uu
        if cached:cached.payload=out;cached.fetched_at=datetime.utcnow()
        else:se.add(EntityCache(id=str(uu.uuid4()),cache_key=ck,payload=out,fetched_at=datetime.utcnow()))
        se.commit();return out
    finally:se.close()

@app.get("/api/opportunities/{oid}/notice")
def opp_notice(oid:str,request:Request):
    """The notice text as SAM.gov published it (from the opportunity, else the shared public notice). Verified source text."""
    from app.database import PublicNotice
    u=gu(request);se=SessionLocal()
    try:
        o=se.query(Opportunity).filter(Opportunity.id==oid,Opportunity.company_id==u["company_id"]).first()
        if not o:raise HTTPException(404)
        txt=(o.description_text or "").strip();pn=se.get(PublicNotice,o.sam_notice_id) if o.sam_notice_id else None
        if not txt and pn:txt=(pn.description_text or "").strip()
        d=(pn.data or {}) if pn else {}
        return{"description":INTEL.html_to_text(txt)[:20000] if txt else "","truncated":len(txt)>20000,
            "pop_city":o.pop_city or d.get("pop_city"),"pop_state":o.pop_state or d.get("pop_state"),"pop_zip":o.pop_zip or d.get("pop_zip"),
            "contacts":o.contacts or d.get("contacts") or [],"attachments_listed":bool(o.resource_links),
            "first_seen_at":pn.first_seen_at.isoformat() if pn and pn.first_seen_at else None,"last_changed_at":pn.last_changed_at.isoformat() if pn and pn.last_changed_at else None}
    finally:se.close()

@app.get("/api/opportunities/{oid}/intel")
def get_intel(oid:str,request:Request):
    """Cached intelligence only. Never calls the AI, so it is safe to call on every panel open."""
    u=gu(request);se=SessionLocal()
    try:
        o=se.query(Opportunity).filter(Opportunity.id==oid,Opportunity.company_id==u["company_id"]).first()
        if not o:raise HTTPException(404)
        pub=se.query(NoticeAnalysis).filter(NoticeAnalysis.notice_id==o.sam_notice_id).order_by(NoticeAnalysis.created_at.desc()).first() if o.sam_notice_id else None
        comp=se.query(CompanyAnalysis).filter(CompanyAnalysis.company_id==u["company_id"],CompanyAnalysis.opportunity_id==o.id).first()
        co_=se.query(Company).filter(Company.id==u["company_id"]).first()
        return _intel_payload(o,pub,comp,c2d(co_) if co_ else None)
    finally:se.close()

@app.post("/api/opportunities/{oid}/analyze")
async def analyze_opp(oid:str,request:Request,force:Optional[bool]=False):
    u=gu(request);se=SessionLocal()
    try:
        o=se.query(Opportunity).filter(Opportunity.id==oid,Opportunity.company_id==u["company_id"]).first()
        if not o:raise HTTPException(404)
        co=se.query(Company).filter(Company.id==u["company_id"]).first();cd=c2d(co)
        try:
            pub=await INTEL.ensure_public_analysis(se,o,_sam_key_for(cd),force=bool(force))
            se.commit()
            sc=score(o2d(o),cd)
            comp=await INTEL.ensure_company_analysis(se,cd,o,pub,sc,force=bool(force)) if pub.status in("done","partial") else None
            se.commit()
        except INTEL.BudgetExceeded as e:
            se.rollback()
            if "turned off" in str(e):p_=_intel_payload(o,None,None,cd);p_["ai_unavailable"]="off";return p_     # a setting, not a limit the contractor hit
            raise HTTPException(429,str(e))
        except RuntimeError as e:
            se.rollback()
            # No AI on this environment: an expected state, not a server failure. Answer with the rule-based reading so the
            # browser shows no failed request (staging walk, Dec 25: every panel open logged a 502 here).
            if "not configured" in str(e):
                p_=_intel_payload(o,None,None,cd);p_["ai_unavailable"]="not_configured";return p_
            raise HTTPException(502,str(e)[:200])
        co_=se.query(Company).filter(Company.id==u["company_id"]).first()
        return _intel_payload(o,pub,comp,c2d(co_) if co_ else None)
    finally:se.close()

@app.get("/api/today")
def today_feed(request:Request):
    """What changed since the user's previous visit, from tracked events only."""
    u=gu(request);se=SessionLocal()
    try:
        v=se.query(UserVisit).filter(UserVisit.user_id==u["user_id"]).first();now=datetime.utcnow()
        if not v:v=UserVisit(user_id=u["user_id"],previous_seen_at=None,last_seen_at=now);se.add(v)
        elif not v.last_seen_at or now-v.last_seen_at>timedelta(minutes=30):v.previous_seen_at=v.last_seen_at;v.last_seen_at=now
        else:v.last_seen_at=now
        since=v.previous_seen_at
        q=se.query(OppEvent).filter(OppEvent.company_id==u["company_id"])
        if since:q=q.filter(OppEvent.created_at>since)
        evs=q.order_by(OppEvent.created_at.desc()).limit(300).all()
        st=se.query(IngestStatus).filter(IngestStatus.company_id==u["company_id"]).first()
        se.commit()
        return{"since":since.isoformat() if since else None,"first_visit":since is None,
            "events":[{"opportunity_id":e.opportunity_id,"kind":e.kind,"detail":e.detail,"at":e.created_at.isoformat()} for e in evs],
            "data":__import__("app.sync",fromlist=["health"]).health(se),
            "ingest":{"background_enabled":background_jobs_enabled() or os.environ.get("SYNC_SCHEDULER","")=="1","last_success_at":st.last_success_at.isoformat() if st and st.last_success_at else None,
                "last_attempt_at":st.last_attempt_at.isoformat() if st and st.last_attempt_at else None,"last_error":st.last_error if st else None}}
    finally:se.close()

DEFAULT_CHECKLIST=["Read the full solicitation and all attachments","Confirm set-aside eligibility and size standard","Confirm SAM.gov registration is active",
    "Attend the site visit, if one is held","Submit questions before the questions deadline","Get bonding and insurance confirmed",
    "Collect subcontractor and supplier quotes","Prepare past performance references","Write the technical proposal","Build and review pricing",
    "Check every required form and signature","Submit before the deadline and keep the confirmation"]

@app.get("/api/opportunities/{oid}/checklist")
def get_checklist(oid:str,request:Request):
    u=gu(request);se=SessionLocal()
    try:
        o=se.query(Opportunity).filter(Opportunity.id==oid,Opportunity.company_id==u["company_id"]).first()
        if not o:raise HTTPException(404)
        c=se.query(BidChecklist).filter(BidChecklist.id==f"{u['company_id']}:{oid}").first()
        fresh=contract_checklist(se,o,u["company_id"])
        if c and c.items:return{"items":c.items,"suggested":CHECKLIST.merge(c.items,fresh)}
        return{"items":fresh,"suggested":[],"built_from":"this contract's notice"}
    finally:se.close()

def contract_checklist(se,o,company_id):
    from app import checklist as CHECKLIST_
    co=se.query(Company).filter(Company.id==company_id).first();cd=c2d(co) if co else {}
    pa=se.query(NoticeAnalysis).filter(NoticeAnalysis.notice_id==o.sam_notice_id).order_by(NoticeAnalysis.created_at.desc()).first() if o.sam_notice_id else None
    d=o2d(o);d["stage"]=stage_info(d)
    rec=rec_for(d,cd,pa.data if pa and pa.data else None,None,text=notice_texts(se,[o])[o.id] or o.scope or "")
    try:
        kind_=SOURCES.origin(o.source)["kind"];items_=CHECKLIST_.build(d,cd,rec,pa.data if pa and pa.data else None)
        for it_ in items_:it_["text"]=SOURCES.plain(it_.get("text"),kind_)
        return items_
    except Exception as e:
        print("[CHECKLIST] fell back",type(e).__name__,str(e)[:120],flush=True)
        return[{"text":t,"done":False,"source":"calculated","key":t[:60]} for t in DEFAULT_CHECKLIST]

class ChecklistReq(BaseModel):
    items:list[dict]
@app.put("/api/opportunities/{oid}/checklist")
def put_checklist(oid:str,data:ChecklistReq,request:Request):
    u=gu(request);se=SessionLocal()
    try:
        if not se.query(Opportunity).filter(Opportunity.id==oid,Opportunity.company_id==u["company_id"]).first():raise HTTPException(404)
        from app.routes_ops import clean_item
        items=[x for x in (clean_item(i) for i in data.items[:60]) if x]
        cid=f"{u['company_id']}:{oid}";c=se.query(BidChecklist).filter(BidChecklist.id==cid).first()
        if not c:c=BidChecklist(id=cid,company_id=u["company_id"],opportunity_id=oid);se.add(c)
        c.items=items;c.updated_at=datetime.utcnow();se.commit();return{"items":items}
    finally:se.close()

@app.get("/api/checklists")
def all_checklists(request:Request):
    u=gu(request);se=SessionLocal()
    # same rule as the checklist itself: done and not-applicable items are handled; open ones are not
    try:return{c.opportunity_id:{"done":sum(1 for i in (c.items or []) if (i.get("state") or ("done" if i.get("done") else "open"))!="open"),"total":len(c.items or [])} for c in se.query(BidChecklist).filter(BidChecklist.company_id==u["company_id"])}
    finally:se.close()

@app.get("/api/ai-usage")
def ai_usage(request:Request):
    u=gu(request);se=SessionLocal()
    try:
        start=datetime.utcnow().replace(day=1,hour=0,minute=0,second=0,microsecond=0)
        rows=se.query(AIUsage).filter(AIUsage.created_at>=start).all()
        mine=[r for r in rows if r.company_id==u["company_id"]]
        return{"month_total_usd":round(sum(r.cost_usd for r in rows),4),"budget_usd":INTEL.MONTHLY_BUDGET,
            "your_company_usd":round(sum(r.cost_usd for r in mine),4),"your_company_calls":len(mine),"shared_notice_analyses":sum(1 for r in rows if r.company_id is None)}
    finally:se.close()

# ---------------- Field reports ----------------
# A report only states what the user said. Anything not mentioned is "Not reported". Safety is never
# assumed: an incident in the notes is carried into the Safety section, an explicit "no incidents"
# is kept as said, and silence stays "Not reported".
FR_NOT_REPORTED="Not reported"
SAFETY_WORDS=["incident","injur","hurt","accident","near miss","near-miss","first aid","osha","unsafe","safety","cut his","cut her","ambulance","stitches","no incidents","zero incidents"]
FR_SECTIONS=[("work","WORK PERFORMED"),("crew","CREW AND SUBS"),("issues","DELAYS AND ISSUES"),("safety","SAFETY"),("weather","WEATHER"),("tomorrow","TOMORROW")]
def _sentences(t):
    return [x.strip() for x in re.split(r"(?<=[.!?])\s+|\n+",t or "") if x.strip()]
def fr_safety_from_notes(notes):
    hits=[x for x in _sentences(notes) if any(w in x.lower() for w in SAFETY_WORDS)]
    return " ".join(hits) if hits else None
def fr_render(project,date_str,prepared_by,fields,source):
    lines=["DAILY FIELD REPORT","━"*40,f"Date: {date_str}",f"Project: {project}"]
    if prepared_by:lines.append(f"Prepared by: {prepared_by}")
    for k,label in FR_SECTIONS:
        v=(fields.get(k) or "").strip() or FR_NOT_REPORTED
        lines+=["",f"─── {label} ───",v]
    lines+=["","━"*40,f"Generated from your notes ({source}). Review before sending. Items marked {FR_NOT_REPORTED} were not in your notes."]
    return "\n".join(lines)
def fr_fallback_fields(notes):
    return{"work":notes.strip(),"safety":fr_safety_from_notes(notes)}

FR_STOP=set("the a an and or of to in on at for with was were is are be been by from as it this that we our they their had has have not no".split())
FR_KEYS={"crew":r"\b(crew|workers?|men|guys|laborers?|electricians?|plumbers?|carpenters?|operators?|foreman|sub(contractor)?s?)\b",
         "issues":r"\b(issue|problem|delay|late|broke|broken|short|missing|waiting|hold|rework|leak|damage)\w*",
         "weather":r"\b(rain|snow|wind|sun|cloud|cold|hot|heat|freez|storm|weather|degrees?|°)\w*",
         "tomorrow":r"\b(tomorrow|next|plan|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b"}
def _fr_words(t):return [w for w in re.findall(r"[a-z]+",t.lower()) if len(w)>=4 and w not in FR_STOP]
def fr_grounded(text,notes):
    """True when every number in the text is in the notes and most of its words are (allowing light rewording)."""
    nl=notes.lower()
    for n in re.findall(r"\d+(?:[.:]\d+)?",text):
        if n not in nl:return False
    ws=_fr_words(text)
    if not ws:return True
    stems={w[:5] for w in _fr_words(notes)}
    return sum(1 for w in ws if w[:5] in stems)/len(ws)>=0.7
def fr_ground(fields,notes):
    """Deterministic check after the AI: a section that adds facts not in the notes is replaced by the notes' own
    sentences on that subject (or left as not reported), and the report says so."""
    out=dict(fields);flagged=[]
    for k,_ in FR_SECTIONS:
        v=out.get(k)
        if not v or v=="No incidents reported" or fr_grounded(v,notes):continue
        flagged.append(k)
        pat=FR_KEYS.get(k)
        own=" ".join(x for x in _sentences(notes) if pat and re.search(pat,x,re.I)) if pat else ""
        out[k]=own or None
        if k=="work" and not out[k]:out[k]=notes.strip()
        if k=="safety":out[k]=fr_safety_from_notes(notes)
    out["_flagged"]=flagged
    return out

async def fr_ai_fields(notes,ak):
    prompt=f"""Sort a construction superintendent's daily notes into report sections. Return only JSON with these keys:
work, crew, issues, safety, weather, tomorrow. Each value is a short plain-English string using only facts in the notes, or null.

Rules:
- Never invent or assume anything. If the notes do not mention a section, its value is null.
- safety: if an incident, injury, near miss or hazard is mentioned, describe it exactly as stated. If the notes explicitly say there were no incidents, write "No incidents reported". If safety is not mentioned at all, null.
- Do not add numbers, names, times or weather that are not in the notes.

Notes:
{notes}"""
    async with httpx.AsyncClient(timeout=30) as c:
        r=await INTEL.ai_post({"model":INTEL.PRIVATE_MODEL,"max_tokens":700,"messages":[{"role":"user","content":prompt}]},None,"field_report")
    if r.status_code!=200:return None
    txt="".join(b.get("text","") for b in r.json().get("content",[]) if b.get("type")=="text")
    m=re.search(r"\{.*\}",txt,re.S)
    if not m:return None
    try:data=json.loads(m.group(0))
    except Exception:return None
    out={k:(str(data.get(k)).strip() if data.get(k) not in (None,"","null") else None) for k,_ in FR_SECTIONS}
    out=fr_ground(out,notes)
    # Safety guard: if the notes mention safety words, never let the AI drop them.
    kw=fr_safety_from_notes(notes)
    if kw and not out.get("safety"):out["safety"]=kw
    if not kw and out.get("safety") and "no incident" in out["safety"].lower():out["safety"]=None
    if not out.get("work"):out["work"]=notes.strip()
    return out

@app.post("/api/field-report")
async def field_report(req:FRReq,request:Request):
    u=gu(request);today=datetime.now(BUCKETS.ET).strftime("%A, %B %-d, %Y")
    prepared_by=""
    if SessionLocal:
        se=SessionLocal()
        try:
            usr=se.query(User).filter(User.id==u["user_id"]).first()
            prepared_by=(usr.name or "").strip() if usr else ""
        finally:se.close()
    fields=None;source="basic formatting"
    ak=env("ANTHROPIC_API_KEY")
    if ak:
        try:
            fields=await fr_ai_fields(req.notes,ak)
            if fields:source="AI"
        except Exception as e:print(f"[FIELD REPORT] AI error: {str(e)[:100]}")
    if not fields:fields=fr_fallback_fields(req.notes)
    flagged=fields.pop("_flagged",[]) if isinstance(fields,dict) else []
    rep=fr_render(req.project_name,today,prepared_by,fields,source)
    if flagged:rep+=f"\nSections taken word for word from your notes because the AI added details that weren't in them: {', '.join(dict(FR_SECTIONS)[k] for k in flagged)}."
    return{"report":rep,"sections":{k:(fields.get(k) or None) for k,_ in FR_SECTIONS},"source":source,"replaced_sections":flagged}

@app.get("/api/projects")
def projects(request:Request):
    u=gu(request);se=SessionLocal()
    try:return[p2d(p) for p in se.query(Project).filter(Project.company_id==u["company_id"]).all()]
    finally:se.close()

@app.get("/api/auto-refresh-status")
def ar_status():return ars

TEST_NOTIFY_MSG={"sent":"Test email sent to {to}. It should arrive within a few minutes.",
    "suppressed_off":"Email delivery is paused right now, so no test email was sent. Your notification settings are saved.",
    "suppressed_not_test_address":"Email delivery is paused right now, so no test email was sent. Your notification settings are saved.",
    "no_address":"Add a notification email address first.",
    "rejected":"The test email couldn't be sent. We've been alerted and are looking into it.",
    "error":"The test email couldn't be sent. We've been alerted and are looking into it.",
    "no_key":"The test email couldn't be sent. We've been alerted and are looking into it."}

@app.post("/api/test-notification")
async def test_notif(request:Request):
    """Send the customer a sample alert built from their own open matches. Reports what actually happened."""
    u=gu(request);se=SessionLocal()
    try:
        c=se.query(Company).filter(Company.id==u["company_id"]).first()
        if not c:raise HTTPException(404)
        cd=c2d(c)
        if not cd.get("notify_enabled"):raise HTTPException(400,"Notifications not enabled")
        today=date.today().isoformat()
        opps=sorted(([o2d(o)|score(o2d(o),cd) for o in se.query(Opportunity).filter(Opportunity.company_id==c.id).all() if (o.due_date or "")>=today]),key=lambda x:-x["score"])[:3]
    finally:se.close()
    if not opps:return{"status":"no_matches","sent":False,"message":"You don't have any open matches to put in a sample alert yet. You'll get a real alert as soon as one arrives."}
    st=await send_notif(cd,opps,self_test=True) or "error"
    return{"status":st,"sent":st=="sent","message":TEST_NOTIFY_MSG.get(st,TEST_NOTIFY_MSG["error"]).replace("{to}",EMAIL.mask(cd.get("notify_email","")))}

# Stripe
def stripe_cfg():
    """(secret key, price, webhook signing secret, mode). Production uses its own variables. Staging, which has none,
    may use the Stripe sandbox: a key that must start with sk_test_, plus a price and signing secret its pre-deploy saved."""
    if STRIPE_SECRET:return STRIPE_SECRET,STRIPE_PRICE_ID,(STRIPE_WEBHOOK_SECRET or os.environ.get("STRIPE_WEBHOOK_SECRET","")),"configured"
    k=os.environ.get("STRIPE_TEST_SECRET_KEY","")
    if os.environ.get("COPY_TARGET_IS_PREVIEW")=="1" and k.startswith("sk_test_"):
        from app.database import StagingSetting
        se=SessionLocal()
        try:kv={r.key:r.value for r in se.query(StagingSetting).all()}
        except Exception:kv={}
        finally:se.close()
        return k,kv.get("stripe_test_price",""),kv.get("stripe_test_whsec",""),"sandbox"
    return "","","",None

def advertised_price():
    """The monthly price the site shows. Production shows $299 until a new price is approved; staging can show the
    proposed founding price with PLAN_PRICE_USD."""
    try:return int(os.environ.get("PLAN_PRICE_USD","299"))
    except Exception:return 299
def checkout_terms(price,sk,base):
    """Shown on Stripe's checkout page right above the Subscribe button: price, automatic renewal, how to cancel,
    the refund policy once approved, and the Terms once they are live. Warns if Stripe's price differs from the site's."""
    amt=None
    try:
        pr=stripe.Price.retrieve(price,api_key=sk);amt=getattr(pr,"unit_amount",None)
    except Exception:pass
    shown=advertised_price()
    if amt is not None and int(amt)!=shown*100:print(f"[PRICE-MISMATCH] Stripe price {price} is {int(amt)/100:.2f} but the site shows {shown}",flush=True)
    dollars=f"${int(amt)/100:,.0f}" if amt is not None and int(amt)%100==0 else (f"${int(amt)/100:,.2f}" if amt is not None else f"${shown}")
    msg=(f"Your subscription is {dollars} a month and renews automatically every month until you cancel. "
         "Cancel anytime online in ConstructBid: Settings, Manage billing. You keep access until the end of the month you paid for.")
    rd=os.environ.get("REFUND_POLICY_DAYS","")
    if rd.isdigit():msg+=f" New subscribers can request a full refund of their first payment within {int(rd)} days."
    if legal_pages_on():msg+=f" By subscribing you agree to the Terms of Service at {base}/terms."
    return msg[:1200]
@app.post("/api/create-checkout")
def checkout(request:Request):
    u=gu(request)
    sk,price,_,_m=stripe_cfg()
    if not sk or not price:raise HTTPException(500,"Stripe not configured")
    se=SessionLocal()
    try:
        co=se.query(Company).filter(Company.id==u["company_id"]).first()
        us=se.query(User).filter(User.id==u["user_id"]).first()
        if not co:raise HTTPException(404)
        if co.stripe_customer_id:cust_id=co.stripe_customer_id
        else:
            cust=stripe.Customer.create(email=us.email,name=co.name,metadata={"company_id":co.id},api_key=sk)
            co.stripe_customer_id=cust.id;se.commit();cust_id=cust.id
        base=str(request.base_url).rstrip("/")
        sess=stripe.checkout.Session.create(customer=cust_id,allowed_payment_method_types=["card"],line_items=[{"price":price,"quantity":1}],mode="subscription",success_url=f"{base}/dashboard?billing=success",cancel_url=f"{base}/dashboard",metadata={"company_id":co.id},
            subscription_data={"metadata":{"company_id":co.id}},custom_text={"submit":{"message":checkout_terms(price,sk,base)}},api_key=sk)
        return{"checkout_url":sess.url}
    finally:se.close()

@app.post("/api/billing-portal")
def portal(request:Request):
    u=gu(request);se=SessionLocal()
    try:
        co=se.query(Company).filter(Company.id==u["company_id"]).first()
        if not co or not co.stripe_customer_id:raise HTTPException(400,"No billing account")
        base=str(request.base_url).rstrip("/")
        p=stripe.billing_portal.Session.create(customer=co.stripe_customer_id,return_url=f"{base}/dashboard",api_key=stripe_cfg()[0] or None)
        return{"portal_url":p.url}
    finally:se.close()

SUB_STATUS={"active":"active","trialing":"active","past_due":"past_due","unpaid":"expired","canceled":"cancelled","incomplete_expired":"expired","paused":"cancelled"}

@app.post("/api/stripe-webhook")
async def webhook(request:Request):
    """Stripe billing events. Only signed events are accepted (no secret configured = every event refused). Each event
    is applied once (by Stripe event id), and an event older than the last one applied to a company is recorded but
    not applied, so retries and out-of-order deliveries can't undo a newer state. Complimentary access is separate and
    never changed here."""
    from app.database import StripeEvent
    body=await request.body();sig=request.headers.get("stripe-signature","")
    secret=stripe_cfg()[2]
    if not secret:raise HTTPException(503,"Webhook signing secret not configured")
    try:event=stripe.Webhook.construct_event(body,sig,secret)
    except Exception:raise HTTPException(400,"Bad webhook")
    g=(lambda o,k,dflt=None:(o.get(k,dflt) if hasattr(o,"get") else getattr(o,k,dflt)))
    eid=g(event,"id","");et=g(event,"type","");created=int(g(event,"created",0) or 0)
    d=g(g(event,"data",{}),"object",{}) or {}
    se=SessionLocal()
    try:
        if eid and se.get(StripeEvent,eid):return{"received":True,"duplicate":True}
        md=g(d,"metadata",{}) or {}
        psd=g(g(d,"parent",{}) or {},"subscription_details",{}) or {}   # newer Stripe API versions put an invoice's subscription here
        co=None
        cid_md=g(md,"company_id") or g(g(psd,"metadata",{}) or {},"company_id")
        if cid_md:co=se.get(Company,cid_md)
        sid=(g(d,"subscription","") or (g(psd,"subscription","") if et.startswith("invoice.") else "")) if et.startswith(("checkout.","invoice.")) else g(d,"id","") if et.startswith("customer.subscription.") else ""
        if not co and sid:co=se.query(Company).filter(Company.stripe_subscription_id==sid).first()
        cust=g(d,"customer","")
        if not co and cust:co=se.query(Company).filter(Company.stripe_customer_id==cust).first()
        new=None
        if et=="checkout.session.completed" and g(d,"mode")=="subscription" and g(d,"payment_status") in("paid","no_payment_required"):new="active"
        elif et in("invoice.paid","invoice.payment_succeeded"):new="active"
        elif et=="invoice.payment_failed":new="past_due"
        elif et in("customer.subscription.created","customer.subscription.updated"):new=SUB_STATUS.get(g(d,"status",""))
        elif et in("customer.subscription.deleted","customer.subscription.paused"):new="cancelled"
        applied="ignored" if new is None else "no_company" if co is None else new
        if co is not None and new is not None:
            last=se.query(StripeEvent).filter(StripeEvent.company_id==co.id,StripeEvent.applied.in_(list(set(SUB_STATUS.values())))).order_by(StripeEvent.created.desc()).first()
            if last and created<last.created:applied="stale"
            else:
                was=co.plan_status;co.plan_status=new
                if sid and et!="invoice.payment_failed":co.stripe_subscription_id=sid
                if cust and not co.stripe_customer_id:co.stripe_customer_id=cust
                if new=="active" and was!="active" and et=="checkout.session.completed":asyncio.create_task(match_one_company(co.id,"subscribed"))   # fill the dashboard right away, silently
                if was!=new:
                    try:
                        amt=g(d,"amount_total") if et=="checkout.session.completed" else g(d,"amount_paid") if et.startswith("invoice.") else None
                        if amt is None and et.startswith("customer.subscription."):
                            it=(g(g(d,"items",{}) or {},"data",[]) or [None])[0]
                            amt=g(g(it,"price",{}) or {},"unit_amount") if it else None
                        pe=g(d,"current_period_end") if et.startswith("customer.subscription.") else None
                        until=datetime.utcfromtimestamp(int(pe)).strftime("%B %-d, %Y") if pe and new=="cancelled" else None
                        ref=sid or eid
                        if new=="active" and was in("trial","expired","cancelled",None,""):asyncio.create_task(send_billing(co.id,"billing_started",ref,amt=amt))
                        elif new=="cancelled":asyncio.create_task(send_billing(co.id,"billing_cancelled",ref,until=until))
                        elif new=="past_due":asyncio.create_task(send_billing(co.id,"billing_failed",g(d,"id","") or eid))
                    except Exception as e:print("[BILLING-EMAIL] skipped",type(e).__name__,flush=True)
        se.add(StripeEvent(id=eid or uuid.uuid4().hex,type=et,created=created,company_id=co.id if co else None,applied=applied,processed_at=datetime.utcnow()))
        se.commit()
        if stripe_cfg()[3]=="sandbox":print(f"[STRIPE-WEBHOOK] delivered {et} -> {applied}",flush=True)   # staging sandbox only
        return{"received":True,"applied":applied}
    finally:se.close()

# Voice
VP="""Parse spoken company description into JSON. Fix speech errors. Return ONLY JSON:
{"name":"","services":[],"certifications":[],"regions":[],"bonding_capacity":0,"naics":[]}
SDVOSB often heard as "STV OSB". States→2-letter codes. Bonding in dollars. Only fields with data."""

@app.post("/api/parse-voice-profile")
async def voice(data:VoiceIn,request:Request):
    gu(request);ak=env("ANTHROPIC_API_KEY")
    if ak:
        try:
            async with httpx.AsyncClient(timeout=30) as c:
                r=await INTEL.ai_post({"model":INTEL.PRIVATE_MODEL,"max_tokens":1000,"messages":[{"role":"user","content":VP+"\n\nTranscript:\n"+data.transcript}]},None,"voice_profile")
                if r.status_code==200:
                    txt="".join(b["text"] for b in r.json().get("content",[]) if b.get("type")=="text")
                    txt=re.sub(r'^```(?:json)?\s*','',txt.strip());txt=re.sub(r'\s*```$','',txt)
                    p=json.loads(txt);result={k:v for k,v in p.items() if v}
                    if "bonding_capacity" in result:result["bonding_capacity"]=int(result["bonding_capacity"])
                    return{"parsed":result,"transcript":data.transcript,"fields_found":len(result),"method":"ai"}
        except Exception as e:print(f"Voice error: {e}")
    return{"parsed":{},"transcript":data.transcript,"fields_found":0,"method":"fallback"}

if __name__=="__main__":
    import uvicorn;uvicorn.run(app,host="0.0.0.0",port=8000)

# ── UEI Auto-Fill (SAM.gov Entity API) ──
class UEILookup(BaseModel):
    uei: str

@app.get("/api/team")
async def get_team(request: Request):
    u=gu(request);se=SessionLocal()
    try:
        members=se.query(User).filter(User.company_id==u["company_id"]).all()
        return [{"id":m.id,"email":m.email,"name":m.name,"role":getattr(m,"role","admin"),"created_at":m.created_at.isoformat() if m.created_at else ""} for m in members]
    finally:se.close()

@app.post("/api/invite-member")
async def invite_member(request: Request):
    u=gu(request);se=SessionLocal()
    try:
        admin=se.query(User).filter(User.id==u["user_id"]).first()
        if not admin or getattr(admin,"role","admin")!="admin":raise HTTPException(403,"Only admins can invite members")
        d=await request.json()
        email=d.get("email","").lower().strip()
        name=d.get("name","")
        password=d.get("password","")
        if not email or not password:raise HTTPException(400,"Email and password required")
        if len(password)<6:raise HTTPException(400,"Password must be 6+ characters")
        existing=se.query(User).filter(User.email==email).first()
        if existing:raise HTTPException(400,"Email already in use")
        import uuid as uu
        mid=uu.uuid4().hex[:12]
        member=User(id=mid,email=email,password_hash=hp(password),name=name,company_id=u["company_id"],role="member")
        se.add(member);se.commit()
        return{"ok":True,"id":mid,"email":email}
    finally:se.close()

@app.post("/api/remove-member")
async def remove_member(request: Request):
    u=gu(request);se=SessionLocal()
    try:
        admin=se.query(User).filter(User.id==u["user_id"]).first()
        if not admin or getattr(admin,"role","admin")!="admin":raise HTTPException(403,"Only admins can remove members")
        d=await request.json()
        mid=d.get("member_id","")
        if mid==u["user_id"]:raise HTTPException(400,"Cannot remove yourself")
        member=se.query(User).filter(User.id==mid,User.company_id==u["company_id"]).first()
        if not member:raise HTTPException(404,"Member not found")
        se.delete(member);se.commit();_SV.pop(mid,None)      # their session ends now, not at the next 10-second check
        return{"ok":True}
    finally:se.close()

@app.post("/api/update-account")
async def update_account(request: Request):
    u=gu(request);se=SessionLocal()
    try:
        user=se.query(User).filter(User.id==u["user_id"]).first()
        if not user:raise HTTPException(404,"User not found")
        d=await request.json()
        if d.get("email"):
            existing=se.query(User).filter(User.email==d["email"]).first()
            if existing and existing.id!=user.id:raise HTTPException(400,"Email already in use")
            user.email=d["email"]
        if d.get("password"):
            if len(d["password"])<6:raise HTTPException(400,"Password must be 6+ characters")
            user.password_hash=bcrypt.hashpw(d["password"].encode(),bcrypt.gensalt()).decode();end_other_sessions(user)
        se.commit()
        return{"ok":True}
    finally:se.close()

@app.get("/api/capability-statement")
async def gen_capability(request: Request):
    """A one-page capability statement from the company's own profile and library. Nothing is written for them: every
    line comes from what they entered. The response lists what's missing so they can add it."""
    u=gu(request);se=SessionLocal()
    try:
        co=se.query(Company).filter(Company.id==u["company_id"]).first()
        if not co:raise HTTPException(404,"Company not found")
        snips=se.query(ContentSnippet).filter(ContentSnippet.company_id==co.id).order_by(ContentSnippet.updated_at.desc()).all()
        from app.database import PastPerformance
        recs=[r for r in se.query(PastPerformance).filter(PastPerformance.company_id==co.id).order_by(PastPerformance.updated_at.desc()).all() if not r.confidential]
        return capability_pdf(c2d(co),snips,recs)
    finally:se.close()

def capability_pdf(cd,snips,recs=None):
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas
    from reportlab.lib.colors import HexColor
    from reportlab.lib.utils import simpleSplit
    import io,base64
    from app import assess as A_
    buf=io.BytesIO();w,h=letter;c=canvas.Canvas(buf,pagesize=letter)
    name=(cd.get("name") or "Company").strip()
    c.setTitle(f"{name} Capability Statement")
    INK=HexColor("#15171B");MUTED=HexColor("#5E636B");RULE=HexColor("#CFCCC4")
    c.setFillColor(HexColor("#16191E"));c.rect(0,h-96,w,96,fill=1,stroke=0)
    from reportlab.pdfbase.pdfmetrics import stringWidth
    fs=22
    while fs>13 and stringWidth(name[:80],"Helvetica-Bold",fs)>w-96:fs-=1
    c.setFillColor(HexColor("#FFFFFF"));c.setFont("Helvetica-Bold",fs);c.drawString(48,h-52,name[:80])
    ids=[x for x in ("Capability Statement",f"UEI {cd['uei']}" if cd.get("uei") else "",f"CAGE {cd['cage_code']}" if cd.get("cage_code") else "") if x]
    c.setFont("Helvetica",10.5);c.drawString(48,h-74,"  ·  ".join(ids))
    if cd.get("website"):c.drawRightString(w-48,h-74,cd["website"])
    y=[h-128]
    def sect(title):
        y[0]-=6;c.setFillColor(INK);c.setFont("Helvetica-Bold",12.5);c.drawString(48,y[0],title.upper());y[0]-=6
        c.setStrokeColor(RULE);c.setLineWidth(1);c.line(48,y[0],w-48,y[0]);y[0]-=15
    def para(text,size=10,color=INK,indent=0):
        c.setFillColor(color);c.setFont("Helvetica",size)
        for ln in simpleSplit(text,"Helvetica",size,w-96-indent):
            if y[0]<70:return
            c.drawString(48+indent,y[0],ln);y[0]-=size+4
    def bullet(text):
        if y[0]<70:return
        c.setFillColor(HexColor("#EA580C"));c.circle(52,y[0]+3,1.8,fill=1,stroke=0);para(text,indent=10)
    cap=next((s_ for s_ in snips if s_.category=="capability"),None)
    pp=[s_ for s_ in snips if s_.category=="past_performance"][:3]
    missing=[]
    sect("Company overview")
    if cap and (cap.content or "").strip():para(cap.content.strip()[:900])
    else:missing.append("a company overview (add a Library entry of type Capabilities)")
    services=cd.get("services") or []
    sect("Core capabilities")
    if services:
        for sv in services[:10]:bullet(str(sv))
    else:missing.append("the services you perform")
    naics=cd.get("naics") or []
    sect("NAICS codes")
    for n in naics[:10]:bullet(f"{n}  {A_.NAICS_NAMES.get(str(n),'')}".strip())
    if not naics:missing.append("NAICS codes")
    certs=cd.get("certifications") or []
    if certs or cd.get("small_business"):
        sect("Certifications and status")
        if cd.get("small_business"):bullet("Small business (the company's own size determination under its NAICS size standards)")
        for ct in certs:bullet(str(ct))
    regions=cd.get("regions") or []
    sect("Service area and capacity")
    if regions:para("Service area: "+", ".join(regions[:20]))
    if cd.get("bonding_capacity"):para(f"Bonding capacity: ${cd['bonding_capacity']:,.0f} single project"+(f", ${cd['aggregate_bonding']:,.0f} aggregate" if cd.get("aggregate_bonding") else ""))
    if recs:
        sect("Past performance")
        for r_ in recs[:3]:
            c.setFillColor(INK);c.setFont("Helvetica-Bold",10);c.drawString(48,y[0],(r_.project_name or "Project")[:90]);y[0]-=14
            para("; ".join(x for x in (r_.customer,r_.location,(" to ".join(z for z in (r_.start_date,r_.end_date) if z)),(r_.work_performed or r_.scope or "")[:220]) if x),size=9.5,color=MUTED);y[0]-=4
    elif pp:
        sect("Past performance")
        for e in pp:
            c.setFillColor(INK);c.setFont("Helvetica-Bold",10);c.drawString(48,y[0],(e.title or "Project")[:90]);y[0]-=14
            para((e.content or "").strip()[:320],size=9.5,color=MUTED);y[0]-=4
    else:missing.append("past performance (add Library entries of type Past performance)")
    sect("Contact")
    if cd.get("notify_email"):para("Email: "+cd["notify_email"])
    if cd.get("notify_phone"):para("Phone: "+cd["notify_phone"])
    if not (cd.get("notify_email") or cd.get("notify_phone")):missing.append("a contact email or phone")
    if not cd.get("uei"):missing.append("your UEI from SAM.gov")
    if not cd.get("cage_code"):missing.append("your CAGE code")
    c.setFillColor(MUTED);c.setFont("Helvetica",7.5);c.drawString(48,28,"Prepared with ConstructBid AI from the company's own profile.")
    c.save()
    fn=re.sub(r"[^A-Za-z0-9 ._-]","",name)[:60].strip() or "Company"
    return{"pdf":base64.b64encode(buf.getvalue()).decode(),"filename":fn+" Capability Statement.pdf","missing":missing}

@app.get("/api/partners")
async def get_partners(request: Request):
    u=gu(request);se=SessionLocal()
    try:
        partners=se.query(Partner).filter(Partner.company_id==u["company_id"]).order_by(Partner.created_at.desc()).all()
        return [{"id":p.id,"name":p.name,"contact_name":p.contact_name,"email":p.email,"phone":p.phone,"naics":p.naics or[],"certifications":p.certifications or[],"location":p.location,"services":p.services,"notes":p.notes} for p in partners]
    finally:se.close()

@app.post("/api/partners")
async def add_partner(request: Request):
    u=gu(request);se=SessionLocal()
    try:
        d=await request.json()
        import uuid as uu
        pid=uu.uuid4().hex[:12]
        p=Partner(id=pid,company_id=u["company_id"],name=d.get("name",""),contact_name=d.get("contact_name",""),email=d.get("email",""),phone=d.get("phone",""),naics=d.get("naics",[]),certifications=d.get("certifications",[]),location=d.get("location",""),services=d.get("services",""),notes=d.get("notes",""))
        se.add(p);se.commit()
        return{"ok":True,"id":pid}
    finally:se.close()

@app.delete("/api/partners/{pid}")
async def delete_partner(pid: str, request: Request):
    u=gu(request);se=SessionLocal()
    try:
        p=se.query(Partner).filter(Partner.id==pid,Partner.company_id==u["company_id"]).first()
        if not p:raise HTTPException(404,"Partner not found")
        se.delete(p);se.commit()
        return{"ok":True}
    finally:se.close()

@app.get("/api/documents")
async def get_documents(request: Request):
    u=gu(request);se=SessionLocal()
    try:
        docs=se.query(Document).filter(Document.company_id==u["company_id"]).order_by(Document.created_at.desc()).all()
        today=BUCKETS.today_et()
        def st(d):
            e=getattr(d,"expires_on",None)
            if not e:return None
            if e<today:return "expired"
            return "soon" if e<=(date.fromisoformat(today)+timedelta(days=30)).isoformat() else "ok"
        return [{"id":d.id,"name":d.name,"category":d.category,"notes":d.notes,"file_type":d.file_type,"created_at":d.created_at.isoformat() if d.created_at else "",
                 "expires_on":getattr(d,"expires_on",None) or "","expiry":st(d)} for d in docs]
    finally:se.close()

@app.post("/api/documents")
async def add_document(request: Request):
    u=gu(request);se=SessionLocal()
    try:
        d=await request.json()
        fd=str(d.get("file_data","") or "")
        if len(fd)>14_000_000:raise HTTPException(413,"That file is too large. Upload files up to 10 MB.")
        ft=str(d.get("file_type","") or "").lower()[:100]
        if ft and not any(ft.startswith(x) for x in ("application/pdf","image/","text/","application/msword","application/vnd.openxmlformats","application/vnd.ms-excel")):
            raise HTTPException(415,"Upload a PDF, Word, Excel, text or image file.")
        import uuid as uu
        did=uu.uuid4().hex[:12]
        cat=d.get("category","other") if d.get("category") in DOC_CATEGORIES else "other"
        exp=str(d.get("expires_on") or "").strip()
        if exp and not re.fullmatch(r"\d{4}-\d{2}-\d{2}",exp):raise HTTPException(400,"Expiry date must be YYYY-MM-DD")
        doc=Document(id=did,company_id=u["company_id"],name=str(d.get("name") or "Untitled")[:200],category=cat,notes=str(d.get("notes") or "")[:1000],file_data=d.get("file_data",""),file_type=d.get("file_type",""),expires_on=exp or None)
        se.add(doc);se.commit()
        return{"ok":True,"id":did}
    finally:se.close()

DOC_CATEGORIES=("capability_statement","past_performance","certification","insurance","bonding","license","resume","bid_document","other")

@app.patch("/api/documents/{did}")
async def edit_document(did:str,request:Request):
    """Change a document's name, category, expiry date or note. The file itself is unchanged."""
    u=gu(request);se=SessionLocal()
    try:
        doc=se.query(Document).filter(Document.id==did,Document.company_id==u["company_id"]).first()
        if not doc:raise HTTPException(404)
        d=await request.json()
        if "name" in d and str(d["name"]).strip():doc.name=str(d["name"]).strip()[:200]
        if "category" in d:
            if d["category"] not in DOC_CATEGORIES:raise HTTPException(400,"Unknown category")
            doc.category=d["category"]
        if "expires_on" in d:
            e=str(d["expires_on"] or "").strip()
            if e and not re.fullmatch(r"\d{4}-\d{2}-\d{2}",e):raise HTTPException(400,"Expiry date must be YYYY-MM-DD")
            doc.expires_on=e or None
        if "notes" in d:doc.notes=str(d["notes"] or "")[:1000]
        se.commit();return{"ok":True}
    finally:se.close()

@app.get("/api/documents/{did}")
async def get_document(did: str, request: Request):
    u=gu(request);se=SessionLocal()
    try:
        doc=se.query(Document).filter(Document.id==did,Document.company_id==u["company_id"]).first()
        if not doc:raise HTTPException(404,"Document not found")
        return{"id":doc.id,"name":doc.name,"category":doc.category,"notes":doc.notes,"file_data":doc.file_data,"file_type":doc.file_type}
    finally:se.close()

@app.delete("/api/documents/{did}")
async def delete_document(did: str, request: Request):
    u=gu(request);se=SessionLocal()
    try:
        doc=se.query(Document).filter(Document.id==did,Document.company_id==u["company_id"]).first()
        if not doc:raise HTTPException(404,"Document not found")
        se.delete(doc);se.commit()
        return{"ok":True}
    finally:se.close()

@app.get("/api/content-snippets")
async def get_snippets(request: Request):
    u=gu(request);se=SessionLocal()
    try:
        snips=se.query(ContentSnippet).filter(ContentSnippet.company_id==u["company_id"]).order_by(ContentSnippet.updated_at.desc()).all()
        return [{"id":s.id,"title":s.title,"category":s.category,"content":s.content,"updated_at":s.updated_at.isoformat() if s.updated_at else ""} for s in snips]
    finally:se.close()

@app.post("/api/content-snippets")
async def add_snippet(request: Request):
    u=gu(request);se=SessionLocal()
    try:
        d=await request.json()
        import uuid as uu
        sid=uu.uuid4().hex[:12]
        snip=ContentSnippet(id=sid,company_id=u["company_id"],title=d.get("title","Untitled"),category=d.get("category","other"),content=d.get("content",""))
        se.add(snip);se.commit()
        return{"ok":True,"id":sid}
    finally:se.close()

@app.put("/api/content-snippets/{sid}")
async def update_snippet(sid: str, request: Request):
    u=gu(request);se=SessionLocal()
    try:
        snip=se.query(ContentSnippet).filter(ContentSnippet.id==sid,ContentSnippet.company_id==u["company_id"]).first()
        if not snip:raise HTTPException(404,"Snippet not found")
        d=await request.json()
        snip.title=d.get("title",snip.title);snip.category=d.get("category",snip.category);snip.content=d.get("content",snip.content)
        snip.updated_at=datetime.utcnow()
        se.commit()
        return{"ok":True}
    finally:se.close()

@app.delete("/api/content-snippets/{sid}")
async def delete_snippet(sid: str, request: Request):
    u=gu(request);se=SessionLocal()
    try:
        snip=se.query(ContentSnippet).filter(ContentSnippet.id==sid,ContentSnippet.company_id==u["company_id"]).first()
        if not snip:raise HTTPException(404,"Snippet not found")
        se.delete(snip);se.commit()
        return{"ok":True}
    finally:se.close()

@app.get("/api/saved-searches")
async def get_saved_searches(request: Request):
    u=gu(request);se=SessionLocal()
    try:
        searches=se.query(SavedSearch).filter(SavedSearch.company_id==u["company_id"]).order_by(SavedSearch.created_at.desc()).all()
        return [{"id":s.id,"name":s.name,"filters":s.filters,"alert_enabled":s.alert_enabled,"created_at":s.created_at.isoformat() if s.created_at else ""} for s in searches]
    finally:se.close()

@app.post("/api/saved-searches")
async def create_saved_search(request: Request):
    u=gu(request);se=SessionLocal()
    try:
        d=await request.json()
        import uuid as uu
        sid=uu.uuid4().hex[:12]
        ss=SavedSearch(id=sid,company_id=u["company_id"],name=d.get("name","Untitled Search"),filters=d.get("filters",{}),alert_enabled=d.get("alert_enabled",False))
        se.add(ss);se.commit()
        return{"ok":True,"id":sid}
    finally:se.close()

@app.delete("/api/saved-searches/{sid}")
async def delete_saved_search(sid: str, request: Request):
    u=gu(request);se=SessionLocal()
    try:
        ss=se.query(SavedSearch).filter(SavedSearch.id==sid,SavedSearch.company_id==u["company_id"]).first()
        if not ss:raise HTTPException(404,"Search not found")
        se.delete(ss);se.commit()
        return{"ok":True}
    finally:se.close()

@app.put("/api/saved-searches/{sid}")
async def update_saved_search(sid: str, request: Request):
    u=gu(request);se=SessionLocal()
    try:
        ss=se.query(SavedSearch).filter(SavedSearch.id==sid,SavedSearch.company_id==u["company_id"]).first()
        if not ss:raise HTTPException(404,"Search not found")
        d=await request.json()
        if "name" in d:ss.name=d["name"]
        if "filters" in d:ss.filters=d["filters"]
        if "alert_enabled" in d:ss.alert_enabled=d["alert_enabled"]
        se.commit()
        return{"ok":True}
    finally:se.close()

@app.post("/api/award-history")
async def award_history(request: Request):
    gu(request)
    d = await request.json()
    naics = d.get("naics", "")
    agency = d.get("agency", "")
    keyword = d.get("keyword", "")
    try:
        async with httpx.AsyncClient(timeout=30) as c:
            filters = {"time_period": [{"start_date": "2024-01-01", "end_date": "2026-12-31"}]}
            if naics:
                filters["naics_codes"] = [naics]
            # Skip agency filter - SAM.gov names don't match USASpending names
            # Search by NAICS only for reliable results
            body = {
                "filters": {**filters, "award_type_codes": ["A", "B", "C", "D"]},
                "fields": ["Award ID", "Recipient Name", "Award Amount", "Start Date", "End Date", "Awarding Agency", "NAICS Code", "Award Type", "Description"],
                "limit": 15,
                "order": "desc",
                "sort": "Award Amount",
                "subawards": False
            }
            r = await c.post("https://api.usaspending.gov/api/v2/search/spending_by_award/", json=body)
            if r.status_code == 200:
                data = r.json()
                results = []
                for a in data.get("results", []):
                    results.append({
                        "award_id": a.get("Award ID", ""),
                        "recipient": a.get("Recipient Name", ""),
                        "amount": a.get("Award Amount", 0),
                        "start_date": a.get("Start Date", ""),
                        "end_date": a.get("End Date", ""),
                        "agency": a.get("Awarding Agency", ""),
                        "naics": a.get("NAICS Code", ""),
                        "type": a.get("Award Type", ""),
                        "description": (a.get("Description", "") or "")[:200]
                    })
                total = data.get("page_metadata", {}).get("total", 0)
                return {"results": results, "total": total}
            return {"results": [], "total": 0}
    except Exception as ex:
        return {"results": [], "total": 0, "error": str(ex)[:100]}

# HTTPX info and httpcore debug output can include the full outbound URL.
# Drop key-bearing request records before any handler can format them.
import logging as _lookup_logging

def _safe_lookup_log(record):
    try:
        return "api_key=" not in record.getMessage().lower()
    except Exception:
        return False

for _logger in ("httpx", "httpcore.http11", "httpcore.http2", "httpcore.connection", "httpcore.proxy"):
    _lookup_logging.getLogger(_logger).addFilter(_safe_lookup_log)

@app.post("/api/lookup-uei")
async def lookup_uei(data: UEILookup, request: Request):
    gu(request)
    uei = data.uei.strip().upper()
    if not uei or len(uei) < 10:
        raise HTTPException(400, "Enter a valid UEI (12 characters)")
    unavailable = {"found": False, "unavailable": True,
                   "message": "Automatic lookup is unavailable. Enter your details manually."}
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            se=SessionLocal()
            try:
                comp=se.query(Company).filter(Company.id==gu(request)["company_id"]).first()
                sam_key=(comp.sam_api_key if comp else "") or env("SAM_ENTITY_API_KEY") or ""
            finally:se.close()
            if not sam_key:
                return unavailable
            r = await c.get("https://api.sam.gov/entity-information/v2/entities", params={"ueiSAM": uei, "api_key": sam_key}, headers={"Accept": "application/json"})
            if r.status_code == 200:
                entities = r.json().get("entityData", [])
                if entities:
                    e = entities[0]; reg = e.get("entityRegistration", {}); core = e.get("coreData", {}); assertions = e.get("assertions", {})
                    name = reg.get("legalBusinessName", "") or reg.get("dbaName", "")
                    phys = core.get("physicalAddress", {}) or {}; state = phys.get("stateOrProvinceCode", "")
                    naics_list = [str(n.get("naicsCode", "")) for n in (assertions.get("goodsAndServices", {}).get("naicsList", []) or []) if n.get("naicsCode")]
                    certs = []
                    for b in (core.get("businessTypes", {}).get("businessTypeList", []) or []):
                        bt = b.get("businessTypeDesc", "")
                        btl = bt.lower().replace("-"," ")
                        if "service disabled veteran" in btl: certs.append("SDVOSB")
                        elif "veteran" in btl and "owned" in btl: certs.append("VOSB")
                        elif "8(a)" in bt: certs.append("8(a)")
                        elif "hubzone" in btl: certs.append("HUBZone")
                        elif "woman owned" in btl: certs.append("WOSB")
                    se = SessionLocal()
                    try:                     # kept only as "what SAM.gov showed for this UEI on this date" (app/eligibility.py)
                        c_ = se.query(Company).filter(Company.id == gu(request)["company_id"]).first()
                        if c_:
                            c_.verified = {"source": "SAM.gov entity record", "checked_on": date.today().isoformat(), "uei": uei, "registration_status": reg.get("registrationStatus", ""),
                                           "registration_expires": (reg.get("registrationExpirationDate") or "")[:10], "certifications": sorted(set(certs))}; se.commit()
                    finally: se.close()
                    return {"found": True, "name": name, "uei": uei, "cage": reg.get("cageCode", ""), "state": state, "naics": naics_list, "certifications": list(set(certs)), "regions": [state] if state else []}
            if r.status_code not in (200, 404):
                return unavailable
            return {"found": False, "message": "UEI not found. Check the number."}
    except Exception:
        # Never forward or log an upstream exception. It can include a key.
        return unavailable

# Dec 24 cycle: proposals, past performance, field reports, notifications (app/routes_v3.py, app/routes_ops.py)
from app.routes_v3 import router as _v3_router
from app.routes_ops import router as _ops_router
app.include_router(_v3_router)
app.include_router(_ops_router)
from app.routes_cal import router as _cal_router
from app import routes_own as ROWN
app.include_router(ROWN.router)
from app import routes_attach as RATT
app.include_router(RATT.router)
app.include_router(_cal_router)
