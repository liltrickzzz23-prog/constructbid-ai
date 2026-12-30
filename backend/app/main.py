"""
ConstructBid AI v8 — Full SaaS with AI chat, onboarding, weekly digest.
"""
from fastapi import FastAPI,HTTPException,Request,BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from typing import Optional
import re as _re
import json,os,uuid,httpx,asyncio,re,base64,bcrypt,jwt,stripe,hmac,hashlib
from datetime import datetime,date,timedelta
from contextlib import asynccontextmanager
from app.database import init_db,SessionLocal,User,Company,Opportunity,Project,SavedSearch,Document,Partner,ContentSnippet,EntityCache,CompanySync,CompanyAccess,CompanySetting,PublicNotice,EmailLog,OutageCredit,SentItem
from app import access as ACCESS
from app import geo as GEO
from app import signin as SIGNIN
from app import harden as HARDEN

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
    "stripe_subscription_id":c.stripe_subscription_id or"","theme":c.theme or"dark-blue",
    "trial_ends_at":c.trial_ends_at.isoformat() if c.trial_ends_at else None}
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
    return (st.geo_scope if st and st.geo_scope in GEO.SCOPES else None) or GEO.default_scope(cd)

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
    "set_aside":o.set_aside or"","scope":o.scope or"","status":o.status or"new","source":o.source or"manual",
    "notes":o.notes or"","outcome":o.outcome or"","outcome_value":o.outcome_value or 0,
    "sam_notice_id":o.sam_notice_id,"sam_sol_number":o.sam_sol_number or"",
    "sam_posted_date":o.sam_posted_date or"","sam_type":o.sam_type or"","sam_link":o.sam_link or"","poc_name":getattr(o,"poc_name","")or"","poc_email":getattr(o,"poc_email","")or"","poc_phone":getattr(o,"poc_phone","")or""}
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
def ct(u,c,h=None):return jwt.encode({"user_id":u,"company_id":c,**({"pw":HARDEN.mark(h)} if h else {}),"exp":datetime.utcnow()+timedelta(days=30)},JWT_SECRET,algorithm="HS256")
def gu(r):
    a=r.headers.get("Authorization","")
    if not a.startswith("Bearer "):raise HTTPException(401,"Not logged in")
    try:p=jwt.decode(a[7:],JWT_SECRET,algorithms=["HS256"]);v={"user_id":p["user_id"],"company_id":p["company_id"]}
    except jwt.ExpiredSignatureError:raise HTTPException(401,"Session expired")
    except:raise HTTPException(401,"Invalid token")
    HARDEN.session(p);return v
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
        dl=(c.trial_ends_at-datetime.utcnow()).days;i["trial_days_left"]=max(0,dl)
        if dl<0:i["plan_status"]="expired"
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
    ak=set(SK)|dk|(set(CEMETERY_KW) if does_cem else set())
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
async def fetch_sam(company,days=30):
    ak=company.get("sam_api_key","")
    if not ak:return[]
    pf=(date.today()-timedelta(days=days)).strftime("%m/%d/%Y");pt=date.today().strftime("%m/%d/%Y")
    nc=company.get("naics",[]);pp=["8122","2362","5617","2382","5612","2379","2389"]
    pri=[n for n in nc if any(n.startswith(p) for p in pp)];oth=[n for n in nc if n not in pri]
    codes=(pri+oth)[:8];opps=[]
    se=SessionLocal()
    try:eids={o.sam_notice_id for o in se.query(Opportunity.sam_notice_id).filter(Opportunity.sam_notice_id.isnot(None),Opportunity.company_id==company["id"]).all()}
    finally:se.close()
    calls=0
    async with httpx.AsyncClient(timeout=30) as cl:
        for naics in codes:
            try:
                if calls>0:await asyncio.sleep(1.5)
                r=await cl.get(SAM_URL,params={"api_key":ak,"limit":100,"offset":0,"postedFrom":pf,"postedTo":pt,"ncode":naics,"ptype":"p,o,k"})
                calls+=1
                if r.status_code==429:break
                if r.status_code!=200:continue
                for s in r.json().get("opportunitiesData",[]):
                    nid=s.get("noticeId","")
                    if nid in eids:continue
                    eids.add(nid)
                    sa=SA_MAP.get(s.get("typeOfSetAside")or"",s.get("typeOfSetAside")or"Full & Open")
                    pop=s.get("placeOfPerformance",{})or{};ps=""
                    if pop:so=pop.get("state",{})or{};ps=so.get("code","") if isinstance(so,dict) else ""
                    dl=s.get("responseDeadLine")or"";dd=""
                    if dl:
                        for f in["%Y-%m-%d","%m/%d/%Y"]:
                            try:dd=datetime.strptime(dl[:10],f).strftime("%Y-%m-%d");break
                            except:pass
                    if dd:
                        try:
                            if datetime.strptime(dd,"%Y-%m-%d").date()<date.today():continue
                        except:pass
                    aw=s.get("award",{})or{}
                    try:v=float(aw.get("amount",0)or 0)
                    except:v=0
                    pocs=s.get("pointOfContact",[])or[]
                    poc=pocs[0] if pocs else {}
                    poc_name=(poc.get("fullName") or "") if isinstance(poc,dict) else ""
                    poc_email=(poc.get("email") or "") if isinstance(poc,dict) else ""
                    poc_phone=(poc.get("phone") or "") if isinstance(poc,dict) else ""
                    opps.append({"id":f"sam-{uuid.uuid4().hex[:8]}","company_id":company["id"],"title":(s.get("title")or"Untitled").strip(),"agency":s.get("fullParentPathName","")or"","naics":s.get("naicsCode")or naics,"location":ps or"","due_date":dd,"value":v,"set_aside":sa,"scope":(s.get("description","")or s.get("title","")or"")[:2000],"status":"new","source":"sam.gov","sam_notice_id":nid,"sam_sol_number":s.get("solicitationNumber",""),"sam_posted_date":s.get("postedDate",""),"sam_type":s.get("type",""),"sam_link":f"https://sam.gov/opp/{nid}/view" if nid else "","poc_name":poc_name,"poc_email":poc_email,"poc_phone":poc_phone})
            except Exception as e:print(f"SAM error: {e}")
    return opps

