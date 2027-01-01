/* ============ Dec 24 cycle: proposals, checklist tasks, pipeline, notifications, field reports, past performance ============
   Same rules as the rest of /app: the contractor's own words are never rewritten; nothing is invented; every
   solicitation fact shows where it came from; nothing is sent, signed or submitted for them. */
(function(){
const fmtD = d => d ? fmtDate(String(d).slice(0,10),{month:'short',day:'numeric',year:'numeric'}) : '';
const todayET = () => new Date().toLocaleDateString('en-CA',{timeZone:'America/New_York'});
const MARK_RE = /\[\[(ADD|CONFIRM):[^\]]*\]\]/g;
const markers = t => (String(t||'').match(MARK_RE)||[]).length;
const secStat = s => !(s.body||'').trim()?'empty':(s.suggested_hash&&s.status!=='draft'?'suggested':(s.status==='suggested'&&s.suggested_hash?'suggested':'draft'));
const SEV = {blocker:['Must fix','urgent'],warn:['Check','warn'],info:['Note','']};
const PSTAT = {draft:['Draft','warn'],ready:['Final files ready','good'],submitted:['Submitted','brand']};
const SECST = {empty:['Empty',''],suggested:['Suggested wording','warn'],draft:['Written','good']};
function srcTag(c,x){ return pv(srck(c,x),(c.src||{}).basis); }

/* ---------- data ---------- */
async function loadProposals(){ try{ S.props=await api('/api/proposals'); }catch(e){ S.props_err=e.message; } render(); }
async function loadNotifs(refresh){ try{ S.notif=await api('/api/notifications'+(refresh?'?refresh=true':'')); }catch(e){ S.notif_err=e.message; } render(); }
async function syncSaved(){ try{ const srv=(await api('/api/saved')).ids||[]; const loc=pinned(); const all=[...new Set([...loc,...srv])].filter(id=>S.opps.some(o=>o.id===id));
  localStorage.setItem('cb_pinned',JSON.stringify(all)); if(all.length!==srv.length||all.some(i=>!srv.includes(i))) api('/api/saved',{method:'PUT',body:JSON.stringify({ids:all})}).catch(()=>{}); }catch{} }
window.v3AfterLoad=()=>{ loadProposals(); loadNotifs(); syncSaved(); };
const _togglePin=window.togglePin;
window.togglePin=function(id){ const r=_togglePin(id); api('/api/saved',{method:'PUT',body:JSON.stringify({ids:pinned()})}).catch(()=>{}); return r; };
const propFor=window.propFor; window.loadProposals=loadProposals;
async function startProposal(oid){
  try{ const p=await api('/api/proposals',{method:'POST',body:JSON.stringify({opportunity_id:oid})}); await loadProposals(); closePanel(true); go('proposal/'+p.id); }
  catch(e){ toast(e.message); }
}

/* ---------- opportunity panel: seven dimensions, checklist tasks, proposal entry ---------- */
const DIMW={ok:['No issue found','good'],check:['Needs confirmation','warn'],unknown:['Not known',''],blocker:['Potential blocker','urgent']};
window.checksBlock=function(A,x){
  const ds=A.dimensions||[]; const cs=A.checks||[];
  if(!ds.length && !cs.length) return '';
  const grid=ds.length?`<div class="dimc" aria-label="Separate checks">${ds.map(d=>`<div>${esc(d.label)}<b class="${DIMW[d.status][1]}">${DIMW[d.status][0]}</b></div>`).join('')}</div>`:'';
  return `${grid}<details class="ntext" data-k="checks"><summary>${ic('check')}All checks and their evidence (${cs.length})</summary>
    ${ds.length?`<p class="muted" style="font-size:12px;margin:0 0 6px">Each check stands alone. A trade match says nothing about eligibility and is not a chance of winning. An unpublished value is missing information, not a reason you can't bid.</p>`:''}
    <ul class="ul2">${cs.map(c=>`<li><span class="li-t"><b>${esc(ST[c.status][0])}:</b> ${esc(c.text)}${c.quote?`<span class="li-s q2">“${esc(c.quote)}”</span>`:''}${basisLine(c)}</span>${srcTag(c,x)}</li>`).join('')}</ul></details>`;
};
const KIND={required:['Required','urgent'],recommended:['Recommended',''],optional:['Optional',''],verify:['Verify','warn']};
window.checklistBlock=function(x,cl){
  // only the call that starts the load re-renders when it finishes (pageLoad returns at once while a load is in flight,
  // and chaining a re-render onto that made an endless loop that froze the browser on a pursued contract)
  if(!P.docs&&!P.docs_err&&!P.docs_busy) pageLoad('docs',()=>api('/api/documents')).then(()=>{ if(S.sel===x.id) renderPanel(); });
  const items=cl||[]; const pr=propFor(x.id);
  const done=items.filter(i=>(i.state||(i.done?'done':'open'))!=='open').length;
  const sg=(S.clSuggest||{})[x.id]||[];
  const today=new Date(new Date().toDateString());
  const row=(it,i)=>{ const st=it.state||(it.done?'done':'open'); const past=it.due&&parseDate(it.due)<today&&st==='open';
    return `<div class="cli2 ${st}"><button class="ckbox ${st}" data-clstate="${i}" aria-label="Change status: ${st==='done'?'done':st==='na'?'not applicable':'open'}" title="Click: open → done → not applicable">${st==='done'?ic('check'):st==='na'?'N/A':''}</button>
      <div style="flex:1;min-width:0"><span class="${st!=='open'?'muted':''}" style="${st==='na'?'text-decoration:line-through':''}">${esc(it.text)}</span>
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:3px"><span class="tag ${KIND[it.kind||'recommended'][1]}">${KIND[it.kind||'recommended'][0]}</span>${it.custom?'<span class="tag">Your task</span>':''}${it.due?`<span class="tag ${past?'urgent':'warn'}">${past?'Passed ':''}${esc(fmtDate(it.due,{month:'short',day:'numeric'}))}</span>`:''}${it.section&&pr?`<button class="linkbtn" style="font-size:12px" data-propopen="${pr.id}" data-propsec="${esc(it.section)}">Proposal section</button>`:''}</div>
        ${it.quote?`<span class="li-s q2" style="display:block">“${esc(it.quote)}”</span>`:''}
        ${it.doc_id?(()=>{ const dd=(P.docs||[]).find(z=>z.id===it.doc_id); return dd?`<div style="font-size:12.5px;margin-top:3px">${ic('doc')} <button class="linkbtn" data-docdl="${esc(dd.id)}">${esc(dd.name)}</button>${dd.expiry==='expired'?' <span class="tag urgent">Expired</span>':dd.expiry==='soon'?' <span class="tag warn">Expires soon</span>':''}</div>`:''; })():''}
        ${P.clNote===x.id+':'+i?`<form data-clnoteform="${i}" style="display:flex;gap:6px;margin-top:6px"><input name="note" value="${esc(it.note||'')}" placeholder="Note for your team" aria-label="Note"><button class="btn sm">Save</button></form>`:it.note?`<div class="muted" style="font-size:12.5px;margin-top:3px">Note: ${esc(it.note)}</div>`:''}</div>
      <div style="display:flex;gap:4px;align-items:flex-start">${it.custom?pv('manual'):it.source?srcTag(it,x):''}<select class="sel" data-cldoc="${i}" aria-label="Link a Library document" title="Link a Library document" style="max-width:120px"><option value="">${it.doc_id?'Unlink document':'Link document'}</option>${(P.docs||[]).map(dd=>`<option value="${esc(dd.id)}" ${it.doc_id===dd.id?'selected':''}>${esc(clip(dd.name,40))}</option>`).join('')}</select><button class="btn sm quiet" data-clnote="${i}" aria-label="Add a note">${ic('doc')}</button>${it.custom?`<button class="btn sm quiet" data-cldel="${i}" aria-label="Delete task">${ic('x')}</button>`:''}</div></div>`; };
  return `<section class="dsec"><h3>Bid checklist <span class="src">${items.length?done+' of '+items.length+' done or not applicable':''}</span></h3>
    ${cl?items.map(row).join(''):'<div class="skel" style="height:12px;width:70%"></div>'}
    ${sg.length?`<div class="note" style="margin-top:10px"><b>Found in the notice since you started:</b> ${sg.map((it,i)=>`<div style="display:flex;gap:8px;align-items:center;margin-top:6px"><span style="flex:1">${it.changed?`<b>Changed:</b> ${esc(it.text)}${it.was?` <span class="muted">(was: ${esc(it.was.text||'')}${it.was.due?', '+esc(it.was.due):''})</span>`:''}`:esc(it.text)}</span><button class="btn sm" data-cladd="${i}" data-id="${x.id}">${it.changed?'Replace':'Add'}</button></div>`).join('')}<div class="muted" style="font-size:12px;margin-top:6px">Your ticks and notes are never changed automatically.</div></div>`:''}
    <form data-cladd2 style="display:flex;gap:6px;margin-top:10px;flex-wrap:wrap"><input name="text" placeholder="Add your own task" aria-label="New task" style="flex:1;min-width:160px"><input name="due" type="date" aria-label="Internal deadline"><select class="sel" name="kind" aria-label="Task type"><option value="recommended">Recommended</option><option value="required">Required</option><option value="optional">Optional</option></select><button class="btn sm">Add</button></form>
    <p class="muted" style="font-size:12px;margin:8px 0 0">Required and Verify items come from the notice text or your profile; each shows its source. Check the solicitation for anything not listed.</p></section>`;
};
const CLQ={}; window.CLQ_=id=>(CLQ[id]||{}).rev||0;      // one save at a time per contract; a change made while a save is on its way goes out right after it, so an older list can never land last
async function saveChecklist(id){
  const q=CLQ[id]=CLQ[id]||{busy:false,again:false,rev:0}; q.rev++; if(q.busy){ q.again=true; return; } q.busy=true;
  try{ do{ q.again=false; await api(`/api/opportunities/${id}/checklist`,{method:'PUT',body:JSON.stringify({items:S.checklist[id]})}); }while(q.again);
    const c=S.checklist[id]; S.checklists[id]={done:c.filter(i=>(i.state||(i.done?'done':'open'))!=='open').length,total:c.length}; }
  catch(e){ toast('Not saved: '+e.message); if(!q.again) try{ const d=await api(`/api/opportunities/${id}/checklist`); if(!q.again){ S.checklist[id]=d.items; renderPanel(); } }catch{} }
  q.busy=false; if(q.again) saveChecklist(id);
}
window.libraryBlock=function(x){
  const pr=propFor(x.id);
  return `<section class="dsec"><h3>Proposal</h3>${pr?`<div class="docrow"><div>${ic('props')}</div><div style="flex:1"><b>${esc(PSTAT[pr.status][0])}</b><div class="muted" style="font-size:12.5px">${pr.progress.done} of ${pr.progress.total} sections written${pr.progress.markers?`, ${plural(pr.progress.markers,'item')} to fill in or confirm`:''}. Saved ${esc(fmtD(pr.updated_at))}.</div></div><button class="btn sm primary" data-propopen="${pr.id}">Open</button></div>`
    :`<p class="muted" style="font-size:13px;margin:0 0 8px">Start a proposal built from this solicitation: its requirements, the sections it asks for, and your own profile, Library and past performance.</p><button class="btn sm primary" data-propstart="${x.id}">${ic('props')}Start proposal</button>`}</section>`;
};
const _sub=window.submissionBlock;
window.submissionBlock=function(x){
  let h=_sub(x);
  if(['won','lost'].includes(x.status)) h+=`<section class="dsec"><h3>${x.status==='won'?'Award':'Loss and debrief'}</h3><form id="outForm" data-id="${x.id}" class="igrid" style="margin-top:6px">
    ${x.status==='won'?field('Award amount',`<input name="val" inputmode="numeric" value="${x.outcome_value?Math.round(x.outcome_value).toLocaleString():''}" placeholder="1,180,000">`):''}
    ${field(x.status==='won'?'Notes':'Debrief notes',`<textarea name="notes" rows="3" placeholder="${x.status==='won'?'Kickoff date, contracting officer, lessons':'Why it was lost, the winning price if known, what to change next time'}">${esc(x.outcome_notes||'')}</textarea>`)}
    <div class="factions"><button class="btn sm primary">Save</button><span class="muted fmsg" id="outMsg"></span></div></form></section>`;
  return h;
};

/* ---------- attached solicitation documents (prototype) ---------- */
const ATST={read:['Text read','good'],partly_read:['Partly read','warn'],not_read:['Not read','urgent']};
function attOn(){ if(P.pubcfg) return !!P.pubcfg.attachments; if(!P.pubcfg_err&&!P.pubcfg_busy) pageLoad('pubcfg',()=>api('/api/public-config')).then(()=>{ if(S.sel) renderPanel(); }); return false; }
async function loadAtt(id){ S.att=S.att||{}; try{ const list=await api(`/api/opportunities/${id}/attachments`); S.att[id]={list,set:list.length?await api(`/api/opportunities/${id}/changes`):null}; }catch(e){ S.att[id]={list:[],err:e.message}; } if(S.sel===id) renderPanel(); }
window.attachBlock=function(x){
  if(!attOn()) return ''; S.att=S.att||{}; const a=S.att[x.id]; if(!a){ S.att[x.id]={loading:true}; loadAtt(x.id); }
  const L=(a&&a.list)||[]; const ref=d=>['part','sheet'].includes(d.detail.ref)?d.detail.ref:'page';
  const conf=(d,c)=>`<li class="cfl ${c.decision?'ok':''}"><div><b>${esc(c.label)}</b> <span class="muted">${c.page?ref(d)+' '+c.page:''}</span></div><div class="cfg"><div><span>Notice says</span>${esc(c.notice)}</div><div><span>Document says</span>${esc(c.document)}</div></div>${c.quote?`<div class="q2">“${esc(clip(c.quote,260))}”</div>`:''}
      ${c.decision?`<p class="muted" style="margin:6px 0 0;font-size:12.5px">${ic('check')} ${{notice:'You confirmed the notice is right.',document:'You confirmed the document is right.',asked:'You are asking the buyer.'}[c.decision]}${c.decision==='document'&&!isSam(x)?' Record it as an amendment above so your deadline and proposal follow it.':c.decision==='document'?' ConstructBid keeps showing the SAM.gov value until SAM.gov changes, so plan from the earlier date.':''} <button class="linkbtn" data-cfl="${d.id}" data-cid="${c.id}" data-v="">Change</button></p>`:`<div class="factions"><button class="btn sm" data-cfl="${d.id}" data-cid="${c.id}" data-v="document">Document is right</button><button class="btn sm" data-cfl="${d.id}" data-cid="${c.id}" data-v="notice">Notice is right</button><button class="btn sm" data-cfl="${d.id}" data-cid="${c.id}" data-v="asked">I’ll ask the buyer</button></div>`}</li>`;
  const doc=d=>{ d={...d,conflicts:d.conflicts.filter(c=>!(L.length>1&&(inSet.has(c.kind)||c.kind==='amendment')))}; const s=ATST[d.status]||ATST.not_read; const D=d.detail; const nw=d.findings.filter(f=>f.new); const open=d.conflicts.filter(c=>!c.decision).length; const un=D.unread||[];
    return `<div class="attd" id="att-${d.id}"><div class="attdh"><div style="min-width:0"><b>${esc(d.name)}</b><div class="muted" style="font-size:12.5px">${esc(d.kind_label)} · ${D.total?plural(D.total,ref(d)):''} · ${Math.max(1,Math.round(d.size/1024)).toLocaleString()} KB</div></div><span class="tag ${s[1]}">${s[0]}</span></div>
      ${D.why?`<p style="margin:6px 0 0;font-size:13px;color:var(--urgent)">${esc(D.why)}</p>`:`<p class="muted" style="margin:6px 0 0;font-size:12.5px">${D.read} of ${plural(D.total||D.read,ref(d))} had text ConstructBid could read.${D.blank?` ${plural(D.blank,ref(d))} ${D.blank===1?'is':'are'} blank.`:''}</p>`}
      ${un.length?`<p style="margin:6px 0 0;font-size:13px"><b>Read ${un.length===1?'this '+ref(d):'these '+ref(d)+'s'} yourself:</b> ${esc(un.slice(0,12).map(p=>p.n+' ('+p.why+')').join('; '))}${un.length>12?` and ${un.length-12} more`:''}.</p>`:''}
      ${(D.notes||[]).map(n=>`<p class="muted" style="margin:4px 0 0;font-size:12.5px">${esc(n)}</p>`).join('')}
      ${d.conflicts.length?`<h4 class="atth">${open?`${plural(open,'difference')} from the notice to settle`:'Differences from the notice, all settled'}</h4><ul class="cfls">${d.conflicts.map(c=>conf(d,c)).join('')}</ul>`:''}
      ${d.events.length?`<h4 class="atth">Dates in this document</h4><ul class="ul2">${d.events.map(e=>`<li><span class="li-t"><b>${esc(e.label)}:</b> ${esc(fmtDate(e.date,{weekday:'short',month:'short',day:'numeric',year:'numeric'}))}${e.when?', '+esc(e.when):''}${e.mandatory?' <span class="tag urgent">Mandatory</span>':''}${e.confirm?`<span class="li-s" style="color:var(--warn)">${esc(e.confirm)}</span>`:''}</span><span class="muted" style="font-size:12px">${ref(d)} ${e.page}</span></li>`).join('')}</ul>`:''}
      ${nw.length?(()=>{ const key=nw.filter(f=>f.key!==false), rest=nw.filter(f=>f.key===false); const li=f=>`<li><span class="li-t">“${esc(clip(f.quote,320))}”</span><button class="linkbtn" data-atxt="${d.id}" data-pg="${f.page}">${ref(d)} ${f.page}</button></li>`;
        const by={}; key.forEach(f=>(by[f.label]=by[f.label]||[]).push(f));
        return `${key.length?`<details class="ntext" data-k="attf-${d.id}"><summary>${ic('doc')}${plural(key.length,'passage')} to check before you bid</summary><p class="muted" style="font-size:12.5px;margin:4px 0">In testing on real solicitations, about 3 in 10 passages here weren’t useful and some requirements were missed.</p>${Object.entries(by).map(([k,v])=>`<h5 class="atgh">${esc(k)} <span class="muted">${v.length}</span></h5><ul class="ul2">${v.slice(0,8).map(li).join('')}</ul>${v.length>8?`<p class="muted" style="font-size:12.5px;margin:2px 0">${v.length-8} more in the document.</p>`:''}`).join('')}</details>`:''}${rest.length?`<details class="ntext" data-k="attr-${d.id}"><summary>${ic('doc')}${plural(rest.length,'other sentence')} with “shall” or “must”</summary><ul class="ul2">${rest.slice(0,40).map(li).join('')}</ul></details>`:''}`; })():''}
      ${P.atxt&&P.atxt.id===d.id?`<div class="atxt"><div class="sect" style="margin:0"><b>${ref(d)[0].toUpperCase()+ref(d).slice(1)} ${P.atxt.page}, as read</b><button class="btn sm" data-atxt="">Close</button></div><pre>${esc(P.atxt.text)}</pre></div>`:''}
      <div class="factions" style="margin-top:10px"><label class="tgl sm" style="margin:0"><input type="checkbox" data-atrev="${d.id}" ${d.reviewed_at?'checked':''}><span>I have read this document myself</span></label><button class="btn sm quiet" data-atdl="${d.id}" data-nm="${esc(d.name)}">Download</button><button class="btn sm quiet" data-atrm="${d.id}">Remove</button></div></div>`; };
  const un=L.filter(d=>!d.reviewed_at).length; const cs=a&&a.set, inSet=new Set((cs?cs.topics:[]).map(t=>t.topic));
  const day=v=>v?fmtDate(v,{month:'short',day:'numeric',year:'numeric'}):'issue date not found';
  const PN={schedule:'schedule',technical:'technical part',package:'forms and sending',pricing:'price',cover:'cover letter',past_performance:'past projects',understanding:'site notes',staffing:'people',safety:'safety'};
  const topic=t=>`<li class="cst ${t.decided?'ok':''}"><b>${esc(t.label)}</b>${t.parts.length?` <span class="muted">touches your ${esc(t.parts.map(p=>PN[p]||p).join(' and '))}</span>`:''}
      ${t.says.map(s=>{ const on=t.decided&&t.decided.doc===s.doc&&t.decided.value===s.value; return `<label class="csr ${on?'on':''}"><input type="radio" name="cs_${t.id}" data-ctl="${t.id}" data-doc="${esc(s.doc)}" data-val="${esc(s.value)}" ${on?'checked':''}><span><b>${esc(s.value)}</b><span class="muted">${esc(s.label)}${s.doc==='notice'&&!s.issued?'':', '+esc(day(s.issued))}${s.page?`, page ${s.page}`:''}${s.reviewed?'':'. Not marked as read by you'}</span>${s.quote?`<span class="q2">“${esc(clip(s.quote,200))}”</span>`:''}</span></label>`; }).join('')}
      ${t.decided?`<p class="muted csn">${ic('check')} You said this one controls. <button class="linkbtn" data-ctl="${t.id}" data-doc="" data-val="">Undo</button></p>`:`<p class="csn">${t.latest?`${esc(t.latest.label)} has the latest date we found. `:''}Choose the one that controls. ConstructBid won’t choose for you.</p>`}</li>`;
  const amds=cs?cs.docs.filter(d=>d.amendment):[];
  const setb=cs&&(cs.topics.length||amds.length)?`<section class="csb"><h4 class="atth" style="margin-top:10px">${cs.open?`${plural(cs.open,'point')} where the documents disagree`:cs.topics.length?'Every difference is settled':'No differences found between the documents'}</h4>
      ${cs.missing_numbers.length?`<div class="fmsg bad">You have amendment ${Math.max(...amds.map(d=>+(d.label.match(/\d+/)||[0])[0]))} but not number ${cs.missing_numbers.join(', ')}. Get ${cs.missing_numbers.length===1?'it':'them'} from the buyer.</div>`:''}
      ${cs.topics.length?`<ul class="csl">${cs.topics.map(topic).join('')}</ul>`:''}
      ${amds.map(d=>`<details class="ntext" data-k="csa-${d.id}"><summary>${ic('doc')}${esc(d.label)} (${esc(day(d.issued))}): ${d.changes.length?plural(d.changes.length,'sentence')+' that change something':'no change wording found, so read it'}${d.reviewed?'':' <span class="tag warn">Not read by you</span>'}</summary>${d.changes.length?`<ul class="ul2">${d.changes.slice(0,30).map(c=>`<li><span class="li-t">“${esc(clip(c.quote,320))}”${c.part?`<span class="li-s">May affect your ${esc(PN[c.part]||c.part)}</span>`:''}</span><button class="linkbtn" data-atxt="${d.id}" data-pg="${c.page}">page ${c.page}</button></li>`).join('')}</ul>`:''}</details>`).join('')}</section>`:'';
  return `<div class="attb"><div class="sect" style="margin:16px 0 4px"><h4 style="margin:0;font-size:14.5px">Your copies of the solicitation documents</h4><label class="btn sm ${a&&a.up?'disabled':''}">${ic('plus')}${a&&a.up?'Reading…':'Attach'}<input type="file" hidden data-atup="${x.id}" accept=".pdf,.docx,.xlsx" multiple ${a&&a.up?'disabled':''}></label></div>
    <p class="muted" style="font-size:12.5px;margin:0">PDF, Word or Excel, up to 15 MB each. Read on ConstructBid’s own server with fixed rules. Never sent to an AI service or another company. Scans, pictures and drawings can’t be read.</p>
    ${a&&a.msg?a.msg.map(m=>`<div class="fmsg ${m[0]}" role="status">${esc(m[1])}</div>`).join(''):''}
    ${a&&a.loading?'<div class="skel" style="height:12px;width:60%;margin-top:8px"></div>':L.length?`<p style="font-size:13px;margin:8px 0 0">${un?`<b>${un} of ${L.length}</b> not marked as read by you.`:'You marked every attached document as read.'}</p>${setb}${L.map(doc).join('')}<p class="muted" style="font-size:12px;margin:8px 0 0">These are possible requirements found by matching words. Some will be missed. Read every document before you price or submit.</p>`:''}</div>`;
};
document.addEventListener('change', async e=>{ const d=e.target.dataset||{};
  if(d.atup){ const id=d.atup; const fs=[...e.target.files].slice(0,10); if(!fs.length) return; S.att[id]={...(S.att[id]||{}),up:true,msg:[]}; renderPanel(); const msg=[];
    for(const f of fs){ if(f.size>15*1024*1024){ msg.push(['bad',f.name+': files can be up to 15 MB.']); continue; }
      try{ const r=await fetch(`/api/opportunities/${id}/attachments?name=${encodeURIComponent(f.name)}`,{method:'POST',headers:{Authorization:'Bearer '+S.token,'Content-Type':'application/octet-stream'},body:f}); const j=await r.json().catch(()=>({})); if(!r.ok) throw new Error(typeof j.detail==='string'?j.detail:'It could not be attached'); if(j.existing) msg.push(['',f.name+' is already attached.']); }catch(err){ msg.push(['bad',f.name+': '+err.message]); } }
    await loadAtt(id); S.att[id].msg=msg; if(S.sel===id) renderPanel(); P.calKey=''; return; }
  if(d.atrev){ try{ const r=await api(`/api/attachments/${d.atrev}/reviewed`,{method:'POST',body:JSON.stringify({reviewed:e.target.checked})}); putAtt(r); loadAtt(r.opportunity_id); }catch(err){ e.target.checked=!e.target.checked; toast(err.message); } } });
function putAtt(r){ const a=S.att[r.opportunity_id]; if(!a) return; a.list=a.list.map(z=>z.id===r.id?r:z); renderPanel(); }
document.addEventListener('click', async e=>{ const t=e.target.closest('[data-cfl],[data-atxt],[data-atdl],[data-atrm],[data-ctl]'); if(!t) return; const d=t.dataset;
  try{ if(d.ctl){ const id=S.sel; S.att[id].set=await api(`/api/opportunities/${id}/changes/${d.ctl}`,{method:'POST',body:JSON.stringify({doc:d.doc,value:d.val})}); renderPanel(); return; }
    if(d.cfl){ putAtt(await api(`/api/attachments/${d.cfl}/conflicts/${d.cid}`,{method:'POST',body:JSON.stringify({decision:d.v})})); return; }
    if(d.atxt!==undefined){ if(!d.atxt){ P.atxt=null; renderPanel(); return; } const r=await api(`/api/attachments/${d.atxt}/text?page=${d.pg}`); P.atxt={id:d.atxt,...r}; renderPanel(); document.querySelector('.atxt')?.scrollIntoView({block:'nearest'}); return; }
    if(d.atdl){ const r=await fetch(`/api/attachments/${d.atdl}/file`,{headers:{Authorization:'Bearer '+S.token}}); if(!r.ok) throw new Error('Could not download it'); const u=URL.createObjectURL(await r.blob()); const a=document.createElement('a'); a.href=u; a.download=d.nm; a.click(); setTimeout(()=>URL.revokeObjectURL(u),5000); return; }
    if(d.atrm){ if(!confirm('Remove this document and what was found in it?')) return; await api(`/api/attachments/${d.atrm}`,{method:'DELETE'}); P.calKey=''; loadAtt(S.sel); } }catch(err){ toast(err.message); } });

/* ---------- pipeline ---------- */
/* Active bids get the room: one line each with stage, deadline, next step, risk, proposal and who has it.
   Tasks handled and proposal text written are shown as what they are, never as "ready to submit". */
window.viewPipeline=function(){
  const all=OPPS(); const team=((P.company||{}).team)||P.team||[]; if(S.loaded&&!P.team&&!P.team_err&&!P.team_busy) pageLoad('team',()=>api('/api/team'));
  const by=k=>all.filter(x=>x.status===k); const pur=by('pursuing').sort((a,b)=>(a.days??9999)-(b.days??9999)), sub=by('submitted').sort((a,b)=>String(b.submitted_at||'').localeCompare(String(a.submitted_at||''))), won=by('won'), lost=by('lost');
  [...pur].forEach(x=>{ if(!S.checklist[x.id]&&!(P.clLoading||{})[x.id]){ P.clLoading={...(P.clLoading||{}),[x.id]:1}; loadChecklist(x.id).then(()=>{ if(S.view==='pipe') render(); }); } });
  const nextTask=x=>{ const c=S.checklist[x.id]; if(!c) return ''; const o=c.filter(i=>(i.state||(i.done?'done':'open'))==='open'); const r=o.find(i=>i.kind==='required')||o[0]; return r?r.text:''; };
  const pstat=x=>{ const pr=propFor(x.id); if(!pr) return ['No proposal started','']; const pg=pr.progress; if(pr.status==='ready') return ['Marked ready by you','good']; if(pr.status==='submitted') return ['Recorded as submitted','']; return [pg.markers?`Draft, ${plural(pg.markers,'item')} to fill in`:pg.done<pg.total?`Draft, ${pg.done} of ${pg.total} sections written`:'Draft written, not marked ready','']; };
  const risk=x=>{ const A=x.rec.assess||{}; const b=(x.rec.evidence||[]).find(e=>e.kind==='blocker')||(x.rec.key==='blocker'?x.rec.blocker:null); if(b) return ['urgent',b.text]; const q=A.brief&&A.brief.stop[0]; return q?['warn',q.text]:null; };
  const who=x=>{ const m=team.find(t=>t.id===x.owner); return m?(m.name||m.email):''; };
  const row=x=>{ const c=S.checklists[x.id]; const pr=propFor(x.id); const u=x.days!==null&&x.days>=0&&x.days<=7; const r=risk(x); const ps=pstat(x); const nt=nextTask(x)||(!pr?'Start the proposal.':'Finish the proposal.');
    return `<article class="card prow ${u?'u':''}"><div class="prh"><div style="min-width:0"><button class="t" data-open="${x.id}">${esc(x.titleClean)}</button><div class="meta">${esc([x.place,x.agencyShort].filter(Boolean).join(' · ')||'Location not listed')}</div></div>
        <div class="prd ${u?'urg':''}"><b>${x.days===null?'No deadline listed':x.days<0?'Deadline passed':x.days===0?'Due today':plural(x.days,'day')+' left'}</b><span>${x.days===null?'Check the notice':esc(fmtDate(x.due_date,{weekday:'short',month:'short',day:'numeric'})+(fmtTime(x.response_deadline_raw)?', '+fmtTime(x.response_deadline_raw):''))}</span></div></div>
      <dl class="prf"><div class="w2"><dt>Do next</dt><dd>${esc(clip(nt,150))}</dd></div>
        <div><dt>Proposal</dt><dd class="${ps[1]}">${esc(ps[0])}</dd></div><div><dt>Bid tasks</dt><dd>${c?`${c.done} of ${c.total} handled`:'Not opened yet'}</dd></div>
        <div><dt>Your bid</dt><dd>${pr&&pr.price_total?esc(moneyL(pr.price_total))+' in the proposal':x.value?'Not priced. Published '+esc(moneyL(x.value)):'Not priced yet'}</dd></div>
        <div><dt>Who has it</dt><dd>${team.length>1?`<select class="sel" data-owner="${x.id}" aria-label="Who is responsible for ${esc(x.titleClean)}"><option value="">Nobody yet</option>${team.map(t=>`<option value="${esc(t.id)}" ${x.owner===t.id?'selected':''}>${esc(t.name||t.email)}</option>`).join('')}</select>`:esc(who(x)||(team[0]?(team[0].name||team[0].email):'You'))}</dd></div></dl>
      ${r?`<div class="why ${r[0]} prr"><b>${r[0]==='urgent'?'Blocker':'Risk'}:</b> ${esc(clip(r[1],190))}</div>`:''}
      <div class="pra">${pr?`<button class="btn sm ${u?'primary':''}" data-propopen="${pr.id}">${ic('props')}Open proposal</button>`:`<button class="btn sm ${u?'primary':''}" data-propstart="${x.id}">${ic('props')}Start proposal</button>`}<button class="btn sm" data-open="${x.id}">Details and tasks</button></div></article>`; };
  const hist=(x,k)=>`<button class="pcard hist" data-open="${x.id}"><div class="t2">${esc(x.titleClean)}</div><div class="m3"><span>${k==='submitted'?(x.submitted_at?'Submitted '+esc(fmtDate(x.submitted_at,{month:'short',day:'numeric',year:'numeric'})):'Submission date not recorded'):k==='won'?(x.outcome_value?'Awarded '+moneyL(x.outcome_value):'Award amount not recorded'):(x.outcome_notes?'Debrief notes saved':'No debrief notes')}</span><span>${x.bid_amount?'Bid '+moneyL(x.bid_amount):'Bid amount not recorded'}</span></div>${k==='submitted'?`<div class="m3"><span>${(propFor(x.id)||{}).status==='submitted'?'Proposal recorded as submitted':'Submitted outside ConstructBid'}</span></div>`:''}</button>`;
  const due7=pur.filter(x=>x.days!==null&&x.days>=0&&x.days<=7).length; const bidTot=sub.reduce((t,x)=>t+(+x.bid_amount||0),0), wonTot=won.reduce((t,x)=>t+(+x.outcome_value||0),0); const dec=won.length+lost.length;
  const facts=[pur.length?`<b>${pur.length}</b> pursuing${due7?`, <span class="urg">${due7} due within 7 days</span>`:''}`:'',sub.length?`<b>${sub.length}</b> awaiting award${bidTot?` (${moneyL(bidTot)} bid)`:''}`:'',dec?`<b>${won.length} of ${dec}</b> decided bids won${wonTot?`, ${moneyL(wonTot)} awarded`:''}`:''].filter(Boolean);
  const col=(k,l,items,empty)=>`<section class="col"><div class="ch"><h2>${l}</h2><span class="cnt2">${items.length}</span></div>${items.length?items.map(x=>hist(x,k)).join(''):`<div class="empty sm">${esc(empty)}</div>`}</section>`;
  return `<div class="top"><div><h1>Pipeline</h1><div class="sub">${facts.length?facts.join('<span class="dotsep"></span>'):'Contracts you decided to pursue, from first look to result.'}</div></div><div class="acts"><button class="btn" data-go="props">${ic('props')}Proposals</button><button class="btn" data-go="opps">${ic('opps')}Find more</button></div></div>
    <div class="board"><section class="col pact"><div class="ch"><h2>Pursuing</h2><span class="cnt2">${pur.length}</span></div>${pur.length?pur.map(row).join(''):`<div class="empty"><h3>Nothing in progress</h3><p style="margin:0 0 12px">When you decide to pursue a contract it appears here with its deadline, tasks and proposal.</p><button class="btn primary" data-go="opps">Find a contract to pursue</button></div>`}</section>
    ${sub.length||dec?`<div class="phist">${col('submitted','Submitted',sub,'Bids you submit move here. Record the result when you hear back.')}${col('won','Won',won,'Record wins with the award amount.')}${col('lost','Lost',lost,'Record losses with debrief notes so the next bid is stronger.')}</div>`:''}</div>`;
};
document.addEventListener('change', async e=>{ const id=e.target.dataset&&e.target.dataset.owner; if(!id) return; const o=S.opps.find(z=>z.id===id); const was=o.owner; o.owner=e.target.value; try{ await api('/api/opportunities/'+id,{method:'PUT',body:JSON.stringify({owner:e.target.value})}); toast('Saved'); }catch(err){ o.owner=was; render(); toast(err.message); } });

/* ---------- proposals list ---------- */
function viewProposals(){
  if(!S.props && !S.props_err) loadProposals();
  const head=`<div class="top"><div><h1>Proposals</h1><div class="sub">One proposal per pursued contract, built from its solicitation and your own information. Nothing is submitted or signed for you.</div></div></div>`;
  if(!S.props) return head+(S.props_err?`<div class="banner">${ic('alert')}${esc(S.props_err)}</div>`:pageLoading());
  const pur=OPPS().filter(x=>x.status==='pursuing'&&!propFor(x.id)).sort((a,b)=>(a.days??9999)-(b.days??9999));
  const word=p=>p.status==='submitted'?['Recorded as submitted '+fmtD(p.submitted_at||p.updated_at),'']:p.status==='ready'?['Marked ready by you','good']:p.progress.markers?[plural(p.progress.markers,'item')+' to fill in or confirm','warn']:p.progress.done<p.progress.total?[`${p.progress.done} of ${p.progress.total} sections written`,'']:['Written, not marked ready',''];
  const left=d=>{ if(!d) return ''; const n=Math.round((parseDate(d)-new Date(new Date().toDateString()))/864e5); return n<0?'Passed':n===0?'Today':plural(n,'day')+' left'; };
  const act=S.props.filter(p=>p.status!=='submitted').sort((a,b)=>String(a.due_date||'9').localeCompare(String(b.due_date||'9'))), sent=S.props.filter(p=>p.status==='submitted');
  const row=p=>{ const w=word(p); const n=left(p.due_date); const hot=p.status!=='submitted'&&/^(Today|[1-7] days? left)$/.test(n); return `<div class="card ptl"><div><b>${esc(cleanTitle(p.opportunity_title||''))}</b><div class="muted">Saved ${esc(fmtD(p.updated_at))}${p.price_total?' · '+esc(moneyL(p.price_total)):''}</div></div><div><span class="${hot?'urg':''}" style="font-weight:600">${p.due_date?esc(n):'No deadline listed'}</span><div class="muted">${p.due_date?'Due '+esc(fmtD(p.due_date)):''}</div></div><div>${w[1]?`<span class="tag ${w[1]}">${esc(w[0])}</span>`:`<span style="font-size:13.5px">${esc(w[0])}</span>`}</div><button class="btn sm" data-propopen="${p.id}">Open</button></div>`; };
  const grp=(t,l)=>l.length?`<div class="sect" style="margin:22px 0 10px"><h2 style="font-size:15px">${t}</h2></div><div class="ptlist">${l.join('')}</div>`:'';
  return head+(S.props.length||pur.length?'':`<div class="empty"><h3>No proposals yet</h3><p style="margin:0 0 12px">Pursue a contract, then start its proposal from there.</p><button class="btn primary" data-go="opps">Find a contract</button></div>`)
    +grp('In progress',act.map(row))+grp('Pursuing, no proposal started',pur.map(x=>`<div class="card ptl"><div><b>${esc(x.titleClean)}</b></div><div><span style="font-weight:600">${x.days===null?'No deadline listed':esc(left(x.due_date))}</span><div class="muted">${x.days===null?'':'Due '+esc(fmtD(x.due_date))}</div></div><div class="muted">Not started</div><button class="btn sm" data-propstart="${x.id}">Start proposal</button></div>`))+grp('Submitted',sent.map(row));
}

/* ---------- proposal workspace (Dec 26: requirements with sources, guided writing, readiness, draft/final export) ---------- */
const LV={required:['Required','urgent'],recommended:['Recommended','warn'],optional:['Optional',''],unknown:['Unknown',''],confirm:['Confirm','warn'],attachment:['Read attachments','warn']};
const KINDW={quote:'quote',sealed_bid:'bid',proposal:'proposal'};
function PD(){ const id=S.viewArg; return (P.prop||{})[id]; }
window.PDX=PD;
async function loadProp(id, keepDraft){
  if(P.pdraft&&P.pdraft.dirty&&P.pdraft.id!==id&&!P.pconflict){ backup(true); await saveProp(true); }      // leaving one proposal for another: keep what was typed
  try{ const d=await api('/api/proposals/'+id); P.prop_err=null; P.prop={...(P.prop||{}),[id]:d};
    if(!keepDraft||!P.pdraft||P.pdraft.id!==id) P.pdraft={id, version:d.version, sections:JSON.parse(JSON.stringify(d.sections)), forms:JSON.parse(JSON.stringify(d.forms)), acks:JSON.parse(JSON.stringify(d.acks||{})), picks:JSON.parse(JSON.stringify(d.picks||{})),
      answers:JSON.parse(JSON.stringify(d.answers||{})), price_lines:JSON.parse(JSON.stringify(d.price_lines||[])), signatures:[...(d.signatures||[])], package:JSON.parse(JSON.stringify(d.package||{})), title:d.title, status:d.status, dirty:false};
    else if(!P.pdraft.dirty) P.pdraft.version=d.version;
    restoreBackup(id);
    if(!P.psec||!d.sections.some(s=>s.key===P.psec)) P.psec=(d.sections.find(s=>s.included!==false)||d.sections[0]||{}).key;
  }catch(e){ P.prop_err=e.message; }
  render();
}
const setSaved=t=>{ const el=document.getElementById('psaveState'); if(el) el.textContent=t; };
/* A copy of unsaved proposal text stays in this browser until the server has it, so a refresh, a closed tab, an expired
   sign-in or a lost connection doesn't lose it. One copy per company and proposal; removed once saved. */
const DK=id=>`cb_draft_${((S.me||{}).company||{}).id||''}_${id}`; const DF=['title','sections','forms','acks','picks','answers','price_lines','signatures','package']; let _bk=0;
function backup(now){ clearTimeout(_bk); const f=()=>{ const d=P.pdraft; if(!d||!d.dirty||!((S.me||{}).company||{}).id) return; try{ localStorage.setItem(DK(d.id),JSON.stringify({version:d.version,at:Date.now(),d:Object.fromEntries(DF.map(k=>[k,d[k]]))})); }catch{} }; if(now) f(); else _bk=setTimeout(f,500); }
function dropBackup(id){ clearTimeout(_bk); try{ localStorage.removeItem(DK(id)); }catch{} }
function restoreBackup(id){ let b=null; try{ b=JSON.parse(localStorage.getItem(DK(id))||'null'); }catch{} const d=P.pdraft; if(!b||!d||d.id!==id||d.dirty) return; if(Date.now()-b.at>30*864e5||DF.every(k=>JSON.stringify(b.d[k])===JSON.stringify(d[k]))){ dropBackup(id); return; }
  if(b.version===d.version){ Object.assign(d,b.d); d.rev=(d.rev||0)+1; d.dirty=true; P.prestored={id,at:b.at,same:true}; } else P.prestored={id,at:b.at,same:false,d:b.d}; }
function dirty(){ if(P.pdraft){ P.pdraft.dirty=true; P.pdraft.rev=(P.pdraft.rev||0)+1; setSaved('Unsaved changes'); backup(); } }
async function saveProp(quiet, extra){
  const dr=P.pdraft; if(!dr) return false;
  while(P.psaving){ await P.psaving; if(P.pdraft!==dr||(!dr.dirty&&!extra)) return !dr.dirty; }          // a second click waits for the first save, then saves what is left
  let ok=false, done; P.psaving=new Promise(z=>done=z); const rev=dr.rev||0; setSaved('Saving…');
  try{ const r=await api('/api/proposals/'+dr.id,{method:'PUT',body:JSON.stringify({version:dr.version,...Object.fromEntries(DF.map(k=>[k,dr[k]])),...(extra||{})})});
    dr.version=r.version; dr.dirty=(dr.rev||0)!==rev; if(dr.dirty) backup(true); else dropBackup(dr.id);      // typed while the save was on its way: still unsaved
    if(P.prestored&&P.prestored.id===dr.id&&P.prestored.same) P.prestored=null; P.pconflict=false; ok=true; if(!quiet) toast('Saved'); if(P.pdraft===dr&&S.viewArg===dr.id) await loadProp(dr.id,true); loadProposals(); }
  catch(e){ backup(true); if(/another window/.test(e.message)) P.pconflict=true; P.psaveErr=Date.now(); if(!quiet||e.status!==undefined) toast(e.message); render(); setSaved(e.status===409?'Not saved. See the note above':'Not saved. A copy is kept in this browser'); }
  P.psaving=null; done(); return ok;
}
window.__saveProp=saveProp;   // used by the browser tests to trigger the autosave path
setInterval(()=>{ if(S.token&&P.pdraft&&P.pdraft.dirty&&!P.psaving&&!P.pconflict&&!P.pcand&&Date.now()-(P.psaveErr||0)>20000) saveProp(true); }, 25000);
window.addEventListener('pagehide',()=>backup(true)); document.addEventListener('visibilitychange',()=>{ if(document.hidden) backup(true); }); window.addEventListener('online',()=>{ if(P.pdraft&&P.pdraft.dirty&&!P.pconflict) saveProp(true); });
window.__pbackup=backup;
window.addEventListener('beforeunload', e=>{ if(P.pdraft&&P.pdraft.dirty){ e.preventDefault(); e.returnValue=''; } });
const secState=s=>!(s.body||'').trim()?['Not started','']:(s.status==='generated'&&!s.reviewed)?['Generated: review it','warn']:(s.status==='suggested'&&!s.reviewed)?['Suggested: review it','warn']:markers(s.body)?[plural(markers(s.body),'item')+' to fill','warn']:s.reviewed?['Reviewed','good']:['Written','good'];
const rqState=(dr,t)=>{ const s=dr.sections.find(z=>z.key===t.section); return !s||!(s.body||'').trim()?'Answer in':/\[\[ADD: (?!optional)/.test(s.body)?'Finish in':'Answered in'; };
const ELT={open:'good',verified:'good',contractor:'brand',confirm:'warn',missing:'urgent',conflict:'urgent',no:'urgent'};
function eligCard(d,dr){ const E=d.eligibility||[]; if(!E.length) return ''; const ok=(dr.acks||{}).eligibility||{};
  return `<section class="card fcard" id="rq_eligibility" style="margin-bottom:12px"><div class="sect"><h2>Can you bid on this?</h2></div>
    <p class="muted" style="font-size:12.5px;margin:0 0 6px">What the solicitation asks, what's on file about you, and who said so. ConstructBid only says it looked something up when it did, with the date.</p>
    <ul class="rql">${E.map(e=>`<li class="rqi"><div class="rqh"><span class="tag ${ELT[e.state]}">${esc(e.state_label)}</span><span class="rqt"><b>${esc(e.label)}.</b> ${esc(e.requirement)}</span></div>${e.quote?`<div class="q2 rqq">“${esc(clip(e.quote,260))}”</div>`:''}<div style="font-size:13px;margin-top:3px">${esc(e.evidence)}${e.next?` <span class="muted">${esc(e.next)}</span>`:''}</div>${e.can_confirm?`<div class="rqc"><label class="tgl sm"><input type="checkbox" data-pelig="${esc(e.id)}" ${ok[e.id]?'checked':''}><span>I checked this for this offer</span></label></div>`:''}</li>`).join('')}</ul></section>`; }
function reqTab(d,dr){
  const rq=d.req; const by={}; rq.items.forEach(i=>(by[i.cat]=by[i.cat]||[]).push(i));
  const sig=new Set(dr.signatures||[]); const ack=new Set((dr.acks||{}).amendments||[]);
  const row=i=>{ let ctl='';
    if(i.cat==='forms'){ const fi=dr.forms.findIndex(f=>f.name===i.text); if(fi>=0) ctl=`<label class="tgl sm"><input type="checkbox" data-pform="${fi}" ${dr.forms[fi].have?'checked':''}><span>I have this ready</span></label>`; }
    if(i.cat==='signatures') ctl=`<label class="tgl sm"><input type="checkbox" data-psig="${esc(i.id)}" ${sig.has(i.id)?'checked':''}><span>Signed by an authorized person</span></label>`;
    if(i.id.startsWith('amend_')) ctl=`<label class="tgl sm"><input type="checkbox" data-pack="${esc(i.id.slice(6))}" ${ack.has(i.id.slice(6))?'checked':''}><span>Acknowledged</span></label>`;
    if(i.cat==='attachments'&&i.level==='attachment') ctl=`<label class="tgl sm"><input type="checkbox" data-patt ${(dr.acks||{}).attachments_read?'checked':''}><span>I have read them</span></label>`;
    return `<li class="rqi" id="rq_${esc(i.id)}"><div class="rqh"><span class="tag ${LV[i.level][1]}">${LV[i.level][0]}</span><span class="rqt">${esc(i.text)}</span>${i.src?pv(i.src.k):''}</div>${i.quote?`<div class="q2 rqq">“${esc(clip(i.quote,320))}” </div>`:''}${ctl||(d.targets||{})[i.id]?`<div class="rqc">${ctl}${(d.targets||{})[i.id]&&(d.targets[i.id].tab!=='req')?`<button class="linkbtn rqgo" data-pgo='${esc(JSON.stringify(d.targets[i.id]))}'>${d.targets[i.id].tab==='work'?`${rqState(dr,d.targets[i.id])} “${esc(d.targets[i.id].title)}”`:d.targets[i.id].tab==='pack'?'Open in the package':'See format checks'}</button>`:''}</div>`:''}</li>`; };
  const cats=rq.categories.filter(c=>c.n); const blank=c=>c.cat!=='submission'&&by[c.cat].every(i=>i.src&&i.src.k==='missing'&&!i.quote&&i.level!=='confirm');
  const found=cats.filter(c=>!blank(c)), none=cats.filter(blank);
  return `<div class="note" style="margin-bottom:12px"><b>${esc(rq.kind.label)}.</b> ${rq.kind.kind==='quote'?'A short quote: letter, price and the forms asked for. No long technical proposal.':rq.kind.kind==='sealed_bid'?'A sealed bid: the bid form, price schedule and required forms.':'A written proposal with the sections the solicitation asks for.'}${rq.kind.quote?` <span class="q2">“${esc(clip(rq.kind.quote,200))}”</span>`:''}</div>
    ${d.requirements.origin&&d.requirements.origin.kind!=='sam'?`<div class="banner" style="margin-bottom:12px">${ic('alert')}<span>${esc(d.requirements.origin.detail)} Check these requirements against the actual solicitation.</span></div>`:''}
    <details class="ntext" data-k="rqleg"><summary>What the labels mean</summary><div class="legend" style="margin-top:0">${Object.entries(LV).map(([k,v])=>`<span><span class="tag ${v[1]}">${v[0]}</span> ${esc(rq.levels[k])}</span>`).join('')}</div></details>
    ${eligCard(d,dr)}<div class="rqgrid">${found.map(c=>`<section class="card fcard rqcard"><div class="sect"><h2>${esc(c.label)}</h2></div><ul class="rql">${by[c.cat].map(row).join('')}</ul></section>`).join('')}</div>
    ${none.length?`<details class="card fcard" data-k="rqnone"><summary><b>Not found in the text here</b> <span class="muted">${none.map(c=>esc(c.label.toLowerCase())).join(', ')}</span></summary><ul class="rql" style="margin-top:8px">${none.flatMap(c=>by[c.cat]).map(row).join('')}</ul></details>`:''}
    <p class="muted" style="font-size:12px">Only what the notice text shows, with its words. ConstructBid has not read attachments that aren't text here. Always read the full solicitation.</p>
    <div class="nextbar"><button class="btn primary" data-ptab="work">Next: write the ${KINDW[rq.kind.kind]||'proposal'} →</button></div>`;
}
function qField(q,v){ const val=v==null?'':String(v);
  const inp=q.kind==='yesno'?`<select class="sel" data-pans="${esc(q.id)}"><option value="">Not answered</option><option ${val==='yes'?'selected':''} value="yes">Yes</option><option ${val==='no'?'selected':''} value="no">No</option></select>`
    :['status','staffstatus'].includes(q.kind)?`<select class="sel" data-pans="${esc(q.id)}"><option value="">Not answered</option>${Object.entries(((P.prop[S.viewArg]||{}).standing||{})[q.kind]||{}).map(([k,l])=>`<option value="${k}" ${val===k?'selected':''}>${esc(l)}</option>`).join('')}</select>`
    :q.kind==='number'?`<input inputmode="numeric" data-pans="${esc(q.id)}" value="${esc(val)}" style="max-width:160px">`
    :`<textarea rows="${val.length>120?4:2}" data-pans="${esc(q.id)}" data-keepfocus="pans_${esc(q.id)}" placeholder="Rough notes are fine">${esc(val)}</textarea>`;
  return `<label class="fld qf" id="qf_${esc(q.id)}"><span class="fl">${esc(q.q)}${q.required?' <span class="tag urgent">Needed</span>':''}${q.scope==='company'?' <span class="tag">Saved for every proposal</span>':''}</span>${inp}${q.help?`<span class="fh">${esc(q.help)}</span>`:''}${!val.trim()&&((P.prop[S.viewArg]||{}).prior||{})[q.id]?(()=>{ const pr=P.prop[S.viewArg].prior[q.id]; return `<span class="prior"><button type="button" class="btn sm" data-pprior="${esc(q.id)}">Use my earlier answer</button><span class="fh">“${esc(clip(pr.value,110))}” from ${esc(clip(pr.from,60))}. Check it fits this job.</span></span>`; })():''}</label>`; }
/* a question that depends on another answer appears as soon as that answer exists */
function whenShow(){ const A=P.pdraft.answers, has=k=>String(A[k]==null?'':A[k]).trim(); document.querySelectorAll('[data-when]').forEach(e=>{ e.hidden=!(e.dataset.when.split(' ').some(has)||has(e.dataset.wq)); }); }
function priceEditor(dr){
  const L=dr.price_lines; let tot=0; L.forEach(l=>{ const q=l.qty===''||l.qty==null?1:+l.qty; if(l.unit_price!==''&&l.unit_price!=null) tot+=q*(+l.unit_price||0); });
  return `<div class="sect" style="margin-top:12px"><h2 style="font-size:14px">Price schedule</h2></div><div class="ptbl" id="qf_price_lines"><div class="ptr pth"><span>Item</span><span>Description</span><span>Qty</span><span>Unit</span><span>Unit price</span><span></span></div>
    ${L.map((l,i)=>`<div class="ptr"><input aria-label="Item" data-pl="${i}" data-plk="clin" value="${esc(l.clin||'')}" placeholder="0001"><input aria-label="Description" data-pl="${i}" data-plk="description" value="${esc(l.description||'')}"><input aria-label="Quantity" inputmode="decimal" data-pl="${i}" data-plk="qty" value="${l.qty==null?'':esc(l.qty)}"><input aria-label="Unit" data-pl="${i}" data-plk="unit" value="${esc(l.unit||'')}" placeholder="LS"><input aria-label="Unit price" inputmode="decimal" data-pl="${i}" data-plk="unit_price" value="${l.unit_price==null?'':esc(l.unit_price)}" placeholder="0.00"><button class="btn sm quiet icon" data-pldel="${i}" aria-label="Remove line">×</button></div>`).join('')}
    <div class="ptfoot"><button class="btn sm" data-pladd>${ic('plus')}Add line</button>${((P.prop[S.viewArg]||{}).price_sheets||[]).map(f=>`<button class="btn sm quiet" data-plsheet="${esc(f.id)}">Copy ${plural(f.lines.length,'line')} from ${esc(clip(f.name,34))}</button>`).join('')}<b>Total ${money(tot)}</b></div></div>
    <p class="muted" style="font-size:12px;margin:6px 0 0">Enter prices exactly as in the solicitation's schedule. The Word export shows this as a table. The agency's own form (SF 1442, SF 1449 or bid schedule) is still what you sign and submit.</p>`; }
function candBox(c){
  const bad=c.flags.filter(f=>!f.supported);
  return `<div class="cand card" id="pcand"><div class="sect"><h2 style="font-size:14px">${c.source==='simulated_ai'?'Simulated AI draft':c.source==='ai'?'AI-assisted draft':'Draft from your answers'} for “${esc(c.title)}”</h2><span class="muted" style="font-size:12px">Not saved yet</span></div>
    <p class="muted" style="font-size:12.5px;margin:0 0 6px">${esc(c.note)} Sources: ${esc(c.sources.join(', '))}.</p>
    ${bad.length?`<div class="banner warn" style="margin:6px 0">${ic('alert')}<div><b>${plural(bad.length,'claim')} nothing you entered supports.</b> ${c.source==='deterministic'?'':'They are wrapped in [[CONFIRM]] so they can’t pass as facts.'}<ul class="ul2" style="margin-top:4px">${bad.slice(0,8).map(f=>`<li><span class="li-t"><b>${esc(f.label)}:</b> “${esc(clip(f.sentence,140))}” <span class="muted">${esc(f.reason)}</span></span></li>`).join('')}</ul></div></div>`:''}
    <pre class="candtxt">${esc(c.text)}</pre>
    <div class="factions">${c.empty?`<button class="btn primary" data-pcand="use">Use this text</button>`:`<button class="btn primary" data-pcand="append">Add below my text</button><button class="btn" data-pcand="replace">Replace my text…</button>`}<button class="btn quiet" data-pcand="discard">Discard</button></div></div>`; }
function workTab(d,dr){
  const secs=dr.sections; const cur=secs.find(s=>s.key===P.psec)||secs[0]; if(!cur) return '<p class="muted">No sections.</p>';
  const g=d.guidance[cur.key]||{questions:[],have:[],missing:[],reuse:[],verify:[]}; const lib=d.library; const facts=d.facts;
  const isPrice=/^(pricing)$/.test(cur.key)||(cur.key.startsWith('sol_')&&/price|cost/i.test(cur.title));
  const nav=`<aside class="card fcard pwnav"><div class="sect"><h2>Sections</h2><span class="muted" style="font-size:12px">${secs.filter(s=>s.included!==false).length} included</span></div>
    <select class="sel pwsel" data-psecsel aria-label="Section">${secs.map(s=>`<option value="${esc(s.key)}" ${s.key===cur.key?'selected':''}>${esc(s.title)}${s.included===false?' (left out)':s.required?' (required)':''} · ${secState(s)[0]}</option>`).join('')}</select>
    <div class="pwlist">${secs.map((s,i)=>`<div class="pwrow ${s.key===cur.key?'on':''} ${s.included===false?'off':''}"><button class="pwsec" data-psec="${esc(s.key)}">${esc(s.title)}<span class="muted" style="display:block;font-size:11.5px">${s.included===false?'Left out':`${s.required?'Required · ':''}${secState(s)[0]}`}</span></button>
      <span class="pwmv"><button class="btn sm quiet icon" data-pmove="${i}" data-dir="-1" aria-label="Move ${esc(s.title)} up">↑</button><button class="btn sm quiet icon" data-pmove="${i}" data-dir="1" aria-label="Move ${esc(s.title)} down">↓</button></span></div>`).join('')}</div>
    <form data-paddsec style="display:flex;gap:6px;margin-top:10px"><input name="t" placeholder="Add a section" aria-label="New section title"><button class="btn sm" aria-label="Add section">${ic('plus')}</button></form></aside>`;
  const st=secState(cur);
  const guide=`<details class="guide" data-k="guide:${esc(cur.key)}" ${!(cur.body||'').trim()?'open':''}><summary><b>What goes here</b> <span class="muted">${esc(clip(g.what||'',90))}</span></summary>
    <div class="gg"><div><h4>What belongs here</h4><p>${esc(g.what||'')}</p><h4>Why it's needed</h4><p>${esc(g.why||cur.why||'')}</p></div>
    <div>${g.have.length?`<h4>Already available</h4><ul>${g.have.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>`:''}${g.missing.length?`<h4>Still needed</h4><ul>${g.missing.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>`:''}
    ${g.reuse.length?`<h4>You can reuse</h4><ul>${g.reuse.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>`:''}${g.verify.length?`<h4>Verify before submitting</h4><ul>${g.verify.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>`:''}</div></div>
    ${(g.answers_for||[]).length?`<h4 style="margin-top:10px">The solicitation says, and this section should answer</h4><ul class="ansfor">${g.answers_for.slice(0,10).map(a=>`<li><span class="tag ${LV[a.level][1]}">${LV[a.level][0]}</span><span>${esc(clip(a.quote||a.text,220))}</span></li>`).join('')}</ul>${g.answers_for.length>10?`<button class="linkbtn" data-ptab="req">${g.answers_for.length-10} more on the Requirements step</button>`:''}`:''}
    ${cur.why&&cur.origin==='solicitation'?`<p class="q2" style="font-size:12.5px">From the notice: “${esc(cur.why)}”</p>`:''}</details>`;
  const by=p=>g.questions.filter(q=>(q.place||'need')===p); const QF=q=>qField(q,dr.answers[q.id]); const met=q=>!(q.when||[]).length||q.when.some(k=>String(dr.answers[k]==null?'':dr.answers[k]).trim())||String(dr.answers[q.id]==null?'':dr.answers[q.id]).trim();
  const wrap=q=>(q.when||[]).length?`<div data-when="${esc(q.when.join(' '))}" data-wq="${esc(q.id)}" ${met(q)?'':'hidden'}>${QF(q)}</div>`:QF(q);
  const need=by('need'), extra=by('extra'), saved=by('saved'), els=by('elsewhere'), nx=extra.filter(met).length, done=extra.filter(q=>String(dr.answers[q.id]==null?'':dr.answers[q.id]).trim()).length;
  const pri=(d.prior||{}), again=extra.concat(need).filter(q=>['protection','equipment','reporting','changes','qc_points','safety_docs','sub_coord'].includes(q.id)&&pri[q.id]&&!String(dr.answers[q.id]||'').trim());
  const qs=g.questions.length?`<div class="qs"><div class="sect"><h2 style="font-size:14px">${need.length?'Answer these':'Your answers for this section'}</h2><span class="muted" style="font-size:12px">Plain English or rough notes. Nothing is added that you don't write.</span></div>${need.map(wrap).join('')||(extra.length?'<p class="muted" style="font-size:13px;margin:4px 0">This bid doesn’t ask for anything here. The questions below are optional.</p>':'')}
    ${els.length?`<p class="muted" style="font-size:12.5px;margin:8px 0 0">Asked once, in ${[...new Map(els.map(q=>[q.at.key,q.at])).values()].map(a=>`<button class="linkbtn" data-psec="${esc(a.key)}">${esc(a.title)}</button>`).join(' and ')}: ${esc(els.map(q=>q.q.replace(/[?.].*$/,'').toLowerCase()).join('; '))}.</p>`:''}
    ${again.length?`<p style="font-size:12.5px;margin:8px 0 0"><button class="btn sm" data-ppriorall="${esc(again.map(q=>q.id).join(' '))}">Bring in ${plural(again.length,'answer')} from your earlier proposal</button> <span class="muted">Work methods only. Never people, dates, prices or certificates. Read each one before you use it.</span></p>`:''}
    ${extra.length?`<details class="qx" data-k="qx:${esc(cur.key)}" ${done?'open':''}><summary><b>Make this section stronger</b> <span class="muted">${plural(nx,'optional question')}${done?`, ${done} answered`:''}</span></summary>${extra.map(wrap).join('')}</details>`:''}
    ${saved.length?`<details class="qx" data-k="qs:${esc(cur.key)}"><summary>${ic('check')}<b>From your company profile</b> <span class="muted">${esc(clip(saved.map(q=>dr.answers[q.id]).join(' · '),90))}</span></summary>${saved.map(QF).join('')}</details>`:''}</div>`:'';
  const aiLab=d.ai_mode==='simulated'?'Help me write (simulated AI)':d.ai_available?'Help me write (AI)':'Help me write';
  const isPP=/^past_performance$/.test(cur.key)||(cur.key.startsWith('sol_')&&/past performance|experience|references/i.test(cur.title));
  const picked=new Set((dr.picks||{}).past_performance||[]); const byId=Object.fromEntries(lib.past_performance.map(p=>[p.id,p]));
  const ranked=isPP&&(d.pp_rank||[]).length?`<div class="qs"><div class="sect"><h2 style="font-size:14px">Your projects, most similar first</h2></div>${d.pp_rank.map(k=>{ const p=byId[k.id]; if(!p) return ''; return `<div class="docrow pprk"><div style="flex:1;min-width:0"><b>${esc(p.project_name)}</b> <span class="tag ${k.score>=60?'good':''}">${esc(k.fit)}</span>${k.confidential?' <span class="tag warn">Confidential</span>':''}<div class="muted" style="font-size:12.5px">${esc(k.why.join('. ')||'Nothing in common found')}${k.why.length?'.':''}${k.watch.length?` <span style="color:var(--warn)">${esc(k.watch.join('. '))}.</span>`:''}</div></div><button class="btn sm" data-ppadd="${esc(k.id)}">${picked.has(k.id)?'Add again':'Add'}</button></div>`; }).join('')}<p class="muted" style="font-size:12px;margin:6px 0 0">Compared on trade, building type, size, state and dates. Nothing goes in until you add it.</p></div>`:'';
  const empties=secs.filter(s=>s.included!==false&&!(s.body||'').trim()).length;
  const tools=`<div class="ptools"><button class="btn sm primary" data-pdraft="draft">${ic('spark')}${(cur.body||'').trim()?'Draft again from my answers':'Start a draft'}</button>
      <button class="btn sm" data-pdraft="ai" title="${d.ai_available?'':'AI help is off here; this builds the text from your answers instead'}">${aiLab}</button>
      <button class="btn sm" data-pdraft="improve" ${(cur.body||'').trim()?'':'disabled'}>Improve my wording</button>
      <select class="sel" data-pinsert aria-label="Insert into this section"><option value="">Insert…</option>${lib.past_performance.length?`<optgroup label="Past performance">${lib.past_performance.map(p=>`<option value="pp:${esc(p.id)}">${esc(p.project_name)}${p.confidential?' (confidential)':''}</option>`).join('')}</optgroup>`:''}${lib.snippets.length?`<optgroup label="Library">${lib.snippets.map(s=>`<option value="sn:${esc(s.id)}">${esc(s.title)}</option>`).join('')}</optgroup>`:''}${facts.length?`<optgroup label="Company information">${facts.map((f,i)=>`<option value="fact:${i}">${esc(f.label)}: ${esc(clip(f.value,40))}</option>`).join('')}</optgroup>`:''}</select>
      <button class="btn sm quiet" data-pcheck>Review this section</button></div>`;
  const chk=P.pchk&&P.pchk.key===cur.key?`<div class="note" style="margin:6px 0">${P.pchk.flags.filter(f=>!f.supported).length?`<b>Claims to check:</b><ul class="ul2">${P.pchk.flags.filter(f=>!f.supported).map(f=>`<li><span class="li-t"><b>${esc(f.label)}:</b> “${esc(clip(f.sentence,140))}” <span class="muted">${esc(f.reason)}</span></span></li>`).join('')}</ul>`:'<b>No unsupported claims found</b> in this section.'} ${P.pchk.markers?plural(P.pchk.markers,'marker')+' still to resolve.':''}</div>`:'';
  const main=`<section class="card fcard"><div class="sect"><h2>${esc(cur.title)}</h2><div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">${cur.required?'<span class="tag urgent">Required by the solicitation</span>':'<span class="tag">Not required by the notice</span>'}<span class="tag ${st[1]}">${st[0]}</span><label class="tgl sm" style="margin:0"><input type="checkbox" data-pinc ${cur.included!==false?'checked':''}><span>Include</span></label></div></div>
    ${guide}${ranked}${qs}${isPrice?priceEditor(dr):''}
    <div class="sect" style="margin-top:14px"><h2 style="font-size:14px">Section text</h2></div>${tools}
    ${P.pcand&&P.pcand.key===cur.key?candBox(P.pcand):''}${chk}
    <textarea class="pedit" id="pedit" data-keepfocus="pedit" data-keepscroll="pedit" rows="16" aria-label="${esc(cur.title)} text" placeholder="Answer the questions above and choose Start a draft, or write here.">${esc(cur.body||'')}</textarea>
    ${(g.stronger||[]).length?`<div class="note" style="margin:8px 0"><b>To make this section more convincing</b><ul class="ul2">${g.stronger.map(x=>`<li>${esc(x)}</li>`).join('')}</ul><span class="muted" style="font-size:12px">Add it to your answers, then draft again. Optional: nothing here stops you from finishing.</span></div>`:''}
    <div class="muted" style="font-size:12px;margin-top:6px" id="pmarkinfo">${markers(cur.body)?`${plural(markers(cur.body),'item')} still marked [[ADD: …]] or [[CONFIRM: …]].`:'No [[ADD]] or [[CONFIRM]] markers in this section.'} “- ” makes a bullet, “1. ” a numbered item.</div>
    ${markerList(cur)}
    <div class="factions" style="margin-top:8px"><label class="tgl" style="margin:0"><input type="checkbox" data-previewed ${cur.reviewed?'checked':''} ${(cur.body||'').trim()?'':'disabled'}><span>I've reviewed this section</span></label><button class="btn sm quiet" data-ptab="export" data-pversgo>Earlier versions</button></div>
    <div class="legend"><span><b>[[ADD: …]]</b> information you still need to write</span><span><b>[[CONFIRM: …]]</b> a statement you must check and approve</span></div></section>`;
  const all=empties>1&&!P.pcand?`<div class="note drall"><span><b>${plural(empties,'section')} not started.</b> Answer the questions you can, then draft them together. You review each one after.</span><button class="btn sm primary" data-pdraftall>${ic('spark')}Draft all empty sections</button></div>`:'';
  return `${all}<div class="pwgrid">${nav}${main}</div>`;
}
function markerList(cur){
  const ms=[...String(cur.body||'').matchAll(/\[\[(ADD|CONFIRM):\s*([^\]]+?)\]\]/g)]; if(!ms.length) return '';
  return `<div class="mklist"><div class="muted" style="font-size:12.5px;margin:8px 0 4px"><b>Items in this section</b> · resolve each one; write missing information into the text above.</div>${ms.slice(0,30).map((m,i)=>{ const claim=m[1]==='CONFIRM'&&/\(unsupported /.test(m[2]);
    return `<div class="mk"><span class="tag ${m[1]==='ADD'?'urgent':'warn'}">${m[1]==='ADD'?'Write':claim?'Unsupported claim':'Confirm'}</span><span class="mkt">${esc(clip(m[2].replace(/\s*\(unsupported [^)]*\)\s*$/,''),200))}</span>
      <span class="mka">${m[1]==='ADD'?`<button class="btn sm quiet" data-mk="${i}" data-mka="drop">Leave out</button>`:claim?`<button class="btn sm" data-mk="${i}" data-mka="keep">It's true, keep it</button><button class="btn sm quiet" data-mk="${i}" data-mka="drop">Delete it</button>`:`<button class="btn sm" data-mk="${i}" data-mka="ok">Confirmed</button>`}</span></div>`; }).join('')}</div>`;
}
/* ---------- solicitation changes: what it was, what it is now, what to do. Nothing here edits the proposal ---------- */
function changesPanel(d){
  const L=d.open_changes||[], H=d.change_history||[]; if(!L.length&&!H.length) return '';
  const old=v=>v?`<div class="chg-was"><span>Before</span><div>${esc(v)}</div></div>`:'', now=v=>v?`<div class="chg-now"><span>Now</span><div>${esc(v)}</div></div>`:'';
  const card=c=>`<li class="chg" id="chg_${esc(c.id)}"><div class="chg-h"><b>${esc(c.label)} ${c.before&&c.after?'changed':c.after?'added':'removed'}</b></div>${old(c.before)}${now(c.after||(c.before?'No longer in the solicitation text':''))}
      <p class="chg-do">${esc(c.action)}</p><div class="factions">${c.pack?`<button class="btn sm" data-pgo='${esc(JSON.stringify({tab:'pack',field:c.pack}))}'>Open the form</button>`:''}${(c.sections||[]).slice(0,4).map(s=>`<button class="btn sm" data-pgo='${esc(JSON.stringify({tab:'work',section:s.key}))}'>Check ${esc(clip(s.title,34))}</button>`).join('')}<button class="btn sm primary" data-chgok="${esc(c.id)}">I've handled this</button></div></li>`;
  return `<section class="card fcard" id="chgBox">${L.length?`<div class="sect"><h2>Solicitation changes to check <span class="muted" style="font-size:13px">${L.length}</span></h2>${L.length>1?'<button class="btn sm quiet" data-chgok="*">I\'ve handled all of these</button>':''}</div>
      <p class="muted" style="font-size:13px;margin:0 0 8px">${d.status==='submitted'?'These came after your draft. Your submitted record is unchanged. Ask the contracting officer whether you need to respond.':'Your text, prices and files were not changed. Final files stay locked until each change is handled. Working drafts are always available.'}</p><ul class="chgl">${L.map(card).join('')}</ul>`:''}
    ${H.length?`<details class="ntext" data-k="chghist"><summary>${ic('hist')}Changes you already handled <span class="muted">${H.length}</span></summary><ul class="ul2">${H.map(c=>`<li><span class="li-t"><b>${esc(c.label)}</b> <span class="muted">${esc(fmtD(c.handled_at))}</span><span class="li-s">${c.before?'Was: '+esc(clip(c.before,160))+'. ':''}${c.after?'Now: '+esc(clip(c.after,160)):'Removed'}</span></span></li>`).join('')}</ul></details>`:''}</section>`;
}
document.addEventListener('click',async e=>{ const t=e.target.closest('[data-chgok]'); if(!t) return; const d=PD(); if(!d) return; const ids=t.dataset.chgok==='*'?d.open_changes.map(c=>c.id):[t.dataset.chgok];
  if(ids.length>1&&!confirm(`Mark ${ids.length} changes as handled? Only do this if you checked each one.`)) return;
  t.disabled=true; try{ if(P.pdraft&&P.pdraft.dirty) await saveProp(true); await api(`/api/proposals/${S.viewArg}/changes`,{method:'POST',body:JSON.stringify({ids,version:PD().version})}); await loadProp(S.viewArg); render(); toast(ids.length>1?'Changes marked as handled':'Change marked as handled'); }catch(err){ toast(err.message); t.disabled=false; } });
const stageStrip=d=>`<ol class="pstg" aria-label="Where this proposal stands">${d.pack.stages.map(x=>`<li class="${x.done?'done':''}"><span class="sti">${x.done?ic('check'):''}</span><div><b>${esc(x.label)}</b><span>${esc(x.text)}</span></div></li>`).join('')}</ol>`;
function readyTab(d,dr){
  const r=d.readiness; const pr=r.progress; const pct=pr.total?Math.round(100*pr.done/pr.total):0;
  const open=r.groups.filter(g=>g.mandatory&&g.items.length), done=r.groups.filter(g=>g.mandatory&&!g.items.length), rest=r.groups.filter(g=>!g.mandatory&&g.items.length);
  const li=it=>`<li><span class="li-t">${esc(it.text)}</span><span class="rda">${it.confirm?`<button class="btn sm quiet" data-pconfirm="${esc(it.confirm)}">It's right</button>`:''}<button class="btn sm" data-pgo='${esc(JSON.stringify(it.go))}'>Go</button></span></li>`;
  const src=x=>x&&(x.quote||x.where)?`<span class="xsrc"><b>${esc(x.where)}</b> ${x.quote?`“${esc(x.quote)}”`:''}</span>`:'';
  const xcmp=()=>`<details class="xcmp" data-k="xcmp" open><summary class="btn sm primary">${r.compare.filter(c=>!c.ok).length} to compare</summary><ol>${r.compare.map(c=>`<li class="${c.ok?'ok':''}"><div class="cm-a">${c.must?`<span class="muted">They require</span>${esc(c.must)}`:'<span class="muted">Everything else you wrote</span>Nothing here matched a requirement. Look for a leftover name, a promise or a condition you don\'t mean.'}</div><div class="cm-b"><span class="muted">You wrote</span>${c.yours.length?c.yours.map(y=>`<p>${esc(y.text)} <button class="linkbtn" data-pgo='${esc(JSON.stringify({tab:'work',section:y.section}))}'>${esc(y.where)}</button></p>`).join(''):'<p class="cm-none">Nothing in your proposal seems to mention this.</p>'}</div><div class="cm-c">${c.ok?`<span class="tag good">${ic('check')}You compared this</span>`:`<button class="btn sm" data-pconfirm="${esc(c.id)}">${!c.must?'I read these':c.yours.length?'These agree':"That's fine"}</button>`}</div></li>`).join('')}</ol></details>`;
  const xset=c=>`<form class="xset" data-psettle="${esc(c.id)}"><fieldset><legend>Which one are you following?</legend>${c.options.map(o=>`<label class="tgl sm"><input type="radio" name="follow" value="${o.n}" ${c.stricter===o.n?'data-strict':''}><span><b>${o.n}</b> “${esc(clip(o.quote,120))}”</span></label>`).join('')}</fieldset>
      <label for="src_${esc(c.id)}">How was it settled?</label><select class="inp" id="src_${esc(c.id)}" name="source" required><option value="">Choose…</option><option value="answer">The contracting officer answered in writing</option><option value="amendment">An amendment settled it</option>${c.stricter!=null?`<option value="strict">No answer yet. I'm following the stricter one (${c.stricter})</option>`:''}</select>
      <div data-refbox><label for="ref_${esc(c.id)}">Who answered, when, and where it's written down</label><input class="inp" id="ref_${esc(c.id)}" name="ref" maxlength="200" placeholder="Such as: email from the contracting officer, January 6, 2027"></div><p class="muted" style="font-size:12px;margin:4px 0 8px">With no answer, this stays listed as an open question when you export.</p><button class="btn sm primary">Record this</button></form>`;
  const xl=it=>`<li class="xf"><div class="li-t"><b>${esc(it.text)}</b>${src(it.a)}${src(it.b)}
      <span class="rda">${it.go?`<button class="btn sm primary" data-pgo='${esc(JSON.stringify(it.go))}'>${it.go.field==='price_lines'?'Go to price lines':it.go.tab==='pack'?'Go to files':/^You haven't marked/.test(it.text||'')?'Open it':'Fix it here'}</button>`:''}${it.settle?xset(it.settle):''}${it.compare?xcmp():''}${it.go2&&it.go2.tab?`<button class="btn sm" data-pgo='${esc(JSON.stringify(it.go2))}'>${it.go2.field==='price_lines'?'Go to price lines':it.go2.tab==='pack'?'Go to files':it.go2.section==='past_performance'?'Go to past projects':'Go to the wording'}</button>`:''}${it.confirm?it.why?`<details class="xwhy" data-k="xw_${esc(it.confirm)}"><summary class="btn sm quiet">It isn't a problem</summary><form data-pwhy="${esc(it.confirm)}"><label for="w_${esc(it.confirm)}">Why is this right as it is? It's kept with your proposal, not sent.</label><input class="inp" id="w_${esc(it.confirm)}" name="why" minlength="8" maxlength="200" required placeholder="Such as: the base price includes it"><button class="btn sm">Keep it</button></form></details>`:`<button class="btn sm quiet" data-pconfirm="${esc(it.confirm)}">I checked, it's right</button>`:''}</span></div></li>`;
  const xgrp=g=>`<section class="card fcard rdg xg"><div class="sect"><h2>${esc(g.label)} <span class="muted" style="font-size:13px">${g.items.length}</span></h2></div>${(r.kinds||[]).filter(k=>k.n).map(k=>`<h3 class="xk ${k.id}">${esc(k.label)} <span>${k.n}</span></h3><ul class="ul2">${g.items.filter(i=>(i.kind||'confirm')===k.id).map(xl).join('')}</ul>`).join('')}</section>`;
  const grp=g=>g.id==='consistency'?xgrp(g):`<section class="card fcard rdg"><div class="sect"><h2>${esc(g.label)} <span class="muted" style="font-size:13px">${g.items.length}</span></h2></div><ul class="ul2">${g.items.slice(0,6).map(li).join('')}</ul>${g.items.length>6?`<details class="ntext" data-k="rd_${g.id}"><summary>${g.items.length-6} more</summary><ul class="ul2">${g.items.slice(6).map(li).join('')}</ul></details>`:''}</section>`;
  return `<div class="rdhead card fcard"><div style="min-width:0;flex:1"><div class="rdbig">${r.ready?(d.pack.stages.find(x=>x.id==='ready').done?'Ready for you to submit':'The proposal is finished'):`${plural(r.blocking,'item')} left`}</div><div class="muted" style="font-size:13px">${pr.done} of ${pr.total} things this solicitation asks for are done.</div>
      <div class="bar" style="margin-top:8px"><span style="width:${pct}%"></span></div></div>${r.ready?`<button class="btn primary" data-ptab="export">Export →</button>`:''}</div>
    ${stageStrip(d)}
    ${dr.dirty?'<div class="banner">'+ic('alert')+'You have unsaved changes. <button class="linkbtn" data-psave>Save</button> to update this list.</div>':''}
    ${open.length?`<div class="rdgrid">${open.map(grp).join('')}</div>`:''}
    ${(r.carried||[]).length?`<section class="card fcard rdg xg" id="carried"><div class="sect"><h2>Going out on your own judgment <span class="muted" style="font-size:13px">${r.carried.length}</span></h2></div><p class="muted" style="font-size:13px;margin:0 0 6px">These don't stop you. They're also written in the package's Read first file.</p><ul class="ul2">${r.carried.map(x=>`<li><span class="li-t">${esc(x)}</span></li>`).join('')}</ul></section>`:''}
    ${(r.settled||[]).length?`<details class="card fcard rdg opt" data-k="rdo_set"><summary><b>How the solicitation's own contradictions were settled</b> <span class="muted">${r.settled.length}</span></summary><ul class="ul2" style="margin-top:6px">${r.settled.map(c=>`<li><span class="li-t"><b>${esc(c.label)}: ${c.follow}</b> (not ${c.options.find(o=>o.n!==c.follow).n})<br><span class="muted">${c.source==='strict'?'The stricter one. The contracting officer has not answered.':(c.source==='amendment'?'Amendment: ':'Written answer: ')+esc(c.ref)}</span></span><span class="rda"><button class="btn sm quiet" data-punsettle="${esc(c.id)}">Change</button></span></li>`).join('')}</ul></details>`:''}
    ${(r.answered||[]).length?`<details class="card fcard rdg opt" data-k="rdo_ans"><summary><b>You said these are right</b> <span class="muted">${r.answered.length}</span></summary><ul class="ul2" style="margin-top:6px">${r.answered.map(a=>`<li><span class="li-t">${esc(a.text)}${a.reason?`<br><span class="muted">Your reason: ${esc(a.reason)}</span>`:''}</span><span class="rda"><button class="btn sm quiet" data-punconfirm="${esc(a.id)}">Undo</button></span></li>`).join('')}</ul></details>`:''}
    ${done.length?`<p class="rddone">${ic('check')}<span><b>Nothing open:</b> ${done.map(g=>esc(g.id==='consistency'||/agree with itself/.test(g.label)?'points that disagree':g.label.toLowerCase())).join(', ')}.</span></p>`:''}
    ${rest.map(g=>`<details class="card fcard rdg opt" data-k="rdo_${g.id}"><summary><b>${esc(g.id==='manual'?'Check these yourself':g.label)}</b> <span class="muted">${g.items.length}</span></summary><ul class="ul2" style="margin-top:6px">${g.items.map(li).join('')}</ul></details>`).join('')}
    <p class="muted" style="font-size:12px">${esc(r.disclaimer)}</p>`;
}
/* ---------- submission package: "In the package" only ever means a real file goes into the ZIP ---------- */
const PKT={included:'good',unsigned:'warn',uploaded:'warn',prepared:'warn',signed:'brand',completed:'brand',acknowledged:'brand',unplanned:'warn',planned:'warn',dispatched:'brand',delivered:'good',review:'warn',missing:'urgent',na:''};
const PKOPT=[['','Choose…'],['missing','Not ready'],['prepared','Filled in, not signed'],['signed','Signed'],['confirmed','Ready (nothing to sign)'],['separate','Will send it separately'],['dispatched','Sent separately'],['delivered','Sent, and it arrived'],['review','Needs review'],['na','Doesn\'t apply']];
const pks=id=>{ const k=P.pdraft.package=P.pdraft.package||{}; return k[id]=k[id]||{files:[],include:true,note:''}; };
function packTab(d,dr){
  const pk=d.pack; const docs=pk.docs; const lib=pk.library; const inn=pk.rows.filter(x=>x.in_package), out=pk.rows.filter(x=>!x.in_package);
  const row=x=>{ const st=(dr.package||{})[x.id]||{}; const cur=st.status||(x.state==='missing'?'':x.state);
    return `<section class="card fcard pkr" id="rq_${esc(x.id)}"><div class="pkh"><div style="min-width:0"><b>${esc(x.name)}</b>${x.required?'':' <span class="tag">Optional</span>'}${x.quote?`<div class="q2 rqq clamp2">“${esc(clip(x.quote,200))}”</div>`:''}</div><span class="tag ${PKT[x.status]}">${esc(x.label)}</span></div>
      ${x.files.map(f=>`<div class="docrow"><div>${ic('doc')}</div><div style="flex:1;min-width:0;overflow-wrap:anywhere">${esc(f.name)}<div class="muted" style="font-size:12px">${Math.max(1,Math.round(f.size/1024)).toLocaleString()} KB${f.expires_on?' · expires '+esc(fmtD(f.expires_on)):''}</div></div><label class="tgl sm" style="margin:0"><input type="checkbox" data-pkinc="${esc(x.id)}" ${x.include?'checked':''}><span>In package</span></label><button class="btn sm quiet icon" data-pkrm="${esc(x.id)}" data-f="${esc(f.id)}" aria-label="Remove ${esc(f.name)}">×</button></div>`).join('')}
      <div class="pkc"><select class="sel" data-pkst="${esc(x.id)}" aria-label="Status of ${esc(x.name)}">${PKOPT.filter(([k])=>k!=='signed'||x.needs_signature||x.group!=='amendments').map(([k,l])=>`<option value="${k}" ${cur===k?'selected':''}>${l}</option>`).join('')}</select>
        <label class="btn sm pkup">${ic('plus')}Upload file<input type="file" data-pkfile="${esc(x.id)}" accept=".pdf,.doc,.docx,.xls,.xlsx,.png,.jpg,.jpeg,.txt,.csv"></label>
        ${lib.length?`<select class="sel" data-pklib="${esc(x.id)}" aria-label="Attach from Library"><option value="">From Library…</option>${lib.map(l=>`<option value="${esc(l.id)}">${esc(clip(l.name,60))}</option>`).join('')}</select>`:''}</div>
      <ul class="pkf" aria-label="Where this document stands">${[['available','File here'],['completed','Filled in'],['signed','Signed'],['included','In the package'],['dispatched','Sent'],['delivered','Arrived']].filter(([k])=>x.facts[k]!==null&&!(['dispatched','delivered'].includes(k)&&!x.facts.separate)&&!(k==='included'&&x.facts.separate)).map(([k,l])=>`<li class="${x.facts[k]?'y':''}">${x.facts[k]?ic('check'):'<i></i>'}${l}<span class="sr">${x.facts[k]?': yes':': no'}</span></li>`).join('')}</ul>
      ${cur==='separate'?`<div class="pksep">${field('How will it go?',`<input data-pkx="method" data-id="${esc(x.id)}" value="${esc(st.method||'')}" placeholder="Courier, hand delivery, email">`)}${field('Planned date',`<input type="date" data-pkx="by" data-id="${esc(x.id)}" value="${esc(st.by||'')}">`)}</div><p class="muted" style="font-size:12.5px;margin:4px 0 0">This is a plan. When it has actually gone out, change the status to “Sent separately”.</p>`:['dispatched','delivered'].includes(cur)?`<div class="pksep">${field('Date it was sent',`<input type="date" max="${todayET()}" data-pkx="sent_on" data-id="${esc(x.id)}" value="${esc(st.sent_on||'')}">`)}${field('How',`<input data-pkx="method" data-id="${esc(x.id)}" value="${esc(st.method||'')}" placeholder="Courier">`)}${field('Tracking or receipt',`<input data-pkx="ref" data-id="${esc(x.id)}" value="${esc(st.ref||'')}" placeholder="Optional">`)}</div>${cur==='delivered'?`<div class="pksep">${field('Date it was received',`<input type="date" max="${todayET()}" data-pkx="received_on" data-id="${esc(x.id)}" value="${esc(st.received_on||'')}">`)}</div>`:''}${!st.sent_on?'<p class="pknx">Enter the date it was sent. Until then it counts as planned.</p>':cur==='delivered'&&!st.received_on?'<p class="pknx">Enter the date it was received. Until then it counts as sent, not delivered.</p>':''}`:''}
      ${['na','separate','review'].includes(cur)||x.note?`<input class="inp pkn" data-pknote="${esc(x.id)}" value="${esc(st.note||'')}" placeholder="${cur==='na'?'Why it isn\'t needed (required)':'Note (optional)'}" aria-label="Note for ${esc(x.name)}">`:''}
      ${x.next.length?`<p class="pknx">Next: ${esc(x.next[0])}</p>`:''}</section>`; };
  const need=pk.rows.filter(x=>!x.settled), ok=pk.rows.filter(x=>x.settled);
  return `${stageStrip(d)}
    ${pk.warnings.map(w=>`<div class="banner">${ic('alert')}<span>${esc(w)}</span></div>`).join('')}
    <div class="cgrid pkg"><div class="stack2" style="gap:12px">
      ${need.length?`<h2 class="pkt">Still needed <span class="muted">${need.length}</span></h2>${need.map(row).join('')}`:''}
      ${ok.length?`<h2 class="pkt">Settled <span class="muted">${ok.length}</span></h2>${ok.map(row).join('')}`:''}
      ${pk.rows.length?'':'<div class="card fcard"><p style="margin:0">The notice text names no forms or amendments. Check the full solicitation, and add what it asks for below.</p></div>'}
      <form class="card fcard" data-pkadd style="display:flex;flex-direction:row;align-items:center;gap:8px;flex-wrap:wrap"><input class="inp" name="t" placeholder="Add another document, such as a license" aria-label="Another document" style="flex:1 1 200px"><button class="btn">Add</button></form></div>
    <section class="card fcard pkz"><div class="sect"><h2>Download the package</h2></div>
      <fieldset class="pkm"><legend class="fl">Proposal document</legend>${[['one','One Word file'],...(docs.volumes.length?[['volumes',`One file per volume (${docs.volumes.length})`]]:[]),['none','Leave it out']].map(([k,l])=>`<label class="tgl"><input type="radio" name="pkmode" data-pkmode="${k}" ${docs.mode===k?'checked':''}><span>${esc(l)}</span></label>`).join('')}</fieldset>
      <h4 class="pkl">In the ZIP</h4><ul class="ul2">${docs.mode==='none'?'':`<li><span class="li-t">${docs.mode==='one'?'Proposal, all sections':docs.volumes.map(v=>esc(v.title)).join(', ')+', and a cover letter file'}</span></li>`}${inn.map(x=>`<li><span class="li-t">${esc(x.name)}: ${plural(x.files.length,'file')}</span></li>`).join('')}<li><span class="li-t">A contents list</span></li></ul>
      ${out.length?`<h4 class="pkl">Not in the ZIP</h4><ul class="ul2">${out.map(x=>`<li><span class="li-t">${esc(x.name)}</span><span class="muted" style="font-size:12px">${esc(x.label)}</span></li>`).join('')}</ul>`:''}
      <div class="factions" style="margin-top:10px"><button class="btn ${d.readiness.ready?'':'primary'}" data-ppack="0">${ic('doc')}Working package (.zip)</button><button class="btn ${d.readiness.ready?'primary':''}" data-ppack="1" ${d.readiness.ready?'':'disabled'}>Final package (.zip)</button></div>
      <p class="muted" style="font-size:12px">Your files go in exactly as uploaded and are never sent to an AI service. ConstructBid doesn't fill in, sign or submit forms.</p></section></div>`;
}
function exportTab(d,dr){
  const r=d.readiness; const id=S.viewArg;
  return `<div class="cgrid"><section class="card fcard"><div class="sect"><h2>Export</h2><span class="tag ${r.ready?'good':'warn'}">${r.ready?'Final files unlocked':'Working draft'}</span></div>
      <p style="font-size:13.5px;margin-top:0">${r.ready?'The proposal text is finished, so the final files are unlocked. They have no markers, draft labels or ConstructBid notes.'+(d.pack.stages.find(x=>x.id==='ready').done?'':' The submission itself isn\'t complete yet: '+esc(d.pack.stages.find(x=>x.id==='ready').text)):`A working draft can be downloaded at any time. It is labeled “Working draft, not for submission” on every page and lists the ${plural(r.blocking,'item')} still open.`}</p>
      <div class="factions"><button class="btn ${r.ready?'':'primary'}" data-pexport="docx">${ic('doc')}Working draft (.docx)</button><button class="btn" data-pexport="print">Print or save draft as PDF</button></div>
      <div class="factions" style="margin-top:8px"><button class="btn ${r.ready?'primary':''}" data-pexport="docx-final" ${r.ready?'':'disabled'}>${ic('doc')}Final (.docx)</button><button class="btn" data-pexport="print-final" ${r.ready?'':'disabled'}>Final as PDF</button>${r.ready?'':`<button class="linkbtn" data-ptab="review">See what's left</button>`}</div>
      <p style="font-size:13px;margin:12px 0 4px">${esc(d.format.text)}</p>
      <p class="muted" style="font-size:12.5px;margin:0">About ${plural(d.format.estimate.total,'page')} at ${esc(d.format.estimate.basis)}${d.format.estimate.limit?`. Limit: ${d.format.estimate.limit.pages} pages${d.format.estimate.limit.scope==='all'?'':` for the ${esc(d.format.estimate.limit.scope.replace('_',' '))} volume (now about ${d.format.estimate.limit.estimate})`}`:''}. Estimate only.</p>
      ${d.format.spec.stated.font?`<div class="note" style="margin-top:10px;font-size:13px"><b>For a PDF you'll submit:</b> open the Word file in Microsoft Word and choose Save as PDF. Printing from a browser can swap ${esc(d.format.spec.font)} for a lookalike without telling you.</div>`:''}
      <div class="sect" style="margin-top:16px"><h2>Check a finished file</h2></div><p class="muted" style="font-size:12.5px;margin-top:0">See which fonts, sizes and page count a PDF or Word file really has. The file isn't kept.</p>
      <label class="btn pkup">${ic('doc')}Choose a PDF or Word file<input type="file" data-pchkfile accept=".pdf,.docx"></label>
      ${P.fchk&&P.fchk.id===id?`<div class="fchk" id="fchk"><b>${esc(P.fchk.name)}</b>${P.fchk.pages?` <span class="muted">${plural(P.fchk.pages,'page')}</span>`:''}<ul class="ul2">${P.fchk.results.map(x=>`<li><span class="tag ${x.ok?'good':x.ok===false?'warn':''}">${x.ok?'OK':x.ok===false?'Check':'Note'}</span><span class="li-t">${esc(x.text)}</span></li>`).join('')}</ul>${(P.fchk.manual||[]).length?`<p style="margin:8px 0 2px;font-size:13px"><b>Check these yourself</b></p><ul class="ul2">${P.fchk.manual.map(m=>`<li><span class="li-t">${esc(m)}</span></li>`).join('')}</ul>`:''}</div>`:''}
      <div class="sect" style="margin-top:16px"><h2>Status</h2></div><div class="seg">${['draft','ready'].map(s=>`<button class="${dr.status===s?'on':''}" data-pstatus="${s}" ${d.status==='submitted'||(s==='ready'&&!r.ready)?'disabled':''}>${PSTAT[s][0]}</button>`).join('')}</div>
      ${d.status==='submitted'?'<p class="muted" style="font-size:12.5px">Submitted. The readiness list is kept as a record of what was still open in ConstructBid; it does not change what you submitted.</p>':''}</section>
    <div class="stack2"><form class="card fcard" id="psubForm"><div class="sect"><h2>Record your submission</h2></div>${d.status!=='submitted'&&d.pack.rows.some(x=>!x.settled)?`<div class="banner">${ic('alert')}<span>${plural(d.pack.rows.filter(x=>!x.settled).length,'document')} still open on the Package step.</span></div>`:''}
        <p class="muted" style="font-size:12.5px;margin-top:0">For your records, whenever and however you submitted. You can record it even if items here are still open.</p>
        ${field('Date you submitted',`<input name="at" type="date" max="${todayET()}" value="${esc(d.submitted_at||'')}" required>`)}${field('How',`<input name="method" value="${esc(d.submission_method||((d.req.items.find(i=>i.cat==='submission'&&i.source!=='missing')||{}).text||'').replace(/\.$/,''))}" placeholder="Email to the contracting officer">`)}${field('Confirmation or note',`<input name="ref" value="${esc(d.submission_ref||'')}" placeholder="Confirmation email received">`)}
        <div class="factions"><button class="btn ${d.status==='submitted'?'':'primary'}">${d.status==='submitted'?'Update record':'Record submission'}</button></div></form>
      <section class="card fcard" id="pversCard"><div class="sect"><h2>Earlier versions</h2><button class="btn sm" data-pvers>Show</button></div>${P.pvers&&P.pvers.id===id?(P.pvers.list.length?P.pvers.list.map(v=>`<div class="docrow"><div style="flex:1">Version ${v.version} · ${esc(new Date(v.saved_at).toLocaleString())}<div class="muted" style="font-size:12px">${v.words} words${v.note?' · '+esc(v.note):''}</div></div><button class="btn sm" data-prestore="${esc(v.id)}">Restore</button></div>`).join(''):'<p class="muted" style="font-size:13px;margin:0">No earlier versions yet.</p>'):'<p class="muted" style="font-size:13px;margin:0">Every save that changes your text keeps the previous version (up to 50).</p>'}</section></div></div>`;
}
function viewProposal(){
  const id=S.viewArg; const d=PD();
  if(!d){ if(!P['pl_'+id]){ P['pl_'+id]=1; loadProp(id).finally(()=>{ P['pl_'+id]=0; }); } return `<div class="top"><div><h1>Proposal</h1></div></div>`+(P.prop_err?`<div class="banner">${ic('alert')}${esc(P.prop_err)}</div>`:pageLoading()); }
  const dr=P.pdraft&&P.pdraft.id===id?P.pdraft:null; if(!dr){ loadProp(id); return pageLoading(); }
  const rv=d.requirements; const tab=P.ptab||'req'; const r=d.readiness;
  const op=d.pack.rows.filter(x=>!x.settled).length;
  const steps=[['req','1','Requirements','Needs'],['work','2','Write','Write'],['pack','3',op?`Package (${op})`:'Package','Package'],['review','4',r.ready?'Checked':`Readiness (${r.blocking})`,r.ready?'Checked':`Check (${r.blocking})`],['export','5','Export','Export']];
  const subSt=d.status==='submitted'?`<span class="tag brand">Submitted ${esc(fmtD(d.submitted_at))}</span>${r.blocking?`<span class="muted">${plural(r.blocking,'item')} were still open in ConstructBid</span>`:''}`:`<span class="tag ${PSTAT[d.status][1]}">${PSTAT[d.status][0]}</span>`;
  const dl=rv.deadline.days_left; const ttl=dr.title.replace(/^(Proposal|Quote|Bid): /,'');
  const head=`<div class="top ptop"><div style="min-width:0;flex:1"><div class="crumbs"><button class="linkbtn" data-go="props">← Proposals</button><span class="muted">${esc((KINDW[d.kind]||'proposal').replace(/^./,c=>c.toUpperCase()))}</span>${subSt}</div>
      <h1 class="ptitle ${P.ptOpen?'':'clampt'}" id="ptitle">${esc(ttl)}</h1>${ttl.length>(innerWidth<600?44:90)?`<button class="linkbtn ptmore" data-ptmore aria-expanded="${!!P.ptOpen}">${P.ptOpen?'Show less':'Show full title'}</button>`:''}<div class="sub">${(d.readiness||{}).due_controls?`<b>Due ${esc(d.readiness.due_controls.value)}</b>, per ${esc(d.readiness.due_controls.label)}, which you said controls. Your record still shows ${esc(fmtD(d.opportunity.due_date))}`:rv.deadline.due||d.opportunity.due_date?`Due ${esc(fmtD(d.opportunity.due_date))}${dl!=null?(dl<0?' (passed)':dl===0?' (today)':` (${plural(dl,'day')} left)`):''}`:'No deadline listed'}${rv.sol_number?' · '+esc(rv.sol_number):''} · <button class="linkbtn" data-open="${d.opportunity.id}">Contract details</button></div></div>
    <div class="acts psv"><span class="muted" id="psaveState" style="font-size:12.5px">${dr.dirty?'Unsaved changes':'Saved '+fmtD(d.updated_at)}</span><button class="btn primary" data-psave ${P.psaving?'disabled':''}>Save</button></div></div>
    ${P.prestored&&P.prestored.id===id?`<div class="banner info">${ic('hist')}<span>${P.prestored.same?`<b>Your unsaved text was brought back</b> from this browser (${esc(new Date(P.prestored.at).toLocaleString('en-US',{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'}))}). Save to keep it.`:`<b>This browser has older unsaved text</b> from ${esc(new Date(P.prestored.at).toLocaleString('en-US',{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'}))}. The proposal was saved from somewhere else since then, so it was not mixed in.`} ${P.prestored.same?'':'<button class="linkbtn" data-pbkdl>Download it</button> '}<button class="linkbtn" data-pbkdrop>${P.prestored.same?'Discard it':'Dismiss'}</button></span></div>`:''}
    ${P.pconflict?`<div class="banner">${ic('alert')}This proposal was saved in another window. Your text is still here. <button class="linkbtn" data-preload>Load the latest version</button> (copy anything you need first).</div>`:''}
    ${(d.open_changes||[]).length&&tab!=='req'?`<div class="banner">${ic('alert')}<span><b>${plural(d.open_changes.length,'solicitation change')} to check:</b> ${esc([...new Set(d.open_changes.map(c=>c.label.toLowerCase()))].slice(0,4).join(', '))}. ${d.status==='submitted'?'Your submitted record is unchanged.':'Final files are locked until you do.'} <button class="linkbtn" data-pgo='{"tab":"changes"}'>See what changed</button></span></div>`:''}
    <nav class="steps" aria-label="Proposal steps">${steps.map(([k,n,l,sm])=>`<button class="step ${tab===k?'on':''}" data-ptab="${k}" ${tab===k?'aria-current="step"':''}><span class="sn">${n}</span><span class="sl"><span class="lgw">${l}</span><span class="smw" aria-hidden="true">${sm}</span></span></button>`).join('')}</nav>`;
  const body=tab==='req'?changesPanel(d)+reqTab(d,dr):tab==='work'?workTab(d,dr):tab==='review'?readyTab(d,dr):tab==='pack'?packTab(d,dr):exportTab(d,dr);
  return head+body;
}

/* ---------- notifications ---------- */
const NK={new_match:'New match',deadline:'Deadline',questions:'Questions',site_visit:'Site visit',amendment:'Amendment',deadline_moved:'Deadline changed',cancelled:'Cancelled',changed:'Updated',doc_expiry:'Document',task_due:'Task'};
const nbody=t=>{ const L=String(t||'').split('\n').filter(Boolean); let h='',ul=[]; const fl=()=>{ if(ul.length){ h+=`<ul class="ul2 nul">${ul.map(l=>`<li><span class="li-t">${esc(l)}</span></li>`).join('')}</ul>`; ul=[]; } };
  L.forEach(l=>{ if(l.startsWith('- ')) ul.push(l.slice(2)); else { fl(); h+=`<p style="margin:4px 0 0;font-size:13.5px">${esc(l)}</p>`; } }); fl(); return h; };
const ntitle=x=>{ const c=(x.detail||{}).contract; if(!c||!x.opportunity_id) return x.title; const i=x.title.indexOf(': '); return i>0&&x.kind!=='task_due'?x.title.slice(0,i):x.title; };
const ndetail=x=>{ const d=x.detail||{}; return `${d.next?`<p class="ndo"><b>Do next:</b> ${esc(d.next)}</p>`:''}${d.why||d.when?`<p class="nct">${[d.when?'By '+esc(d.when):'',esc(d.why||'')].filter(Boolean).join('. ')}</p>`:''}`; };
const nctx=x=>{ const c=(x.detail||{}).contract; return c?`<div class="nct">${esc(c)}</div>`:''; };
const nfilter=(L,k)=>L.filter(x=>k==='unread'?!x.read&&!x.superseded:k==='all'||NIN[k].includes(x.kind));
const NTABS=[['all','All'],['unread','Unread'],['dates','Dates'],['changes','Changes']];
const NIN={dates:['deadline','questions','site_visit','task_due','doc_expiry'],changes:['amendment','deadline_moved','cancelled','changed']};
function viewNotifs(){
  if(!P.nprefs&&!P.nprefs_err) pageLoad('nprefs',()=>api('/api/notification-prefs'));
  const n=S.notif; const head=`<div class="top"><div><h1>Notifications</h1><div class="sub">Deadlines, site visits, question dates and changes to the contracts you pursue or save, plus expiring documents.</div></div><div class="acts"><button class="btn" data-nrefresh>${ic('refresh')}Check now</button><button class="btn" data-nreadall>Mark all read</button><button class="btn" data-go="settings">Alert settings</button></div></div>`;
  if(!n) return head+pageLoading();
  const del=x=>({suppressed:'Email paused: shown here only',captured:'Email captured for review, not sent',sent:'Emailed',failed:'Email failed',skipped:'In app only',pending:'Email pending'}[x.delivery]||'');
  return head+`<div class="note" style="margin-bottom:12px">${P.nprefs&&P.nprefs.email_mode==='on'?'Email delivery is on.':'Email delivery is paused: notifications appear only here until it starts.'}</div>`
    +(n.items.length?`<div class="tabs" role="tablist">${NTABS.map(([k,l])=>`<button class="tab ${(P.ntab||'all')===k?'on':''}" role="tab" aria-selected="${(P.ntab||'all')===k}" data-ntab="${k}">${l}<span class="c">${nfilter(n.items,k).length}</span></button>`).join('')}</div><div class="rows">${nfilter(n.items,P.ntab||'all').map(x=>`<div class="row ${x.read||x.superseded?'':'unread'} ${x.superseded?'old':''}"><div class="nrow"><div style="min-width:0"><span class="tag ${x.superseded?'':['deadline_moved','cancelled','amendment'].includes(x.kind)?'warn':['deadline','task_due'].includes(x.kind)?'urgent':''}">${esc(NK[x.kind]||x.kind)}</span> ${x.read||x.superseded?'':'<span class="ndot" aria-label="Unread"></span>'}<b class="nt">${esc(ntitle(x))}</b>${x.superseded?` <span class="muted" style="font-size:12.5px">· out of date: ${esc({submitted:'you submitted this bid',won:'result recorded (won)',lost:'result recorded (lost)',passed:'you passed on this'}[x.opportunity_status]||'')}</span>`:''}${nctx(x)}${nbody(x.body)}${x.superseded?'':ndetail(x)}<div class="muted" style="font-size:12px;margin-top:4px">${esc(new Date(x.created_at+'Z').toLocaleString('en-US',{timeZone:'America/New_York',month:'short',day:'numeric',hour:'numeric',minute:'2-digit'}))} ET · ${esc(del(x))}</div></div>
      <div class="nacts">${x.opportunity_id?`<button class="btn sm" data-nopen="${esc(x.opportunity_id)}" data-nid="${esc(x.id)}">Open</button>`:`<button class="btn sm" data-nlib="${esc(x.id)}">Library</button>`}${x.read||x.superseded?'':`<button class="btn sm quiet" data-nread="${esc(x.id)}">Mark read</button>`}<button class="btn sm quiet" data-nemail="${esc(x.id)}">Email preview</button></div></div></div>`).join('')}</div>`
      :`<div class="empty"><h3>Nothing yet</h3><p style="margin:0">Pursue or save contracts and you'll see their deadlines and changes here. The first check shows upcoming dates here but sends no email, so you won't get a backlog.</p></div>`)
    +(P.nprev?`<div class="modal" role="dialog" aria-label="Email preview"><div class="modalbox"><div class="sect"><h2>${esc(P.nprev.subject)}</h2><button class="btn sm" data-nprevclose>Close</button></div><p class="muted" style="font-size:12.5px">Delivery: ${esc(P.nprev.delivery)}${P.nprev.note?' ('+esc(P.nprev.note)+')':''}. Link: ${esc(P.nprev.url)}</p><iframe title="Email" sandbox="" style="width:100%;height:60vh;border:1px solid var(--line);border-radius:8px" srcdoc="${esc(P.nprev.html)}"></iframe></div></div>`:'');
}
const _vs=window.viewSettings;
window.viewSettings=function(){
  let h=_vs(); if(!P.nprefs&&!P.nprefs_err) pageLoad('nprefs',()=>api('/api/notification-prefs'));
  if(!P.pubcfg&&!P.pubcfg_err) pageLoad('pubcfg',()=>api('/api/public-config'));
  const sup=P.pubcfg&&P.pubcfg.support_email;
  const acct=`<section class="card fcard" style="margin-top:16px"><div class="sect"><h2>Your data and account</h2></div>
    <div class="factions" style="flex-wrap:wrap"><button class="btn" data-acctexport>${ic('doc')}Download all my data (JSON)</button>${sup?`<a class="btn" href="mailto:${esc(sup)}">Contact support</a>`:''}<button class="btn quiet" data-acctdel style="color:var(--urgent)">Request account deletion</button></div>
    <p class="muted" style="font-size:12.5px;margin:8px 0 0">${sup?'Support: '+esc(sup)+'. ':'Support contact appears here once it is set up. '}Billing history, payment method and cancellation are in the billing portal on the Company page. Deletion is never automatic: a person confirms with you first.</p>
    ${P.delOpen?`<form id="acctDelForm" style="margin-top:10px">${field('Type DELETE to confirm',`<input name="confirm" autocomplete="off">`)}${field('Reason (optional)',`<input name="reason">`)}<div class="factions"><button class="btn primary">Send request</button><button type="button" class="btn" data-acctdel>Cancel</button></div></form>`:''}</section>`;
  h=h+acct;
  const np=P.nprefs; if(!np) return h;
  const p=np.prefs; const t=(k,l,d)=>`<label class="tgl"><input type="checkbox" data-npref="${k}" ${p[k]?'checked':''}><span><b>${l}</b>${d?`<br><span class="muted" style="font-size:12.5px">${d}</span>`:''}</span></label>`;
  const card=`<section class="card fcard" style="margin-top:16px"><div class="sect"><h2>Deadline and change alerts</h2></div>
    ${np.email_mode!=='on'?`<div class="banner" style="margin:0 0 10px">${ic('alert')}Email delivery is paused. These alerts appear on the Notifications page now and by email once delivery starts.</div>`:''}
    ${t('deadline','Bid deadlines','For contracts you pursue or save.')}<div class="fld"><span class="fl">Remind me</span><div class="checks">${np.allowed_days.map(dd=>`<label class="tgl"><input type="checkbox" data-nday="${dd}" ${p.deadline_days.includes(dd)?'checked':''}> ${dd} day${dd>1?'s':''} before</label>`).join('')}</div></div>
    ${t('questions','Questions deadlines','From the notice text, up to a week ahead.')}${t('site_visit','Site visits','Mandatory ones are marked.')}${t('amendment','Amendments')}${t('deadline_moved','Deadline extended or moved earlier')}${t('cancelled','Cancelled solicitations')}${t('changed','Other changes to pursued or saved contracts')}${t('new_strong','New strong matches')}${t('doc_expiry','Expiring documents','Insurance, bonding letters, licenses and certifications with an expiry date.')}${t('email','Also send these by email','Once email delivery starts. Passed and not-a-fit contracts never get reminders.')}
    <span class="muted fmsg" id="npMsg"></span></section>`;
  return h+card;
};

/* ---------- field reports ---------- */
const FRS=[['work','Work performed'],['crew','Crew, attendance and subcontractors'],['issues','Delays, issues and disputes'],['safety','Safety'],['weather','Weather'],['tomorrow','Plan for tomorrow']];
function frForm(){ if(!P.frf){ try{ P.frf=JSON.parse(localStorage.getItem('cb_frdraft')||'null'); }catch{} if(!P.frf) P.frf={project_id:'',project_name:'',date:todayET(),notes:''}; } return P.frf; }
function saveFrForm(){ try{ localStorage.setItem('cb_frdraft',JSON.stringify(P.frf)); }catch{} }
window.viewField=function(){
  if(!P.frp&&!P.frp_err) pageLoad('frp',()=>api('/api/field-projects'));
  const qs=new URLSearchParams(); if(P.frq) qs.set('q',P.frq); if(P.frpf) qs.set('project',P.frpf); if(P.frst) qs.set('status',P.frst);
  const key='frl_'+qs.toString(); if(!P[key]&&!P[key+'_err']) pageLoad(key,()=>api('/api/field-reports?'+qs.toString()));
  const f=frForm(); const projects=P.frp||[]; const list=P[key];
  const cur=P.frcur;
  const head=`<div class="top"><div><h1>Field Reports</h1><div class="sub">Daily reports from your own notes, saved by project and date. Nothing is added that isn't in your notes; if you don't mention safety, the report says it wasn't reported.</div></div></div>`;
  const form=`<form class="card fcard" id="frNew"><div class="sect"><h2>New report</h2></div>
    <div class="igrid">${field('Project',`<select class="sel" name="project_id" data-frp style="width:100%"><option value="">New project…</option>${projects.map(p=>`<option value="${esc(p.id)}" ${f.project_id===p.id?'selected':''}>${esc(p.name)}</option>`).join('')}</select>`)}
    ${f.project_id?'':field('New project name',`<input name="project_name" value="${esc(f.project_name)}" placeholder="Bldg 4 HVAC replacement, Fort Belvoir" data-frin="project_name">`)}
    ${field('Report date',`<input name="date" type="date" max="${todayET()}" value="${esc(f.date)}" data-frin="date">`)}</div>
    ${field('Your notes',`<textarea name="notes" rows="8" data-frin="notes" placeholder="Crew of 6 on site 7 to 3:30. Removed old air handler on roof. Crane delayed 2 hours by wind. Tomorrow set new unit.">${esc(f.notes)}</textarea>`,'Type, or use your phone\'s keyboard microphone to dictate. Your notes are kept with the report exactly as written. Your unsaved notes stay on this device.')}
    <div class="factions"><button class="btn primary" data-frmode="structure">Sort my notes into a report</button><button class="btn" data-frmode="template" type="button">Start from a blank template</button></div><span class="muted fmsg" id="frMsg"></span></form>`;
  const ed=cur?`<section class="card fcard" id="frEd"><div class="sect"><h2>${esc(cur.project_name)}, ${esc(fmtD(cur.report_date))}</h2><span class="tag ${cur.status==='final'?'good':'warn'}">${cur.status==='final'?'Final':'Draft'}</span></div>
    <p class="muted" style="font-size:12.5px;margin-top:0">${esc(cur.source||'')}${cur.revisions?` · ${plural(cur.revisions,'earlier version')} kept`:''}</p>
    ${cur.sections.map((s,i)=>`<label class="fld"><span class="fl">${esc(s.title)}${s.key==='safety'&&!s.from_notes?' <span class="tag warn">Not in your notes</span>':''}</span><textarea rows="${Math.max(2,Math.min(8,Math.ceil((s.text||'').length/90)))}" data-frsec="${i}">${esc(s.text||'')}</textarea></label>`).join('')}
    <details class="ntext"><summary>Original notes (never changed)</summary><pre class="report" style="white-space:pre-wrap">${esc(cur.notes||'(blank template)')}</pre></details>
    <div class="factions" style="flex-wrap:wrap"><button class="btn primary" data-frsave="draft">Save draft</button>${cur.status!=='final'?`<button class="btn" data-frsave="final">Mark final</button>`:`<button class="btn" data-frsave="draft">Reopen as draft</button>`}<button class="btn" data-frexp="docx">${ic('doc')}Word</button><button class="btn" data-frexp="txt">Text</button><button class="btn" data-frcopy2>Copy</button><button class="btn quiet" data-frclose>Close</button><button class="btn quiet" data-frdel style="color:var(--urgent)">Delete</button></div><span class="muted fmsg" id="frEdMsg"></span></section>`:'';
  const hist=`<section class="card fcard"><div class="sect"><h2>Report history</h2></div>
    <div class="tools" style="margin:0 0 8px"><input class="inp" data-frq data-keepfocus="frq" placeholder="Search notes and reports" value="${esc(P.frq||'')}" aria-label="Search reports"><select class="sel" data-frpf aria-label="Project"><option value="">All projects</option>${projects.map(p=>`<option value="${esc(p.id)}" ${P.frpf===p.id?'selected':''}>${esc(p.name)}</option>`).join('')}</select><select class="sel" data-frst aria-label="Status"><option value="">Any status</option><option value="draft" ${P.frst==='draft'?'selected':''}>Drafts</option><option value="final" ${P.frst==='final'?'selected':''}>Final</option></select></div>
    ${!list?pageLoading():list.length?list.map(r=>`<button class="docrow pickrow" data-fropen="${esc(r.id)}"><div style="flex:1;text-align:left"><b>${esc(r.project_name)}</b> <span class="tag ${r.status==='final'?'good':'warn'}">${r.status==='final'?'Final':'Draft'}</span><div class="muted" style="font-size:12.5px">${esc(fmtD(r.report_date))} · ${esc(clip(r.preview,90))}</div></div></button>`).join(''):`<p class="muted" style="font-size:13px;margin:0">${P.frq||P.frpf||P.frst?'No reports match.':'No saved reports yet.'}</p>`}</section>`;
  return head+`<div class="grid2 fr">${cur?ed:form}${hist}</div>`;
};
async function frOpen(id){ try{ P.frcur=await api('/api/field-reports/'+id); render(); window.scrollTo(0,0); }catch(e){ toast(e.message); } }
function frRefreshLists(){ Object.keys(P).filter(k=>k.startsWith('frl_')).forEach(k=>{ delete P[k]; delete P[k+'_err']; }); }

/* ---------- library: past performance tab and search ---------- */
const PPF=[['project_name','Project name',1],['customer','Customer or agency'],['location','Location'],['contract_number','Contract number'],['contract_value','Contract value'],['start_date','Start (YYYY-MM)'],['end_date','End (YYYY-MM)'],['scope','Scope of the contract',2],['work_performed','Work your company performed',2],['outcome','Outcome (only what is true)',2],['reference_name','Reference name'],['reference_contact','Reference phone or email']];
const _vl=window.viewLibrary;
window.viewLibrary=function(){
  const used=`<p class="muted" style="font-size:12.5px;margin:-4px 0 10px">Where this is used: a proposal only includes Library entries and past performance you insert yourself. The capability statement uses your company overview, capabilities and past performance records not marked confidential. Uploaded documents are never sent to an AI service.</p>`;
  if(P.libTab!=='pp'){ const h=_vl(); return h.replace('<div class="tabs">',used+`<div class="tools" style="margin:0 0 10px"><input class="inp" data-libq data-keepfocus="libq" placeholder="Search your Library" value="${esc(P.libQ||'')}" aria-label="Search the Library"></div><div class="tabs">`).replace(/(<button class="tab [^"]*" data-libtab="docs">[\s\S]*?<\/button>)/,`$1<button class="tab" data-libtab="pp">Past performance <span class="c">${P.pps?P.pps.length:''}</span></button>`); }
  if(!P.pps&&!P.pps_err) pageLoad('pps',()=>api('/api/past-performance'));
  const head=`<div class="top"><div><h1>Library</h1><div class="sub">Reusable proposal writing, past performance and the documents agencies keep asking for.</div></div><div class="acts"><button class="btn primary" data-ppnew>${ic('plus')}New record</button></div></div>
    ${used}<div class="tabs"><button class="tab" data-libtab="snips">Proposal content</button><button class="tab" data-libtab="docs">Documents</button><button class="tab on" data-libtab="pp">Past performance <span class="c">${P.pps?P.pps.length:''}</span></button></div>`;
  if(!P.pps) return head+pageErr('pps')+pageLoading();
  const e=P.ppEdit;
  const form=e?`<form class="card fcard" id="ppForm" style="margin-bottom:16px"><div class="sect"><h2>${e.id?'Edit record':'New past performance record'}</h2></div><div class="igrid">${PPF.filter(f=>f[2]!==2).map(([k,l,r])=>field(l,`<input name="${k}" ${r?'required':''} value="${esc(k==='contract_value'&&e[k]?Math.round(e[k]).toLocaleString():(e[k]||''))}" ${k==='contract_value'?'inputmode="numeric"':''}>`)).join('')}</div>
    ${PPF.filter(f=>f[2]===2).map(([k,l])=>field(l,`<textarea name="${k}" rows="3">${esc(e[k]||'')}</textarea>`)).join('')}
    <label class="tgl"><input type="checkbox" name="confidential" ${e.confidential?'checked':''}><span><b>Confidential</b><br><span class="muted" style="font-size:12.5px">Shown as confidential when inserting, and left out of the capability statement.</span></span></label>
    <div class="factions"><button class="btn primary">Save</button><button type="button" class="btn" data-ppcancel>Cancel</button></div></form>`:'';
  const q=(P.libQ||'').toLowerCase(); const list=P.pps.filter(p=>!q||JSON.stringify(p).toLowerCase().includes(q));
  return head+form+(list.length?`<div class="rows">${list.map(p=>`<div class="row snip"><div style="display:flex;justify-content:space-between;gap:12px"><div style="min-width:0"><b>${esc(p.project_name)}</b>${p.confidential?' <span class="tag warn">Confidential</span>':''}<div class="muted" style="font-size:12.5px">${esc([p.customer,p.location,[p.start_date,p.end_date].filter(Boolean).join(' to '),p.contract_value?moneyL(p.contract_value):''].filter(Boolean).join(' · '))}</div><p class="clamp">${esc(p.work_performed||p.scope||'')}</p></div>
    <div style="display:flex;gap:6px;flex:0 0 auto"><button class="btn sm" data-ppedit="${esc(p.id)}">Edit</button><button class="btn sm quiet" data-ppdel="${esc(p.id)}">Delete</button></div></div></div>`).join('')}</div><p class="muted" style="font-size:12px">To use a record, open a proposal and choose Insert in its past performance section. Nothing is added to a proposal unless you choose it.</p>`
    :e?'':`<div class="empty"><h3>No past performance yet</h3><p style="margin:0 0 12px">Add projects you completed: customer, scope, the work you did and the outcome. Only real projects.</p><button class="btn primary" data-ppnew>New record</button></div>`);
};

window.V3VIEWS={props:viewProposals, proposal:viewProposal, notif:viewNotifs};

/* ---------- events ---------- */
document.addEventListener('click', async e=>{
  const t=e.target.closest('button,a'); if(!t) return; const d=t.dataset;
  if(d.propstart){ startProposal(d.propstart); return; }
  if(d.propopen){ const cached=(P.prop||{})[d.propopen]; if(cached&&!(P.pdraft&&P.pdraft.id===d.propopen&&P.pdraft.dirty)) loadProp(d.propopen); closePanel(true); if(d.propsec){ P.psec=d.propsec; P.ptab='work'; } go('proposal/'+d.propopen); return; }
  if(d.ptab){ if(P.pdraft&&P.pdraft.dirty&&['review','export','pack'].includes(d.ptab)) await saveProp(true); P.ptab=d.ptab; render(); if(!('pversgo' in d)) window.scrollTo({top:0}); else { try{ P.pvers={id:S.viewArg,list:await api(`/api/proposals/${S.viewArg}/versions`)}; render(); document.getElementById('pversCard')?.scrollIntoView({block:'center'}); }catch{} } return; }
  if(d.psec!==undefined){ P.psec=d.psec; P.pcand=null; P.pchk=null; if(d.ptabgo) P.ptab=d.ptabgo; render(); return; }
  if('psave' in d){ saveProp(); return; }
  if('preload' in d){ P.pconflict=false; P.pdraft=null; loadProp(S.viewArg); return; }
  if(d.pmove!==undefined){ const a=P.pdraft.sections; const i=+d.pmove, j=i+(+d.dir); if(j<0||j>=a.length) return; [a[i],a[j]]=[a[j],a[i]]; dirty(); render(); return; }
  if(d.pstatus){ const prev=P.pdraft.status; P.pdraft.status=d.pstatus; const ok=await saveProp(true,{status:d.pstatus}); if(!ok) P.pdraft.status=prev; render(); return; }
  if(d.pdraft){ const dr=P.pdraft; const s=dr.sections.find(x=>x.key===P.psec); if(!s) return; t.disabled=true;
    try{ const r=await api(`/api/proposals/${dr.id}/suggest`,{method:'POST',body:JSON.stringify({key:s.key,title:s.title,mode:d.pdraft==='improve'?'improve':'draft',text:d.pdraft==='improve'?s.body:undefined,use_ai:d.pdraft==='ai',answers:dr.answers})});
      P.pcand={...r,key:s.key,title:s.title,empty:!(s.body||'').trim()}; P.pchk=null; render(); const c=document.getElementById('pcand'); if(c) c.scrollIntoView({block:'nearest'}); }
    catch(err){ toast(err.message); t.disabled=false; } return; }
  if(d.pcand){ const c=P.pcand; const s=P.pdraft.sections.find(x=>x.key===c.key); if(!s){ P.pcand=null; render(); return; }
    if(d.pcand==='discard'){ P.pcand=null; render(); return; }
    if(d.pcand==='replace'&&!confirm('Replace the text in this section? Your current text is kept as an earlier version when you save.')) return;
    s.body=d.pcand==='append'?(s.body||'').trimEnd()+'\n\n'+c.text:c.text;
    s.status=c.source==='deterministic'&&d.pcand!=='append'&&!s._edited?'suggested':'generated'; if(c.source!=='deterministic') s.gen_source='ai';
    s.suggested_hash=d.pcand==='append'?'':c.suggested_hash; s.reviewed=false; P.pcand=null; dirty(); await saveProp(true); toast('Added. Read it, fill the highlighted items, then mark the section reviewed.'); return; }
  if(d.mk!==undefined){ const s=P.pdraft.sections.find(x=>x.key===P.psec); if(!s) return; let i=-1; const want=+d.mk;
    s.body=String(s.body||'').replace(/\[\[(ADD|CONFIRM):\s*([^\]]+?)\]\]/g,(all,k,v)=>{ i++; if(i!==want) return all;
      if(d.mka==='keep') return v.replace(/\s*\(unsupported [^)]*\)\s*$/,''); return ''; });
    if(d.mka==='drop') s.body=s.body.replace(/^[ \t]*[-*•][ \t]*[^\n:]{3,60}:[ \t]*$\n?/gm,'');   /* a label with nothing after it goes too */
    s.body=s.body.replace(/[ \t]+\n/g,'\n').replace(/\n{3,}/g,'\n\n').replace(/ {2,}/g,' ').trim(); s.reviewed=false; dirty(); render(); return; }
  if('pcheck' in d){ const s=P.pdraft.sections.find(x=>x.key===P.psec); if(!s) return; try{ const r=await api(`/api/proposals/${S.viewArg}/check`,{method:'POST',body:JSON.stringify({text:s.body||''})}); P.pchk={key:s.key,...r}; render(); }catch(err){ toast(err.message); } return; }
  if(d.pgo){ let g; try{ g=JSON.parse(d.pgo); }catch{ return; } if(P.pdraft&&P.pdraft.dirty&&g.tab==='pack') await saveProp(true); if(g.opp_docs){ const oid=(PD()||{}).opportunity_id; if(oid){ openOpp(oid); setTimeout(()=>jumpPsec('docs'),500); } return; } if(g.tab==='changes'){ g.tab='req'; g.chg=1; } P.ptab=g.tab; if(g.section) P.psec=g.section; render(); setTimeout(()=>{ const el=(g.chg?document.getElementById(g.field?'chg_'+g.field:'chgBox'):null)||document.getElementById(g.field==='price_lines'?'qf_price_lines':g.field?('qf_'+g.field):'')||document.getElementById('rq_'+(g.field||''))||(g.tab==='work'?document.getElementById('pedit'):null); if(el){ const qd=el.closest('details'); if(qd) qd.open=true; const qw=el.closest('[data-when]'); if(qw) qw.hidden=false; el.scrollIntoView({block:'center'}); const f=el.querySelector&&el.querySelector('input,textarea,select'); (f||el).focus&&(f||el).focus({preventScroll:true}); el.classList&&el.classList.add('flash'); setTimeout(()=>el.classList&&el.classList.remove('flash'),1600); } },60); return; }
  if(d.ppriorall){ const pr=(P.prop[S.viewArg]||{}).prior||{}; d.ppriorall.split(' ').forEach(k=>{ if(pr[k]&&!String(P.pdraft.answers[k]||'').trim()) P.pdraft.answers[k]=pr[k].value; }); dirty(); render(); toast('Brought in. Read each one: is it true for this job?'); return; }
  if(d.pprior){ e.preventDefault(); const pr=((P.prop[S.viewArg]||{}).prior||{})[d.pprior]; if(pr&&P.pdraft){ P.pdraft.answers[d.pprior]=pr.value; dirty(); render(); const el=document.querySelector(`#qf_${d.pprior} [data-pans]`); if(el) el.focus(); } return; }
  if('pbkdrop' in d){ const id=P.prestored.id, same=P.prestored.same; dropBackup(id); P.prestored=null; if(same&&P.pdraft) P.pdraft.dirty=false; if(same) await loadProp(id); else render(); return; }
  if('pbkdl' in d){ const b=P.prestored.d; const t=b.sections.map(s=>'## '+s.title+'\n\n'+(s.body||'')).join('\n\n')+'\n\n## Answers\n\n'+Object.entries(b.answers||{}).map(([k,z])=>k+': '+z).join('\n'); const a=document.createElement('a'); a.href=URL.createObjectURL(new Blob([t],{type:'text/plain'})); a.download='Unsaved proposal text.txt'; a.click(); return; }
  if('ptmore' in d){ P.ptOpen=!P.ptOpen; render(); return; }
  if(d.punconfirm){ const a=P.pdraft.acks; a.checked=(a.checked||[]).filter(x=>x!==d.punconfirm); if(a.reasons) delete a.reasons[d.punconfirm]; dirty(); await saveProp(true); return; }
  if(d.punsettle){ const a=P.pdraft.acks; a.resolved={...(a.resolved||{})}; delete a.resolved[d.punsettle]; dirty(); await saveProp(true); return; }
  if(d.pconfirm){ const a=P.pdraft.acks; a.checked=[...new Set([...(a.checked||[]),d.pconfirm])]; dirty(); await saveProp(true); toast('Noted. It comes back if the details change.'); return; }
  if('pdraftall' in d){ t.disabled=true; const dr=P.pdraft; try{ if(dr.dirty) await saveProp(true); const r=await api(`/api/proposals/${dr.id}/draft-all`,{method:'POST'});
      r.sections.forEach(x=>{ const s=dr.sections.find(q=>q.key===x.key); if(s&&!(s.body||'').trim()){ s.body=x.text; s.status='suggested'; s.suggested_hash=x.suggested_hash; s.reviewed=false; } });
      P.pcand=null; dirty(); await saveProp(true); toast(`${plural(r.sections.length,'section')} drafted. Review each one.`); }catch(err){ toast(err.message); t.disabled=false; } return; }
  if(d.ppadd){ const sel=document.querySelector('[data-pinsert]'); if(sel){ sel.value='pp:'+d.ppadd; sel.dispatchEvent(new Event('change',{bubbles:true})); } return; }
  if(d.pkrm){ const s=pks(d.pkrm); s.files=(s.files||[]).filter(x=>x!==d.f); dirty(); await saveProp(true); return; }
  if(d.ppack!==undefined){ if(P.pdraft.dirty) await saveProp(true); const fin=d.ppack==='1'; t.disabled=true;
    try{ const r=await fetch(`/api/proposals/${S.viewArg}/package.zip${fin?'?final=1':''}`,{headers:{Authorization:'Bearer '+S.token}}); if(!r.ok){ let m='Download failed'; try{ m=(await r.json()).detail||m; }catch{} throw new Error(m); }
      download(((PD()||{}).title||'Proposal').replace(/[^a-z0-9 ._-]/gi,'').slice(0,80)+' package'+(fin?'':' - WORKING DRAFT')+'.zip', await r.blob()); }catch(err){ toast(err.message); } t.disabled=false; return; }
  if(d.plsheet){ const f=(P.prop[S.viewArg].price_sheets||[]).find(x=>x.id===d.plsheet); const have=new Set(P.pdraft.price_lines.map(l=>(l.clin||'')+'|'+(l.description||''))); let n=0; f.lines.forEach(l=>{ if(!have.has((l.clin||'')+'|'+l.description)){ P.pdraft.price_lines.push({clin:l.clin,description:l.description,qty:l.qty,unit:l.unit,unit_price:''}); n++; } }); dirty(); render(); toast(n?`${plural(n,'line')} copied without prices. Check them against the file.`:'Those lines are already here.'); return; }
  if('pladd' in d){ P.pdraft.price_lines.push({clin:String(P.pdraft.price_lines.length+1).padStart(4,'0'),description:'',qty:1,unit:'LS',unit_price:''}); dirty(); render(); return; }
  if(d.pldel!==undefined){ P.pdraft.price_lines.splice(+d.pldel,1); dirty(); render(); return; }
  if('pversgo' in d){ try{ P.pvers={id:S.viewArg,list:await api(`/api/proposals/${S.viewArg}/versions`)}; }catch{} return; }
  if(d.pexport){ const dr=P.pdraft; if(dr&&dr.dirty) await saveProp(true); const fin=d.pexport.endsWith('-final'); const kind=d.pexport.replace('-final','');
    try{ const r=await fetch(`/api/proposals/${S.viewArg}/${kind==='docx'?'export.docx':'print'}${fin?'?final=1':''}`,{headers:{Authorization:'Bearer '+S.token}}); if(!r.ok){ let m='Export failed'; try{ m=(await r.json()).detail||m; }catch{} throw new Error(m); }
      const b=await r.blob(); if(kind==='docx'){ download(((PD()||{}).title||'Proposal').replace(/[^a-z0-9 ._-]/gi,'').slice(0,80)+(fin?'':' - WORKING DRAFT')+'.docx', b); } else { const w=window.open(URL.createObjectURL(b),'_blank'); if(!w) toast('Allow pop-ups to open the print view.'); } }catch(err){ toast(err.message); } return; }
  if('pvers' in d){ try{ P.pvers={id:S.viewArg,list:await api(`/api/proposals/${S.viewArg}/versions`)}; render(); }catch(err){ toast(err.message); } return; }
  if(d.prestore){ if(P.pdraft.dirty&&!confirm('You have unsaved changes. Restore anyway? Your current saved text is kept as a version.')) return;
    try{ await api(`/api/proposals/${S.viewArg}/restore`,{method:'POST',body:JSON.stringify({version_id:d.prestore,version:P.pdraft.version})}); P.pdraft=null; P.pvers=null; await loadProp(S.viewArg); toast('Restored. The text you had is kept as a version too.'); }catch(err){ toast(err.message); } return; }
  if(d.nrefresh!==undefined){ loadNotifs(true); return; }
  if(d.nreadall!==undefined){ await api('/api/notifications/read',{method:'POST',body:JSON.stringify({all:true})}).catch(()=>{}); loadNotifs(); return; }
  if(d.ntab){ P.ntab=d.ntab; render(); return; }
  if(d.nread||d.nlib){ await api('/api/notifications/read',{method:'POST',body:JSON.stringify({ids:[d.nread||d.nlib]})}).catch(()=>{}); await loadNotifs(); if(d.nlib){ P.libTab='docs'; go('library'); } return; }
  if(d.nopen){ api('/api/notifications/read',{method:'POST',body:JSON.stringify({ids:[d.nid]})}).then(()=>loadNotifs()).catch(()=>{}); go('opps',{tab:'all',onlyIds:null}); setTimeout(()=>openOpp(d.nopen),50); return; }
  if(d.nemail){ try{ P.nprev=await api('/api/notifications/'+d.nemail+'/email'); render(); }catch(err){ toast(err.message); } return; }
  if('nprevclose' in d){ P.nprev=null; render(); return; }
  if(d.clstate!==undefined){ const id=S.sel; const it=(S.checklist[id]||[])[+d.clstate]; if(!it) return; const st=it.state||(it.done?'done':'open'); it.state=st==='open'?'done':st==='done'?'na':'open'; it.done=it.state==='done'; renderPanel(); saveChecklist(id); return; }
  if(d.clnote!==undefined){ P.clNote=P.clNote===S.sel+':'+d.clnote?null:S.sel+':'+d.clnote; renderPanel(); return; }
  if(d.cldel!==undefined){ const id=S.sel; S.checklist[id]=(S.checklist[id]||[]).filter((_,i)=>i!==+d.cldel); renderPanel(); saveChecklist(id); return; }
  if(d.frmode){ e.preventDefault(); const f=frForm(); const msg=$('#frMsg');
    try{ let pid=f.project_id; const body={report_date:f.date,notes:f.notes,mode:d.frmode};
      if(pid) body.project_id=pid; else { if(!f.project_name.trim()) throw new Error('Name the project first'); const p=await api('/api/field-projects',{method:'POST',body:JSON.stringify({name:f.project_name.trim()})}); body.project_id=p.id; P.frp=null; }
      P.frcur=await api('/api/field-reports',{method:'POST',body:JSON.stringify(body)}); P.frf={project_id:body.project_id,project_name:'',date:todayET(),notes:''}; saveFrForm(); frRefreshLists(); render(); toast('Draft saved. Review and edit it, then mark it final.'); }
    catch(err){ if(msg){ msg.textContent=err.message; msg.className='fmsg bad'; } } return; }
  if(d.fropen){ frOpen(d.fropen); return; }
  if('frclose' in d){ P.frcur=null; render(); return; }
  if(d.frsave){ const c=P.frcur; const m=$('#frEdMsg');
    try{ P.frcur=await api('/api/field-reports/'+c.id,{method:'PUT',body:JSON.stringify({sections:c.sections,status:d.frsave,updated_at:c.updated_at})}); frRefreshLists(); render(); toast(d.frsave==='final'?'Marked final':'Saved'); }
    catch(err){ if(m){ m.textContent=err.message; m.className='fmsg bad'; } } return; }
  if(d.frexp){ try{ const r=await fetch(`/api/field-reports/${P.frcur.id}/export.${d.frexp}`,{headers:{Authorization:'Bearer '+S.token}}); if(!r.ok) throw new Error('Export failed'); download(`Field report ${P.frcur.project_name} ${P.frcur.report_date}`.replace(/[^a-z0-9 ._-]/gi,'')+'.'+d.frexp, await r.blob()); }catch(err){ toast(err.message); } return; }
  if('frcopy2' in d){ const c=P.frcur; const txt=[`DAILY FIELD REPORT`,`Project: ${c.project_name}`,`Date: ${c.report_date}`,...c.sections.map(s=>`\n${s.title.toUpperCase()}\n${s.text}`)].join('\n'); try{ await navigator.clipboard.writeText(txt); toast('Copied'); }catch{ toast('Couldn’t copy.'); } return; }
  if('frdel' in d){ if(!confirm('Delete this report? This can’t be undone.')) return; try{ await api('/api/field-reports/'+P.frcur.id,{method:'DELETE'}); P.frcur=null; frRefreshLists(); render(); toast('Deleted'); }catch(err){ toast(err.message); } return; }
  if('ppnew' in d){ P.libTab='pp'; P.ppEdit={}; render(); return; }
  if('ppcancel' in d){ P.ppEdit=null; render(); return; }
  if(d.ppedit){ P.ppEdit={...(P.pps.find(p=>p.id===d.ppedit)||{})}; render(); return; }
  if(d.ppdel){ if(!confirm('Delete this record? Proposals that already contain its text keep it.')) return; try{ await api('/api/past-performance/'+d.ppdel,{method:'DELETE'}); P.pps=null; render(); toast('Deleted'); }catch(err){ toast(err.message); } return; }
  if('acctexport' in d){ try{ const r=await fetch('/api/account/export',{headers:{Authorization:'Bearer '+S.token}}); if(!r.ok) throw new Error('Export failed'); download('constructbid-export.json', await r.blob()); }catch(err){ toast(err.message); } return; }
  if('acctdel' in d){ P.delOpen=!P.delOpen; render(); return; }
  if(d.libgo){ P.libTab=d.libgo; render(); return; }
});
document.addEventListener('input', e=>{
  const t=e.target; const d=t.dataset||{};
  if(d.pans!==undefined&&P.pdraft){ P.pdraft.answers[d.pans]=t.value; whenShow(); dirty(); return; }
  if(d.pl!==undefined&&P.pdraft){ const l=P.pdraft.price_lines[+d.pl]; if(l){ l[d.plk]=t.value; dirty(); clearTimeout(P._plT); P._plT=setTimeout(()=>{ const tot=document.querySelector('.ptfoot b'); if(tot){ let s=0; P.pdraft.price_lines.forEach(x=>{ const q=x.qty===''||x.qty==null?1:+x.qty; if(x.unit_price!==''&&x.unit_price!=null) s+=q*(+String(x.unit_price).replace(/[$,]/g,'')||0); }); tot.textContent='Total '+money(s); } },150); } return; }
  if(t.id==='pedit'&&P.pdraft){ const s=P.pdraft.sections.find(x=>x.key===P.psec); if(s){ s.body=t.value; s._edited=true; if(s.suggested_hash){ s.status=s.status==='generated'?'generated':'draft'; s.suggested_hash=''; } dirty(); const n=markers(t.value); const el=$('#pmarkinfo'); if(el) el.firstChild&&(el.innerHTML=(n?`${plural(n,'item')} still marked [[ADD: …]] or [[CONFIRM: …]].`:'No [[ADD]] or [[CONFIRM]] markers in this section.')+' Use “- ” for bullets and “1. ” for numbered lists; they become real lists in Word.'); } return; }
  if(d.frin){ frForm()[d.frin]=t.value; saveFrForm(); return; }
  if(d.frsec!==undefined&&P.frcur){ P.frcur.sections[+d.frsec].text=t.value; return; }
  if(d.frq!==undefined){ P.frq=t.value; clearTimeout(P._frqT); P._frqT=setTimeout(render,250); return; }
  if(d.libq!==undefined){ P.libQ=t.value; render(); return; }
});
document.addEventListener('change', async e=>{
  const t=e.target; const d=t.dataset||{};
  if(d.cldoc!==undefined){ const id=S.sel; const it=(S.checklist[id]||[])[+d.cldoc]; if(!it) return; if(t.value) it.doc_id=t.value; else delete it.doc_id; renderPanel(); saveChecklist(id); return; }
  if(d.pform!==undefined){ const f=P.pdraft.forms[+d.pform]; f.have=t.checked; const it=PD().req.items.find(i=>i.cat==='forms'&&i.text===f.name); if(it&&(P.pdraft.package||{})[it.id]) P.pdraft.package[it.id].status=null; dirty(); return; }
  if(d.pkst!==undefined){ const id=d.pkst; pks(id).status=t.value||null; const dr=P.pdraft; const yes=['signed','confirmed'].includes(t.value);
    if(id.startsWith('form_')){ const it=PD().req.items.find(i=>i.id===id); const f=dr.forms.find(x=>it&&x.name===it.text); if(f) f.have=yes||t.value==='prepared'; const sg='sig_'+id.slice(5); const a=new Set(dr.signatures||[]); t.value==='signed'?a.add(sg):a.delete(sg); dr.signatures=[...a]; }
    if(id.startsWith('amend_')){ const a=new Set(dr.acks.amendments||[]); yes?a.add(id.slice(6)):a.delete(id.slice(6)); dr.acks.amendments=[...a]; }
    dirty(); await saveProp(true); return; }
  if(d.pkinc!==undefined){ pks(d.pkinc).include=t.checked; dirty(); await saveProp(true); return; }
  if(d.pkx){ pks(d.id)[d.pkx]=t.value.trim(); dirty(); await saveProp(true); return; }
  if(d.pknote!==undefined){ pks(d.pknote).note=t.value.trim(); dirty(); await saveProp(true); return; }
  if(d.pklib!==undefined&&t.value){ const s=pks(d.pklib); s.files=[...new Set([...(s.files||[]),t.value])]; dirty(); await saveProp(true); return; }
  if(d.pkmode!==undefined){ P.pdraft.package={...(P.pdraft.package||{}),_docs:{mode:d.pkmode}}; dirty(); await saveProp(true); return; }
  if((d.pkfile!==undefined||d.pchkfile!==undefined)&&t.files&&t.files[0]){ const file=t.files[0]; if(file.size>10*1048576&&d.pkfile!==undefined){ toast('Upload files up to 10 MB.'); t.value=''; return; }
    try{ toast(d.pkfile!==undefined?'Uploading…':'Checking…'); const data=await new Promise((res,rej)=>{ const q=new FileReader(); q.onload=()=>res(q.result); q.onerror=rej; q.readAsDataURL(file); });
      if(d.pchkfile!==undefined){ const o=await api(`/api/proposals/${S.viewArg}/check-file`,{method:'POST',body:JSON.stringify({file_data:data,name:file.name})}); P.fchk={...o,id:S.viewArg,name:file.name}; render(); return; }
      const o=await api('/api/documents',{method:'POST',body:JSON.stringify({name:file.name,category:'bid_document',file_type:file.type,file_data:data})}); const s=pks(d.pkfile); s.files=[...new Set([...(s.files||[]),o.id])]; s.include=true; dirty(); await saveProp(true); toast('Attached. It\'s also in your Library.'); }catch(err){ toast(err.message); t.value=''; } return; }
  if(d.pack!==undefined){ const a=new Set(P.pdraft.acks.amendments||[]); t.checked?a.add(d.pack):a.delete(d.pack); P.pdraft.acks.amendments=[...a]; if((P.pdraft.package||{})['amend_'+d.pack]) P.pdraft.package['amend_'+d.pack].status=null; dirty(); return; }
  if(d.pelig!==undefined){ const a={...(P.pdraft.acks.eligibility||{})}; if(t.checked) a[d.pelig]=true; else delete a[d.pelig]; P.pdraft.acks.eligibility=a; dirty(); await saveProp(true); return; }
  if(d.patt!==undefined){ P.pdraft.acks.attachments_read=t.checked; dirty(); return; }
  if(d.pans!==undefined&&t.tagName==='SELECT'&&P.pdraft){ P.pdraft.answers[d.pans]=t.value; whenShow(); dirty(); return; }
  if(d.psig!==undefined){ const a=new Set(P.pdraft.signatures||[]); t.checked?a.add(d.psig):a.delete(d.psig); P.pdraft.signatures=[...a]; if((P.pdraft.package||{})['form_'+d.psig.slice(4)]) P.pdraft.package['form_'+d.psig.slice(4)].status=null; dirty(); return; }
  if(d.previewed!==undefined){ const s=P.pdraft.sections.find(x=>x.key===P.psec); if(s){ s.reviewed=t.checked; if(t.checked&&s.status==='generated') s.status='draft'; dirty(); saveProp(true); } return; }
  if(d.psecsel!==undefined){ P.psec=t.value; P.pcand=null; render(); window.scrollTo({top:0}); return; }
  if(d.pinc!==undefined){ const s=P.pdraft.sections.find(x=>x.key===P.psec); s.included=t.checked; dirty(); render(); return; }
  if(d.pinsert!==undefined&&t.value){ const v=t.value; t.value=''; const s=P.pdraft.sections.find(x=>x.key===P.psec); if(!s) return; let text='';
    try{ if(v.startsWith('fact:')){ const f=PD().facts[+v.slice(5)]; text=`${f.label}: ${f.value}`; }
      else { const r=await api(`/api/proposals/${S.viewArg}/insert`,{method:'POST',body:JSON.stringify({kind:v.startsWith('pp:')?'past_performance':'snippet',id:v.slice(3)})}); if(r.confidential&&!confirm('This record is marked confidential. Insert it into this proposal anyway?')) return; text=r.text;
        if(v.startsWith('pp:')){ const k=new Set(P.pdraft.picks.past_performance||[]); k.add(v.slice(3)); P.pdraft.picks.past_performance=[...k]; } else { const k=new Set(P.pdraft.picks.snippets||[]); k.add(v.slice(3)); P.pdraft.picks.snippets=[...k]; } }
      s.body=((s.body||'').trimEnd()+(s.body&&s.body.trim()?'\n\n':'')+text); s.suggested_hash=''; dirty(); render(); toast('Inserted. Edit it to fit this solicitation.'); }catch(err){ toast(err.message); } return; }
  if(d.npref!==undefined||d.nday!==undefined){ const np=P.nprefs.prefs; if(d.npref) np[d.npref]=t.checked; else { const n=+d.nday; np.deadline_days=t.checked?[...new Set([...np.deadline_days,n])]:np.deadline_days.filter(x=>x!==n); }
    try{ const r=await api('/api/notification-prefs',{method:'PUT',body:JSON.stringify(np)}); P.nprefs.prefs=r.prefs; const m=$('#npMsg'); if(m){ m.textContent='Saved'; m.className='fmsg ok'; } }catch(err){ toast(err.message); } return; }
  if(d.frp!==undefined){ frForm().project_id=t.value; saveFrForm(); render(); return; }
  if(d.frpf!==undefined){ P.frpf=t.value; render(); return; }
  if(d.frst!==undefined){ P.frst=t.value; render(); return; }
});
document.addEventListener('submit', async e=>{
  const f=e.target;
  if(f.matches('[data-paddsec]')){ e.preventDefault(); const tt=f.t.value.trim(); if(!tt) return; const key='custom_'+Math.random().toString(36).slice(2,8); P.pdraft.sections.push({key,title:tt,origin:'custom',required:false,why:'Your own section.',body:'',status:'empty',included:true}); P.psec=key; dirty(); render(); return; }
  if(f.matches('[data-pkadd]')){ e.preventDefault(); const tt=f.t.value.trim(); if(!tt) return; const k=P.pdraft.package=P.pdraft.package||{}; k._extra=[...(k._extra||[]),{id:'x_'+Math.random().toString(36).slice(2,8),name:tt}]; dirty(); await saveProp(true); return; }
  if(f.dataset.psettle){ e.preventDefault(); const a=P.pdraft.acks, src=f.source.value, fo=src==='strict'?f.querySelector('[data-strict]')?.value:f.follow.value, ref=f.ref.value.trim();
    if(!fo){ toast('Choose which one you are following'); return; } if(src!=='strict'&&ref.length<8){ toast('Say who answered and when'); f.ref.focus(); return; }
    a.resolved={...(a.resolved||{}),[f.dataset.psettle]:{source:src,follow:String(fo),ref}}; dirty(); await saveProp(true); toast(src==='strict'?'Noted as an open question':'Recorded'); return; }
  if(f.dataset.pwhy){ e.preventDefault(); const a=P.pdraft.acks, id=f.dataset.pwhy; a.checked=[...new Set([...(a.checked||[]),id])]; a.reasons={...(a.reasons||{}),[id]:f.why.value.trim()}; dirty(); await saveProp(true); toast('Kept, with your reason.'); return; }
  if(f.id==='psubForm'){ e.preventDefault(); try{ if(P.pdraft.dirty) await saveProp(true); const sb={submitted_at:f.at.value,method:f.method.value,ref:f.ref.value}; const send=()=>api(`/api/proposals/${S.viewArg}/submitted`,{method:'POST',body:JSON.stringify(sb)}); try{ await send(); }catch(err){ if(!(err.data&&err.data.code==='open_items')) throw err; if(!confirm(`${err.data.message}\n\n${err.data.items.slice(0,6).map(x=>'• '+x).join('\n')}${err.data.count>6?`\n• and ${err.data.count-6} more`:''}\n\nRecord it as submitted?`)) return; sb.acknowledge_open=true; await send(); }
      const o=S.opps.find(x=>x.id===PD().opportunity.id); if(o){ o.status='submitted'; o.submitted_at=f.at.value; } P.an=null; P.pdraft=null; await loadProp(S.viewArg); loadProposals(); toast('Recorded. The contract moved to Submitted in your pipeline.'); }catch(err){ toast(err.message); } return; }
  if(f.matches('[data-cladd2]')){ e.preventDefault(); const id=S.sel; const tt=f.text.value.trim(); if(!tt) return; S.checklist[id]=[...(S.checklist[id]||[]),{text:tt,done:false,state:'open',kind:f.kind.value,custom:true,source:'calculated',...(f.due.value?{due:f.due.value}:{}),key:'custom:'+Date.now()}]; renderPanel(); saveChecklist(id); return; }
  if(f.matches('[data-clnoteform]')){ e.preventDefault(); const id=S.sel; const it=S.checklist[id][+f.dataset.clnoteform]; it.note=f.note.value.trim(); P.clNote=null; renderPanel(); saveChecklist(id); return; }
  if(f.id==='outForm'){ e.preventDefault(); const id=f.dataset.id; const m=$('#outMsg'); const body={outcome_notes:f.notes.value}; if(f.val) body.outcome_value=+String(f.val.value).replace(/[^0-9.]/g,'')||0;
    try{ const o=await api('/api/opportunities/'+id,{method:'PUT',body:JSON.stringify(body)}); const i=S.opps.findIndex(x=>x.id===id); if(i>=0) S.opps[i]={...S.opps[i],outcome_notes:o.outcome_notes,outcome_value:o.outcome_value}; P.an=null; if(m){ m.textContent='Saved'; m.className='fmsg ok'; } }catch(err){ if(m){ m.textContent=err.message; m.className='fmsg bad'; } } return; }
  if(f.id==='acctDelForm'){ e.preventDefault(); try{ const r=await api('/api/account/deletion-request',{method:'POST',body:JSON.stringify({confirm:f.confirm.value,reason:f.reason.value})}); P.delOpen=false; render(); toast(r.message); }catch(err){ toast(err.message); } return; }
  if(f.id==='ppForm'){ e.preventDefault(); const body={}; PPF.forEach(([k])=>{ body[k]=f[k].value; }); body.contract_value=+String(body.contract_value).replace(/[^0-9.]/g,'')||0; body.confidential=f.confidential.checked; const id=P.ppEdit&&P.ppEdit.id;
    try{ await api(id?'/api/past-performance/'+id:'/api/past-performance',{method:id?'PUT':'POST',body:JSON.stringify(body)}); P.ppEdit=null; P.pps=null; toast('Saved'); render(); }catch(err){ toast(err.message); } return; }
});
document.addEventListener('keydown', e=>{ if((e.ctrlKey||e.metaKey)&&e.key==='s'&&String(S.view).startsWith('proposal/')){ e.preventDefault(); saveProp(); } });
})();
