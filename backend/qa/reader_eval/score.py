import sys, json, re, collections
sys.path[:0]=[sys.argv[2] if len(sys.argv)>2 else '/home/claude/constructbid-ai/backend','/home/claude/c7']
import importlib; X=importlib.import_module(sys.argv[1]).E
from app import attach as A
O={}
def run(n):
    if n in O: return O[n]
    d=json.load(open(f'/home/claude/c7/docs/{n}.json')); r=[]
    for f in [f for f in d['files'] if f.get('status')=='read']:
        x=f['x']; x=A.plain(x) if hasattr(A,'plain') else x; o={"title":d['title'],"pop_state":""}; r.append((A.findings(x,o,""),A.dates(x,o),x))
    O[n]=r; return r
hit=0; crit=[0,0]; miss=[]; per=collections.defaultdict(lambda:[0,0,0,0]); part=0; kind=collections.defaultdict(lambda:[0,0])
for n,fi,pg,what,how,c in X:
    F,D,x=run(n)[fi]; ok=False
    if how[0]=="date":
        m=[e for e in D if e['date']==how[2] and e['kind'] in how[1]]
        ok=any(not how[3] or e['time']==how[3] for e in m)
        if m and not ok: part+=1
    else:
        rx=re.compile(how[1]); ok=any(rx.search(" ".join(f['quote'].split())) and abs((f['page'] or 0)-pg)<=1 for f in F) or any(rx.search(" ".join((e.get('quote') or '').split())) and abs((e['page'] or 0)-pg)<=1 for e in D)
    k="dates and times" if how[0]=="date" else "words"; kind[k][0]+=ok; kind[k][1]+=1
    hit+=ok; per[n][0]+=ok; per[n][1]+=1
    if c: crit[0]+=ok; crit[1]+=1; per[n][2]+=ok; per[n][3]+=1
    if not ok: miss.append((n,pg,what,c))
print(f"RECALL {hit}/{len(X)} = {hit/len(X):.0%}; critical {crit[0]}/{crit[1]} = {crit[0]/crit[1]:.0%}; date found but wrong or no time {part}; {dict(kind)}")
print("findings", sum(len(f) for r in O.values() for f,_,_ in r), "dates", sum(len(d) for r in O.values() for _,d,_ in r))
for n,v in per.items(): print("  ",n,v, "findings",sum(len(f) for f,_,_ in O[n]))
if '-m' in sys.argv: [print("MISS","*" if m[3] else " ",*m[:3]) for m in miss]