# Auto-refresh + weekly digest
ARH=6;ars={"last_run":None,"next_run":None,"last_result":None,"running":False}
digest_tracker={}

def background_jobs_enabled():
    """Notifications, digests and SAM.gov syncs only run in the production environment.
    On Railway, any other environment (forks, previews, staging) has them off unless
    ENABLE_BACKGROUND_JOBS=1 is set. DISABLE_BACKGROUND_JOBS=1 turns them off anywhere."""
    if os.environ.get("DISABLE_BACKGROUND_JOBS","").lower() in("1","true","yes"):return False
    if os.environ.get("ENABLE_BACKGROUND_JOBS","").lower() in("1","true","yes"):return True
    rn=os.environ.get("RAILWAY_ENVIRONMENT_NAME")
    return rn is None or rn=="production"

async def run_matching(se,trigger="scheduled",company_ids=None):
    """Match the central SAM.gov data to every company with active access. Customers don't need their own key.
    Without access: no new matches or notifications (matching is marked paused). First match, or first match after
    access returns: a silent backfill of currently active notices, so the dashboard fills without an email flood."""
    from app import sync as SYNC
    run=SYNC.start_run(se,"match",trigger);totals={"companies":0,"added":0,"updated":0,"backfilled_companies":0,"paused_companies":0,"failed_companies":0}
    try:
        for comp in se.query(Company).all():
            if company_ids and comp.id not in company_ids:continue
            cd=c2d(comp)
            if not check_sub(comp):
                cs=se.get(CompanySync,comp.id)
                if not cs:cs=CompanySync(company_id=comp.id,last_counts={});se.add(cs)
                if not cs.paused_since:cs.paused_since=datetime.utcnow()
                se.commit();totals["paused_companies"]+=1;continue
            if not cd.get("naics"):continue
            try:
                se.commit()                                  # hold no connection while the worker thread matches
                c,nfy=await SYNC.match_company_off_loop(cd,score)
            except Exception as e:
                se.rollback()
                st=se.get(CompanySync,comp.id)
                if st:st.last_error=SYNC.redact(str(e));se.commit()
                totals["failed_companies"]+=1;print(f"[SYNC] match failed for {comp.id}: {SYNC.redact(e)}");continue
            nm=cd.get("notify_min_score",75);sc_=geo_scope(se,cd)
            nfy=[x for x in nfy if x.get("score",0)>=nm and GEO.visible(sc_ if sc_!="outside" else GEO.default_scope(cd),GEO.geo_class(x.get("pop_state") or x.get("location"),cd,x.get("pop_country","")))]
            if nfy and background_jobs_enabled():await send_notif(cd,nfy)
            totals["companies"]+=1;totals["added"]+=c["added"];totals["updated"]+=c.get("updated",0);totals["backfilled_companies"]+=1 if c["recovery"] else 0
        if totals["failed_companies"]:
            await SYNC.alert(se,"match_partial",f"Matching failed for {totals['failed_companies']} companies; see admin health.")
        SYNC.finish_run(se,run,True,totals,new_count_key="added")
    except Exception as e:
        se.rollback();SYNC.finish_run(se,run,False,totals,SYNC.classify(e) or "other",str(e))
        await SYNC.alert(se,"match_failed",f"Matching failed: {e}")
    return totals

async def match_one_company(cid,trigger):
    """Background job: match one company now (after subscribing, reactivation, or a NAICS change).
    If the company uses NAICS codes no stored notices cover yet, import those codes from SAM.gov's file first."""
    from app import sync as SYNC
    se=SessionLocal()
    try:
        c=se.get(Company,cid)
        new=SYNC.uncovered_naics(se,(c.naics or []) if c else [])
        if new:
            se.close();await SYNC.run_extract_sync("naics_added",add_naics=new);se=SessionLocal()
        await run_matching(se,trigger=trigger,company_ids={cid})
    except Exception as e:print(f"[SYNC] {trigger} for {cid} failed: {e}")
    finally:se.close()

