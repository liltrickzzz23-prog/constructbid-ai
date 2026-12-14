"""Frozen copy of the Fit Score function from main before the integrity fixes. Used only by scoring_impact.py."""
from datetime import datetime,date
SK=["cemetery","columbarium","gravesite","burial","headstone","memorial","interment","construction","renovation","remodel","expansion","demolition","design-build","design build","facilities","maintenance","grounds","landscaping","mowing","irrigation","hvac","plumbing","mechanical","electrical","roofing","painting","concrete","masonry","site prep","excavation","grading","paving","drainage","fencing","restoration","historic","rehabilitation","lease","leasing","repair","replace","install","upgrade","improve"]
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
    dk={w.lower() for sv in cs for w in sv.split() if len(w)>3}
    ak=set(SK)|dk;mk=[k for k in ak if k in ot]
    hs=[k for k in["cemetery","columbarium","gravesite","burial","memorial"] if k in ot]
    if hs:kw=min(20,12+len(mk)*2);re.append(f"✓ Strong: {', '.join(hs[:3])}")
    elif len(mk)>=4:kw=min(20,len(mk)*3);re.append(f"✓ Good: {', '.join(list(mk)[:5])}")
    elif len(mk)>=2:kw=min(14,len(mk)*4);re.append(f"◐ Partial: {', '.join(list(mk)[:4])}")
    elif len(mk)==1:kw=5;re.append(f"○ Weak: {mk[0]}")
    elif on in cn:kw=8;re.append("○ NAICS relevant")
    else:kw=0;re.append("✗ No keywords match")
    s+=kw
    adj={"VA":["MD","DC","WV","NC","TN"],"MD":["VA","DC","WV","PA"],"DC":["VA","MD"],"OH":["MI","IN","KY","WV","PA"],"MI":["OH","IN","WI"],"IN":["MI","OH","IL","KY"],"OK":["TX","KS","AR"],"CA":["OR","NV","AZ"],"TN":["VA","NC","GA","AL","KY"]}
    if not ol:s+=6
    elif ol in cr:s+=10;re.append(f"✓ In {ol}")
    elif any(ol in adj.get(r,[]) for r in cr):s+=5;re.append(f"◐ {ol} adjacent")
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