async def ar_loop():
    """Every ARH hours: refresh the central copy of SAM.gov's daily public extract when it is a day old,
    match it to every company, send digests, and run the watchdog."""
    from app import sync as SYNC
    await asyncio.sleep(10)
    while True:
        se=SessionLocal();lock=SYNC.job_lock("scheduled-loop")
        try:
            if not lock.acquire():                       # another instance (e.g. an overlapping deploy) is already running it
                print("[SYNC] another instance holds the scheduled-job lock; skipping this round");se.close();await asyncio.sleep(ARH*3600);continue
            ars["running"]=True;ars["last_run"]=datetime.now().isoformat()
            h=SYNC.health(se)
            if h["hours_since_success"] is None or h["hours_since_success"]>=20:
                se.close();await SYNC.run_extract_sync("scheduled");se=SessionLocal()
            t=await run_matching(se)
            ars["last_result"]=f"Added {t['added']} across {t['companies']} companies"
            for comp in se.query(Company).all():
                try:await maybe_send_digest(se,comp,c2d(comp))
                except Exception as e:print(f"[DIGEST] {comp.id}: {SYNC.redact(e)}")
                try:await maybe_send_weekly_report(se,comp,c2d(comp))
                except Exception as e:print(f"[WEEKLY] {comp.id}: {SYNC.redact(e)}")
            await SYNC.watchdog(se)
        except Exception as e:
            se.rollback();ars["last_result"]=SYNC.redact(str(e))[:100];print(f"[SYNC] loop error: {SYNC.redact(e)}")
            try:await SYNC.alert(se,"loop_error",f"Scheduled sync loop error: {e}")
            except Exception:pass
        finally:
            ars["running"]=False;lock.release();se.close()
        ars["next_run"]=(datetime.now()+timedelta(hours=ARH)).isoformat()
        await asyncio.sleep(ARH*3600)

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
    for o in se.query(Opportunity).filter(Opportunity.company_id==cid,Opportunity.created_at>=lookback).all():
        sc=score(o2d(o),cd)
        if sc["score"]>=nm and GEO.visible(scope_ if scope_!="outside" else GEO.default_scope(cd),GEO.geo_class(o.location,cd)):od=o2d(o);od.update(sc);fresh.append(od)
    fresh.sort(key=lambda x:x["score"],reverse=True)
    if fresh:await send_opportunity_digest(cd,fresh,"Daily Digest" if freq=="daily" else "Weekly Digest")
    digest_tracker[cid]=str(today)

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
    init_db()
    try:await EMAIL.ensure_webhook()   # registers this environment's Resend delivery webhook once; secret fetched at runtime, never logged
    except Exception as e:print(f"[EMAIL] webhook setup: {type(e).__name__}")
    print(f"[EMAIL] customer email mode at startup: {EMAIL.mode()}")
    if not(background_jobs_enabled() or os.environ.get("SYNC_SCHEDULER","")=="1"):
        print("[BG] Background jobs disabled for this environment");yield;return
    task=asyncio.create_task(ar_loop());yield;task.cancel()

app=FastAPI(title="ConstructBid AI",version="8.0.0",lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)   # no public list of every address
app.add_middleware(HARDEN.BodyLimit)
app.middleware("http")(HARDEN.headers)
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
PREVIEW_OPEN_PATHS={("POST","/api/webhooks/resend")}   # signature-checked by the handler itself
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
    notify_enabled:Optional[bool]=None;notify_min_score:Optional[int]=None;theme:Optional[str]=None
class OppCreate(BaseModel):
    title:str;agency:str;naics:str;location:str;due_date:str;value:float;set_aside:str;scope:str
class OppUpdate(BaseModel):
    status:Optional[str]=None;notes:Optional[str]=None;outcome:Optional[str]=None;outcome_value:Optional[float]=None;value:Optional[float]=None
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
    t={"executive":f"EXECUTIVE SUMMARY — DRAFT\n\n{c['name']} is pleased to submit this proposal for {o['title']} in response to {o.get('agency','')}.\n\nAs a certified {', '.join(c.get('certifications',[]))} firm, {c['name']} brings proven experience in {', '.join(c.get('services','')[:3])}.\n\nWith bonding of ${c.get('bonding_capacity',0)/1e6:.1f}M across {', '.join(c.get('regions',[]))}, we are well-positioned.\n\n[ADD: Approach]\n[ADD: Differentiators]\n[ADD: Timeline]",
    "technical":f"TECHNICAL APPROACH — DRAFT\n\nProject Understanding:\n{o.get('scope','[Not provided]')}\n\nPhase 1 — Mobilization\n- Site assessment\n- Work plan\n- Safety/QC plans\n\nPhase 2 — Execution\n- [ADD: Tasks]\n- QC inspections\n- Daily reporting\n\nPhase 3 — Closeout\n- Final inspections\n- As-built docs\n- Site restoration",
    "pastPerformance":"PAST PERFORMANCE — DRAFT\n\n"+("\n\n".join([f"{i+1}. {p['name']}\n   Client: {p['client']}\n   Value: ${p['value']:,.0f}\n   Year: {p['year']}\n   Scope: {p['scope']}" for i,p in enumerate(past)]) if past else "[No projects yet]"),
    "staffing":"STAFFING PLAN — DRAFT\n\n1. Project Manager — [Name]\n2. Superintendent — [Name]\n3. Safety Officer — [Certs]\n4. QC Manager — [Certs]",
    "compliance":"COMPLIANCE CHECKLIST\n\n"+"\n".join([f"[ ] {x} current" for x in c.get("certifications",[])])+f"\n[ ] NAICS {o.get('naics','')} confirmed\n[ ] Bonding sufficient\n[ ] Insurance current\n[ ] Licenses obtained"}
    return t.get(sec,"Not found.")

# ═══ ROUTES ═══
@app.get("/",response_class=HTMLResponse)
def landing():
    for p in[os.path.join(os.path.dirname(__file__),"..","..","landing.html"),os.path.join(os.path.dirname(__file__),"..","landing.html")]:
        if os.path.exists(p):
            with open(p) as f:return HTMLResponse(f.read())
    return HTMLResponse('<meta http-equiv="refresh" content="0;url=/dashboard">')

@app.get("/api/status")
def status():return{"app":"ConstructBid AI","version":"8.0.0","status":"running"}

@app.get("/dashboard",response_class=HTMLResponse)
def dashboard():
    for p in[os.path.join(os.path.dirname(__file__),"..","..","constructbid-ai-dashboard.html"),os.path.join(os.path.dirname(__file__),"..","constructbid-ai-dashboard.html")]:
        if os.path.exists(p):
            with open(p) as f:return HTMLResponse(f.read())
    return HTMLResponse("<h1>Dashboard not found</h1>",status_code=404)

# Auth
@app.post("/api/signup")
def signup(d:SignupReq,background_tasks:BackgroundTasks,request:Request):
    HARDEN.password(d.password,d.email,d.company_name or "");HARDEN.signup(request)
    se=SessionLocal()
    try:
        if se.query(User).filter(User.email==d.email.lower().strip()).first():raise HTTPException(400,"Email taken")
        cid=f"co-{uuid.uuid4().hex[:8]}";uid=f"usr-{uuid.uuid4().hex[:8]}"
        te=datetime.utcnow()+timedelta(days=TRIAL_DAYS)
        co=Company(id=cid,name=d.company_name or"My Company",plan_status="trial",trial_ends_at=te)
        us=User(id=uid,email=d.email.lower().strip(),password_hash=hp(d.password),name=d.name or"",company_id=cid)
        se.add(co);se.add(us);se.commit()
        background_tasks.add_task(send_onboarding,co.name,us.name or "",us.email,cid)   # gated by CUSTOMER_EMAIL_MODE
        return{"token":ct(uid,cid,us.password_hash),"user":{"id":uid,"email":us.email,"name":us.name,"company_id":cid},"company":{"id":cid,"name":co.name,"plan_status":"trial","trial_days_left":TRIAL_DAYS},"is_new":True}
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
        return{"token":ct(u.id,u.company_id,u.password_hash),"user":{"id":u.id,"email":u.email,"name":u.name,"company_id":u.company_id},"company":{"id":co.id,"name":co.name,"theme":co.theme or"dark-blue",**pi} if co else None}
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
            {"key":"docs","label":"Upload a capability statement","done":has_docs,"tip":"Company tab → Documents. Keep your key docs in one place"},
            {"key":"snippet","label":"Save a Content Library snippet","done":has_snippet,"tip":"Company tab → Content Library. Save reusable proposal content once, reuse it everywhere"},
            {"key":"notify","label":"Set your notification preferences","done":bool(cd.get("notify_email")),"tip":"Company tab → Settings. Get emailed when strong-fit contracts drop"},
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

@app.get("/api/recompetes")
async def recompetes(request:Request):
    u=gu(request);se=SessionLocal()
    try:
        co=se.query(Company).filter(Company.id==u["company_id"]).first()
        if not co:raise HTTPException(404,"Company not found")
        raw=co.naics if isinstance(co.naics,list) else [x.strip() for x in str(co.naics or "").replace(";",",").split(",")];naics_list=[str(n).strip() for n in (raw or []) if str(n).strip()]
        if not naics_list:return{"recompetes":[],"note":"Add NAICS codes to your company profile to see expiring contracts in your space."}
        naics_list=naics_list[:4]
        ck="recompete|"+"|".join(sorted(naics_list))
        cached=se.query(EntityCache).filter(EntityCache.cache_key==ck).first()
        if cached and cached.fetched_at and (datetime.utcnow()-cached.fetched_at).days<7:
            return{"recompetes":cached.payload or [],"cached":True}
        today=datetime.utcnow().date()
        horizon=today+timedelta(days=365)
        results=[]
        try:
            async with httpx.AsyncClient(timeout=25) as c:
                for page in range(1,4):
                    r=await c.post("https://api.usaspending.gov/api/v2/search/spending_by_award/",json={
                        "filters":{"award_type_codes":["A","B","C","D"],"naics_codes":naics_list,
                            "time_period":[{"start_date":(today-timedelta(days=1825)).isoformat(),"end_date":today.isoformat()}]},
                        "fields":["Award ID","Recipient Name","Award Amount","Awarding Agency","Start Date","End Date","NAICS"],
                        "sort":"Award Amount","order":"desc","limit":100,"page":page})
                    if r.status_code!=200:break
                    batch=r.json().get("results",[])
                    if not batch:break
                    results.extend(batch)
                    if len(batch)<100:break
        except Exception as ex:
            print(f"[RECOMPETES] API error: {ex}")
            return{"recompetes":[],"note":"Recompete data temporarily unavailable. Try again shortly."}
        recs=[]
        for a in results:
            ed=a.get("End Date")
            if not ed:continue
            try:edd=datetime.strptime(ed,"%Y-%m-%d").date()
            except:continue
            if today<=edd<=horizon:
                months=round((edd-today).days/30.4,1)
                n=a.get("NAICS") or {}
                recs.append({"award_id":a.get("Award ID",""),"incumbent":a.get("Recipient Name",""),
                    "agency":a.get("Awarding Agency",""),"value":a.get("Award Amount",0),
                    "end_date":ed,"months_out":months,"naics":n.get("code","") if isinstance(n,dict) else str(n)})
        recs.sort(key=lambda x:x["end_date"])
        recs=recs[:50]
        import uuid as uu
        if cached:cached.payload=recs;cached.fetched_at=datetime.utcnow()
        else:se.add(EntityCache(id=uu.uuid4().hex[:12],cache_key=ck,payload=recs,fetched_at=datetime.utcnow()))
        se.commit()
        return{"recompetes":recs,"cached":False}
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
    finally:se.close()

    ak=env("ANTHROPIC_API_KEY")
    if not ak:raise HTTPException(400,"AI not configured. Add ANTHROPIC_API_KEY to environment.")

    prompt=f"""You are an expert government contracting advisor helping a contractor evaluate a bid opportunity.

Company Profile:
- Name: {cd.get('name','')}
- Services: {', '.join(cd.get('services',[]))}
- Certifications: {', '.join(cd.get('certifications',[]))}
- NAICS Codes: {', '.join(cd.get('naics',[]))}
- Bonding: ${cd.get('bonding_capacity',0)/1e6:.1f}M
- Regions: {', '.join(cd.get('regions',[]))}

Opportunity:
- Title: {od.get('title','')}
- Agency: {od.get('agency','')}
- NAICS: {od.get('naics','')}
- Set-Aside: {od.get('set_aside','')}
- Location: {od.get('location','')}
- Value: ${od.get('value',0)/1e6:.1f}M
- Due Date: {od.get('due_date','')}
- Scope: {od.get('scope','')}

AI Score: {sc['score']}/100 ({sc['recommendation']})
Reasons: {'; '.join(sc['reasons'])}

Answer the user's question concisely and specifically about this opportunity. Be direct and actionable. If they ask "can we win this?" give honest odds and explain why.

User question: {req.question}"""

    try:
        async with httpx.AsyncClient(timeout=30) as c:
            r=await c.post("https://api.anthropic.com/v1/messages",
                headers={"x-api-key":ak,"anthropic-version":"2023-06-01","content-type":"application/json"},
                json={"model":"claude-sonnet-4-6","max_tokens":800,"messages":[{"role":"user","content":prompt}]})
            if r.status_code==200:
                txt="".join(b["text"] for b in r.json().get("content",[]) if b.get("type")=="text")
                return{"answer":txt,"score":sc["score"],"recommendation":sc["recommendation"]}
            else:
                raise HTTPException(500,f"AI error: {r.status_code}")
    except HTTPException:raise
    except Exception as e:raise HTTPException(500,f"AI error: {str(e)[:100]}")

# Company
@app.get("/api/company")
def get_co(request:Request):
    u=gu(request);se=SessionLocal()
    try:
        c=se.query(Company).filter(Company.id==u["company_id"]).first()
        if not c:raise HTTPException(404)
        d=c2d(c);k=d.pop("sam_api_key","") or "";d["sam_api_key_set"]=bool(k);d["sam_api_key_preview"]=(k[:4]+"…") if k else ""   # the key itself never goes to the browser
        d.pop("stripe_customer_id",None);d.pop("stripe_subscription_id",None)
        d.update(plan_info(c));return d
    finally:se.close()

@app.put("/api/company")
def upd_co(data:CompanyUpd,request:Request,bg:BackgroundTasks):
    u=gu(request);se=SessionLocal()
    try:
        c=se.query(Company).filter(Company.id==u["company_id"]).first()
        if not c:raise HTTPException(404)
        before=sorted(c.naics or [])
        for k,v in data.dict().items():
            if v is None:continue
            if k=="sam_api_key" and not str(v).strip():continue      # the key is never sent to the browser, so a blank field means "keep it"
            if k=="name" and not str(v).strip():raise HTTPException(400,"Company name can't be empty")
            if k=="digest_frequency" and v not in("off","daily","weekly"):raise HTTPException(400,"Digest must be off, daily or weekly")
            if k=="notify_min_score" and not 0<=int(v)<=100:raise HTTPException(400,"Minimum score must be 0 to 100")
            setattr(c,k,v)
        c.updated_at=datetime.utcnow();se.commit()
        if sorted(c.naics or [])!=before and c.naics and check_sub(c):bg.add_task(match_one_company,c.id,"profile_change")
        d=c2d(c);k=d.pop("sam_api_key","") or "";d["sam_api_key_set"]=bool(k);d.pop("stripe_customer_id",None);d.pop("stripe_subscription_id",None)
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
        info=notice_info(se,[o.sam_notice_id for o in opps if o.source=="sam.gov"])
        from app import sync as SYNC
        cov=SYNC.covered_naics(se)   # NAICS codes today's file was imported for (None = every notice stored)
        rows=[]
        for o in opps:
            d=o2d(o);ni=info.get(o.sam_notice_id) or {}
            if o.source!="sam.gov":d["sam_active"]=True
            elif ni:d["sam_active"]=ni["active"]
            else:
                # Not in the central copy. If today's file was imported for this NAICS code, the notice isn't in
                # SAM.gov's active file any more (archived, cancelled or replaced). Without a recent import, say nothing.
                d["sam_active"]=not (o.sam_notice_id and (cov is None or (cov and SYNC._naics_match(o.naics or "",cov))))
            d["geo"]=GEO.geo_class(ni.get("state") or o.location,cd,ni.get("country",""))
            d["deadline_raw"]=ni.get("raw") if ni.get("raw") and ni.get("due")==(o.due_date or "") else ""   # time and UTC offset as SAM.gov lists them
            d["expired"]=bool(o.due_date) and (o.due_date or "")[:10]<date.today().isoformat()   # deadline has passed (also after a correction into the past)
            rows.append({**d,**score(o2d(o),cd)})
        return sorted(rows,key=lambda x:x["score"],reverse=True)
    finally:se.close()

@app.post("/api/opportunities")
def create_opp(data:OppCreate,request:Request):
    u=gu(request);se=SessionLocal()
    try:
        o=Opportunity(id=f"opp-{uuid.uuid4().hex[:16]}",company_id=u["company_id"],**data.dict(),source="manual")
        se.add(o);se.commit()
        c=se.query(Company).filter(Company.id==u["company_id"]).first()
        return{**o2d(o),**score(o2d(o),c2d(c) if c else{})}
    finally:se.close()

@app.put("/api/opportunities/{oid}")
def update_opp(oid:str,data:OppUpdate,request:Request):
    u=gu(request);se=SessionLocal()
    try:
        o=se.query(Opportunity).filter(Opportunity.id==oid,Opportunity.company_id==u["company_id"]).first()
        if not o:raise HTTPException(404)
        if data.status is not None:o.status=data.status
        if data.notes is not None:o.notes=data.notes
        if data.outcome is not None:o.outcome=data.outcome
        if data.outcome_value is not None:o.outcome_value=data.outcome_value
        if data.value is not None:o.value=data.value
        se.commit();return o2d(o)
    finally:se.close()

@app.delete("/api/opportunities/{oid}")
def del_opp(oid:str,request:Request):
    u=gu(request);se=SessionLocal()
    try:
        o=se.query(Opportunity).filter(Opportunity.id==oid,Opportunity.company_id==u["company_id"]).first()
        if not o:raise HTTPException(404)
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
            st=o.status or"new";oc=o.outcome or""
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
    """Manual 'Check SAM.gov': match ConstructBid's latest copy of SAM.gov data to this company now.
    Never deletes or changes existing opportunities. No customer SAM.gov key is needed."""
    from app import sync as SYNC
    u=gu(request);se=SessionLocal()
    try:
        c=se.query(Company).filter(Company.id==u["company_id"]).first()
        if not c:raise HTTPException(404)
        h=SYNC.health(se)
        recent=se.query(SYNC.SyncRun).filter(SYNC.SyncRun.kind=="extract",SYNC.SyncRun.started_at>=datetime.utcnow()-timedelta(hours=1)).first()
        if (h["hours_since_success"] is None or h["hours_since_success"]>24) and not recent:
            se.close();await SYNC.run_extract_sync("manual");se=SessionLocal();h=SYNC.health(se)
        before=se.query(Opportunity).filter(Opportunity.company_id==u["company_id"]).count()
        await run_matching(se,trigger="manual",company_ids={u["company_id"]})
        st=se.get(SYNC.CompanySync,u["company_id"]);cnt=(st.last_counts if st else {}) or {}
        msg=None
        if h["last_success_at"] is None:msg="ConstructBid couldn't download SAM.gov data yet. Your existing opportunities were kept and the team has been alerted."
        elif h["stale_for_customers"]:msg=f"SAM.gov data was last updated {int(h['hours_since_success'])} hours ago. Your existing opportunities were kept and the team has been alerted."
        elif not cnt.get("added"):msg="Checked the latest SAM.gov data. No new matching opportunities."
        return{"cleared":0,"kept":before,"fetched":cnt.get("candidates",0),"added":cnt.get("added",0),"skipped":cnt.get("skipped_existing",0),"message":msg,"data_as_of":h["last_success_at"]}
    finally:se.close()

class GeoReq(BaseModel):
    scope:str

@app.get("/api/settings/geo")
def get_geo(request:Request):
    u=gu(request);se=SessionLocal()
    try:
        c=se.query(Company).filter(Company.id==u["company_id"]).first();cd=c2d(c) if c else{}
        st=se.get(CompanySetting,u["company_id"])
        return{"scope":geo_scope(se,cd),"saved":bool(st and st.geo_scope),"default":GEO.default_scope(cd),"nationwide_coverage":GEO.is_nationwide(cd),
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
    """Integration health: sync history, alerts, and which customers are affected. Never shows credentials."""
    _require_admin(request)
    from app import sync as SYNC
    se=SessionLocal()
    try:
        h=await SYNC.watchdog(se)
        runs=se.query(SYNC.SyncRun).order_by(SYNC.SyncRun.started_at.desc()).limit(30).all()
        alerts=se.query(SYNC.AdminAlert).order_by(SYNC.AdminAlert.created_at.desc()).limit(20).all()
        comps=[]
        for c in se.query(Company).all():
            st=se.get(SYNC.CompanySync,c.id)
            newest=se.query(Opportunity.created_at).filter(Opportunity.company_id==c.id).order_by(Opportunity.created_at.desc()).first()
            lsa=st.last_success_at if st else None
            comps.append({"id":c.id,"name":(c.name or "").strip(),"plan":c.plan_status,"access":ACCESS.access_state(c,se),"naics":c.naics or [],
                "matching_paused_since":st.paused_since.isoformat() if st and st.paused_since else None,
                "opportunities":se.query(Opportunity).filter(Opportunity.company_id==c.id).count(),
                "newest_opportunity_at":newest[0].isoformat() if newest and newest[0] else None,
                "last_match_at":lsa.isoformat() if lsa else None,"last_error":st.last_error if st else None,"last_counts":st.last_counts if st else None,
                "affected":(not lsa) or (datetime.utcnow()-lsa).total_seconds()>36*3600 or not c.naics})
        return{"health":h,"public_notices":{"total":se.query(SYNC.PublicNotice).count(),"active":se.query(SYNC.PublicNotice).filter(SYNC.PublicNotice.active!="No").count()},
            "runs":[{"kind":r.kind,"trigger":r.trigger,"status":r.status,"started_at":r.started_at.isoformat(),"finished_at":r.finished_at.isoformat() if r.finished_at else None,
                "counts":r.counts,"error":(r.error_kind+": "+(r.error_detail or "")) if r.error_kind else None,"attempts":r.attempts} for r in runs],
            "alerts":[{"kind":a.kind,"message":a.message,"at":a.created_at.isoformat(),"delivered":a.delivered} for a in alerts],
            "companies":comps,
            "alerting":{"email_configured":bool(os.environ.get("RESEND_API_KEY") and os.environ.get("ADMIN_ALERT_EMAIL")),"scheduler_on":background_jobs_enabled()}}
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

@app.get("/api/settings/email")
def get_email_settings(request:Request):
    u=gu(request);se=SessionLocal()
    try:cs_=se.get(CompanySetting,u["company_id"]);return{"weekly_report":True if cs_ is None or cs_.weekly_report is None else bool(cs_.weekly_report)}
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
4. Write in confident, professional prose. Mark any company-specific detail the contractor must fill in with [BRACKETS].

COMPANY:
- Name: {cd.get('name','')}
- Certifications: {', '.join(cd.get('certifications',[]))}
- NAICS: {', '.join(cd.get('naics',[]))}
- Services: {', '.join(cd.get('services',[]))}
- Bonding: ${cd.get('bonding_capacity',0)/1e6:.1f}M
- Regions: {', '.join(cd.get('regions',[]))}

OPPORTUNITY:
- Title: {od.get('title','')}
- Agency: {od.get('agency','')}
- NAICS: {od.get('naics','')}
- Set-Aside: {od.get('set_aside','')}
- Value: ${od.get('value',0)/1e6:.1f}M
- Scope: {od.get('scope','')[:1500]}

PAST PERFORMANCE ON FILE:
{past_txt}

Write only the proposal section content. No preamble, no meta-commentary."""

    try:
        async with httpx.AsyncClient(timeout=45) as client:
            r=await client.post("https://api.anthropic.com/v1/messages",
                headers={"x-api-key":ak,"anthropic-version":"2023-06-01","content-type":"application/json"},
                json={"model":"claude-sonnet-4-6","max_tokens":1500,"messages":[{"role":"user","content":prompt}]})
            if r.status_code==200:
                txt="".join(b["text"] for b in r.json().get("content",[]) if b.get("type")=="text")
                return{"section":req.section,"content":txt}
            else:
                return{"section":req.section,"content":gen_prop(req.section,od,cd,ps)}
    except Exception:
        return{"section":req.section,"content":gen_prop(req.section,od,cd,ps)}

@app.post("/api/field-report")
def field_report(req:FRReq,request:Request):
    gu(request);today=datetime.now().strftime("%A, %B %d, %Y")
    return{"report":f"DAILY FIELD REPORT\n{'━'*40}\nDate: {today}\nProject: {req.project_name}\nPrepared by: [Name]\n\n─── WORK PERFORMED ───\n{req.notes}\n\n─── LABOR ───\n• Crew: [#]\n• Subs: [List]\n\n─── ISSUES ───\n• [Describe]\n\n─── SAFETY ───\n• Incidents: None\n\n─── TOMORROW ───\n• [Plan]\n{'━'*40}"}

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
@app.post("/api/create-checkout")
def checkout(request:Request):
    u=gu(request)
    if not STRIPE_SECRET or not STRIPE_PRICE_ID:raise HTTPException(500,"Stripe not configured")
    se=SessionLocal()
    try:
        co=se.query(Company).filter(Company.id==u["company_id"]).first()
        us=se.query(User).filter(User.id==u["user_id"]).first()
        if not co:raise HTTPException(404)
        if co.stripe_customer_id:cust_id=co.stripe_customer_id
        else:
            cust=stripe.Customer.create(email=us.email,name=co.name,metadata={"company_id":co.id})
            co.stripe_customer_id=cust.id;se.commit();cust_id=cust.id
        base=str(request.base_url).rstrip("/")
        sess=stripe.checkout.Session.create(customer=cust_id,allowed_payment_method_types=["card"],line_items=[{"price":STRIPE_PRICE_ID,"quantity":1}],mode="subscription",success_url=f"{base}/dashboard?billing=success",cancel_url=f"{base}/dashboard",metadata={"company_id":co.id})
        return{"checkout_url":sess.url}
    finally:se.close()

@app.post("/api/billing-portal")
def portal(request:Request):
    u=gu(request);se=SessionLocal()
    try:
        co=se.query(Company).filter(Company.id==u["company_id"]).first()
        if not co or not co.stripe_customer_id:raise HTTPException(400,"No billing account")
        base=str(request.base_url).rstrip("/")
        p=stripe.billing_portal.Session.create(customer=co.stripe_customer_id,return_url=f"{base}/dashboard")
        return{"portal_url":p.url}
    finally:se.close()

@app.post("/api/stripe-webhook")
async def webhook(request:Request):
    body=await request.body();sig=request.headers.get("stripe-signature","")
    try:
        if STRIPE_WEBHOOK_SECRET:event=stripe.Webhook.construct_event(body,sig,STRIPE_WEBHOOK_SECRET)
        else:event=json.loads(body)
    except:raise HTTPException(400,"Bad webhook")
    et=event.get("type","") if isinstance(event,dict) else event.type
    d=event.get("data",{}).get("object",{}) if isinstance(event,dict) else event.data.object
    se=SessionLocal()
    try:
        if et=="checkout.session.completed":
            cid=d.get("metadata",{}).get("company_id","")
            if cid:
                co=se.query(Company).filter(Company.id==cid).first()
                if co:
                    co.plan_status="active";co.stripe_subscription_id=d.get("subscription","");se.commit()
                    asyncio.create_task(match_one_company(co.id,"subscribed"))   # fill the dashboard right away, silently
        elif et in("customer.subscription.deleted","customer.subscription.paused"):
            sid=d.get("id","")
            if sid:
                co=se.query(Company).filter(Company.stripe_subscription_id==sid).first()
                if co:co.plan_status="cancelled";se.commit()
        elif et=="invoice.payment_failed":
            cust=d.get("customer","")
            if cust:
                co=se.query(Company).filter(Company.stripe_customer_id==cust).first()
                if co:co.plan_status="expired";se.commit()
    finally:se.close()
    return{"received":True}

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
                r=await c.post("https://api.anthropic.com/v1/messages",headers={"x-api-key":ak,"anthropic-version":"2023-06-01","content-type":"application/json"},json={"model":"claude-sonnet-4-6","max_tokens":1000,"messages":[{"role":"user","content":VP+"\n\nTranscript:\n"+data.transcript}]})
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
        HARDEN.password(password,email)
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
        se.delete(member);se.commit()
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
            HARDEN.password(d["password"],user.email)
            user.password_hash=bcrypt.hashpw(d["password"].encode(),bcrypt.gensalt()).decode()
        se.commit()
        return{"ok":True,"token":ct(user.id,user.company_id,user.password_hash)}   # this browser stays signed in; the others don't
    finally:se.close()

@app.get("/api/capability-statement")
async def gen_capability(request: Request):
    u=gu(request);se=SessionLocal()
    try:
        co=se.query(Company).filter(Company.id==u["company_id"]).first()
        if not co:raise HTTPException(404,"Company not found")
        from reportlab.lib.pagesizes import letter
        from reportlab.pdfgen import canvas
        from reportlab.lib.colors import HexColor
        import io,base64
        buf=io.BytesIO()
        w,h=letter
        c=canvas.Canvas(buf,pagesize=letter)
        # Header bar
        c.setFillColor(HexColor("#0a0f1a"))
        c.rect(0,h-100,w,100,fill=1)
        c.setFillColor(HexColor("#3b82f6"))
        c.rect(0,h-104,w,4,fill=1)
        c.setFillColor(HexColor("#ffffff"))
        c.setFont("Helvetica-Bold",24)
        c.drawString(50,h-55,co.name or"Company Name")
        c.setFont("Helvetica",11)
        c.drawString(50,h-80,"Capability Statement")
        # Core info section
        y=h-140
        c.setFillColor(HexColor("#1a1f2e"))
        c.setFont("Helvetica-Bold",13)
        c.drawString(50,y,"Company Overview")
        y-=5
        c.setStrokeColor(HexColor("#3b82f6"))
        c.setLineWidth(2)
        c.line(50,y,250,y)
        y-=18
        c.setFillColor(HexColor("#333333"))
        c.setFont("Helvetica",10)
        services=co.services or[]
        if services:
            c.drawString(50,y,"Services: "+", ".join(services[:8]))
            y-=16
        certs=co.certifications or[]
        if certs:
            c.drawString(50,y,"Certifications: "+", ".join(certs))
            y-=16
        regions=co.regions or[]
        if regions:
            c.drawString(50,y,"Regions: "+", ".join(regions))
            y-=16
        if co.bonding_capacity:
            c.drawString(50,y,"Bonding Capacity: $"+"{:,.0f}".format(co.bonding_capacity))
            y-=16
        # NAICS section
        y-=15
        c.setFillColor(HexColor("#1a1f2e"))
        c.setFont("Helvetica-Bold",13)
        c.drawString(50,y,"NAICS Codes")
        y-=5
        c.setStrokeColor(HexColor("#3b82f6"))
        c.line(50,y,200,y)
        y-=18
        c.setFillColor(HexColor("#333333"))
        c.setFont("Helvetica",10)
        naics=co.naics or[]
        for i in range(0,len(naics),4):
            row="    ".join(naics[i:i+4])
            c.drawString(50,y,row)
            y-=15
        # Contact section
        y-=15
        c.setFillColor(HexColor("#1a1f2e"))
        c.setFont("Helvetica-Bold",13)
        c.drawString(50,y,"Contact Information")
        y-=5
        c.setStrokeColor(HexColor("#3b82f6"))
        c.line(50,y,250,y)
        y-=18
        c.setFillColor(HexColor("#333333"))
        c.setFont("Helvetica",10)
        if co.notify_email:
            c.drawString(50,y,"Email: "+co.notify_email)
            y-=16
        if co.notify_phone:
            c.drawString(50,y,"Phone: "+co.notify_phone)
            y-=16
        # Footer
        c.setFillColor(HexColor("#3b82f6"))
        c.rect(0,0,w,30,fill=1)
        c.setFillColor(HexColor("#ffffff"))
        c.setFont("Helvetica",8)
        c.drawCentredString(w/2,10,"Generated by ConstructBid AI — constructbidai.com")
        c.save()
        pdf_bytes=buf.getvalue()
        b64=base64.b64encode(pdf_bytes).decode()
        return{"pdf":b64,"filename":(co.name or"Company")+" Capability Statement.pdf"}
    finally:se.close()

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
        return [{"id":d.id,"name":d.name,"category":d.category,"notes":d.notes,"file_type":d.file_type,"created_at":d.created_at.isoformat() if d.created_at else ""} for d in docs]
    finally:se.close()

@app.post("/api/documents")
async def add_document(request: Request):
    u=gu(request);se=SessionLocal()
    try:
        d=await request.json();HARDEN.room_for_document(se,u["company_id"],len(d.get("file_data") or ""))
        import uuid as uu
        did=uu.uuid4().hex[:12]
        doc=Document(id=did,company_id=u["company_id"],name=d.get("name","Untitled"),category=d.get("category","other"),notes=d.get("notes",""),file_data=d.get("file_data",""),file_type=d.get("file_type",""))
        se.add(doc);se.commit()
        return{"ok":True,"id":did}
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
                    return {"found": True, "name": name, "uei": uei, "cage": reg.get("cageCode", ""), "state": state, "naics": naics_list, "certifications": list(set(certs)), "regions": [state] if state else []}
            if r.status_code not in (200, 404):
                return unavailable
            return {"found": False, "message": "UEI not found. Check the number."}
    except Exception:
        # Never forward or log an upstream exception. It can include a key.
        return unavailable