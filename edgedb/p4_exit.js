// Offline Phase 4 results. Never fetch a remote resource from a saved report.
const phasePanels=['Exit checks','Missing records','Record names','Conditions','Call targets','Exclusions','Asset search'];
const phaseGroups={exit:'Phase 4 checks',resolutions:'Find missing records',resolution:'Compare a missing record',collisions:'Find conflicting names',collision:'Inspect a disputed flat',spellings:'Find proposed record names',unmodelled:'Find open conditions',receivers:'Find competing calls',receiver:'Receiver by function ID',receiverSite:'Receiver by instruction byte',exclusions:'Find exclusions',exclusion:'Exclusions at byte',providers:'Find provider evidence',provider:'Provider by archive ID',physical:'Embedded objects by archive ID'};
const panels=()=>({recordSource:data.recordSource,recordTrace:r.recordTrace[edition],verification:r.exit.editions[edition],spellings:r.spellings.editions[edition],resolution:r.resolution.editions[edition],predicates:r.predicates.editions[edition],nativeCooldown:r.predicates.nativeCooldown,receivers:r.receivers,providers:r.providers.editions[edition],physical:r.providers.physical,exclusions:r.exclusions});
const proofLink=(label,o)=>'<a href="'+esc(route(o))+'">'+esc(label)+'</a>';
const panelLink=(label,panel)=>proofLink(label,{view:'exit',panel});
const findings=list=>list.map(t=>'<div class="marker"><h3>'+esc(t.title)+'</h3><p>'+esc(t.detail)+'</p></div>').join('');
const proofLabel=x=>x.options.map(t=>esc(t.name)+'<small>'+esc(t.rule)+'</small>').join('')||'No spelling';
function classMatch(x){
 return x.classes.map(c=>esc(c)+(x.classes.length>1&&x.suffixClasses.includes(c)?' · suffix support':'')).join(' / ')||'Open'
}
function comparedRecords(x){
 if(x.otherClass)return 'Other edition · '+esc(x.otherClass);
 if(!x.nearest)return 'No comparable class';
 const list=r.recordTrace[edition].byID[x.id]?.peers||[x.nearest];
 return num(x.ties)+' closest · '+list.map(t=>record(t.id,t.name)).join(' · ')+(x.ties>list.length?' · '+link('View all','resolution',x.id):'')
}
function fenceComparison(){
 const t=r.recordTrace[edition],f=t.fence,p=f.padding,base='RTDB.SquadFenceBase';
 const fields=['paddingInnerFence','paddingOuterFence'];
 const ordered=[base,'Squads.DefensiveFence','Squads.OffensiveFence'];
 const val=(name,k)=>Number(p[name][k].value).toFixed(1);
 const rows=ordered.map(name=>[name===base?link(name,'resolution',f.id):esc(name),...fields.map(k=>val(name,k)),name===base?'Fields stored · no record row':'Listed · both values differ']);
 return '<div id="squadFence">'+fold(base+' · '+num(t.counts.squadUses+t.counts.classUses)+' uses across three sources',
  table(['Fence','Inner padding','Outer padding','Record evidence'],rows)+classificationLink('tdb:'+f.id)+
  '<p>'+Object.entries(f.requesters).map(([k,v])=>esc(k)+' × '+num(v)).join(' &nbsp; · &nbsp; ')+'.</p>'+
  '<p>All nine fields in Squads.DefaultSquad share value entries with RTDB.SquadBase. Squad_Player differs only in scriptHandler. Both listed fences tie on the number of differing fields. No automatic replacement has been verified.</p>'+
  fold('Field keys, byte offsets and compiled declarations',pre({cache:rec.sha,source:data.recordSource,padding:p,classes:f.classes})),true)+'</div>'
}
function phaseRows(g,rows){
 if(!rows.length)return '<p>No matching entries in this cache.</p>';
 if(g==='resolutions')return table(['Requested ID','Reference evidence','Class comparison','Value comparison'],rows.map(x=>[
  link(x.name,'resolution',x.id)+'<small>'+esc(x.id)+'</small>'+classificationLink('tdb:'+x.id,x.classification),num(x.uses)+' uses · '+num(x.fields)+' fields<small>'+(x.state==='edition'?'Other edition only':r.recordTrace[edition].byID[x.id]?.classPrefix?'Class prefix · fields stored · no record row':'Fields stored · no record row')+'</small>',
  classMatch(x)+'<small>'+num(x.shared)+' typed fields in common</small>',num(x.equal)+' equal · '+num(x.differences)+' differences<small>'+comparedRecords(x)+'</small>']));
 if(g==='spellings')return table(['Stored record','Proposed spelling','Source','Checks'],rows.map(x=>[
  record(x.id,x.kind)+'<small>'+esc(x.id)+' · @ '+num(x.at)+'</small>',proofLabel(x),x.options.map(t=>typeof t.source==='string'?esc(t.source):t.source.symbol?link('Function '+t.source.symbol,'symbol',t.source.symbol)+' · @ '+num(t.source.at):'Dictionary section '+num(t.source.space)+' · @ '+num(t.source.at)).join(' / '),
  num(x.fields)+' keys · '+num(x.incoming.length)+' incoming links']));
 if(g==='collisions'||g==='collision')return table(['Full flat ID','Source spelling','Dictionary spelling','Class evidence'],rows.map(x=>[
  link(x.flat,'flat',x.flat)+'<small>@ '+num(x.at)+' · '+esc(x.pool)+'</small>',esc(x.proposed)+'<small>'+esc(x.evidence)+' · '+esc(x.kind)+'</small>',esc(x.label)+'<small>@ '+num(x.dictionaryAt)+'</small>',num(x.sameClassUses)+' other source uses · '+num(x.alternateClassUses)+' alternate uses']));
 if(g==='unmodelled')return table(['Condition','Boundary','Needed evidence','Indexed uses'],rows.map(x=>[
  link(x.name||x.id,'condition',x.id)+'<small>'+esc(x.id)+' · @ '+num(x.at)+'</small>',esc(x.reason)+'<small>'+esc(x.handler)+'</small>',esc(x.required),num(x.inbound)+' · '+record(x.id,'View callers')]));
 if(g==='providers')return table(['Depot ID','Best name evidence','Finding','Uses'],rows.map(x=>[
  link(x.key,'provider',x.key)+'<small>'+esc(x.state)+'</small>'+classificationLink(x.key,x.classification),esc(x.name||'Unknown path')+'<small>'+esc(x.label)+'</small>',esc(x.detail),num(x.uses)+' · '+link('Physical evidence','physical',x.key)]));
 if(g==='exclusions'||g==='exclusion')return table(['Source','Receiver','Retained / excluded','Reason'],rows.map(x=>[
  link(x.name,'exclusion',x.at)+'<small>'+link('Function '+x.src,'symbol',x.src)+' · @ '+num(x.at)+'</small>',esc(x.receiver)+'<small>'+esc(x.stage)+'</small>',
  num(x.kept.length)+' / '+num(x.excluded.length)+fold('Target IDs',pre({kept:x.kept,excluded:x.excluded})),esc(x.reason)+fold('Operand evidence',pre(x.evidence))]));
}
function phaseResult(d){
 const g=d.group;
 if(g==='exit')return findings(d.verification.checks)+fold('Scenarios',pre(d.verification.trials));
 if(g==='resolution')return (d.rows.some(x=>x.id===r.recordTrace[edition].fence.id)?fenceComparison():'')+phaseRows('resolutions',d.rows)+d.rows.map(x=>fold('Source fields and class evidence',pre(x.proof),true)).join('');
 if(g==='receivers')return table(['Caller','Call site','Candidates','Reason'],d.items.map(x=>[
  link([x.owner,x.method||x.name].filter(Boolean).join('.'),'receiver',x.src||x.id),!['native','constructed'].includes(x.state)?link(x.name,'receiverSite',x.at):esc(x.name),!['native','constructed'].includes(x.state)?num(x.prior)+' → '+num(x.best):esc(x.state),esc(x.reason)]));
 if(g==='receiverSite')return '<h3>'+esc(d.owner+'.'+d.method)+'</h3><p>'+esc(d.reason)+'</p>'+table(['Declaration','Class','Reason'],d.targets.map(x=>[link(x.name||x.id,'symbol',x.id),esc(x.owner),esc(x.reason||x.state)]))+fold('Contexts and operands',pre(d.cases),true);
 if(g==='receiver')return '<h3>'+esc(d.function.owner+'.'+d.function.name)+'</h3>'+d.sites.map(x=>'<p>'+link(x.name+' · @ '+num(x.at),'receiverSite',x.at)+' · '+esc(x.reason)+'</p>').join('')+fold('Caller evidence',pre(d.cases),true)+fold('Native declarations and name builders',pre([d.native,d.constructed]));
 if(g==='provider'||g==='physical')return '<h3>'+esc(d.names?.[0]||d.key)+'</h3>'+classificationLink(d.key,d.classification)+'<p>'+num(d.compiledSlots)+' compiled slots · '+num(d.typedReferences)+' typed references</p>'+(d.cohorts.includes(edition)?link('Trace consumers','consumer',d.key):'')+fold('Alternatives and scope',pre({alternatives:d.alternatives,parameters:d.parameters,control:d.control}),true)+fold('Names and physical evidence',pre({names:d.names,proposals:d.proposals,providers:d.providers,localObjects:d.localObjects,rows:d.rows||d.uses}));
 return phaseRows(g,d.rows)
}
function filterReport(g,rows){
 const field=$('phaseFilter'),body=$('phaseRows'),pager=$('phasePages');
 let start=0;
 function update(){
  const q=field.value.trim().toLowerCase(),hits=q?rows.filter(t=>matchesEvidence(t,g==='resolutions'?'tdb:'+t.id:t.key,q)):rows;
  body.innerHTML=phaseRows(g,hits.slice(start,start+20));
  pager.innerHTML='<small>'+num(hits.length)+' matches · '+(hits.length?num(start+1)+'–'+num(Math.min(start+20,hits.length)):'0')+'</small><div><button id="backPage" '+(start?'':'disabled')+'>Previous</button> <button id="nextPage" '+(start+20<hits.length?'':'disabled')+'>Next</button></div>';
  $('backPage').onclick=()=>{start-=20;update()};$('nextPage').onclick=()=>{start+=20;update()};
 }
 field.oninput=()=>{start=0;update()};update()
}
function exit(){
 const d=panels(),v=d.verification,rx=d.receivers,c=rx.counts,cond=d.predicates,cc=cond.counts,p=d.providers,ph=d.physical,ex=d.exclusions,res=d.resolution,sp=d.spellings;
 const n=index(params.panel,phasePanels),trial=index(params.probe,v.trials);
 const title=(heading,detail,links='')=>'<div class="row"><h2>'+esc(heading)+'</h2>'+links+'</div><p>'+esc(detail)+'</p>';
 const goTab=(label,name)=>proofLink(label,{view:name});
 let filter=null;
 const ledger=(g,rows,placeholder)=>{filter=[g,rows];return '<div class="filters"><input id="phaseFilter" aria-label="Filter evidence" placeholder="'+esc(placeholder)+'"></div><div class="row" id="phasePages"></div><div id="phaseRows"></div>'};
 const top='<div class="checkpoint"><div class="row"><div><small>OFFLINE VERIFICATION &nbsp; / &nbsp; 02 BUILDS &nbsp; / &nbsp; 04 CACHES</small><h2>Phase 4 <span>complete</span></h2></div><button id="receipt">Export evidence ↓</button></div>'+buttons(phasePanels,'panel',n)+'</div>';
 let h='';
 if(n===0){
  const controls=[goTab('Direct call','scripts'),panelLink('Virtual call',4),goTab('Item effect','trace'),panelLink('Exclusions',5)];
  h='<div class="gateCards">'+v.checks.map((t,i)=>'<article><div class="row"><small>0'+(i+1)+' / 04</small><b class="ok">✓ PASS</b></div><h3>'+controls[i]+'</h3><p>'+esc(t.detail)+'</p></article>').join('')+'</div>';
  const qc=v.conditionControls;
  if(qc) h+='<div class="notice"><b>Condition controls</b> '+num(qc.examples)+' stored examples × 3 labelled outcomes ('+num(qc.true)+' true, '+num(qc.false)+' false, '+num(qc.unknown)+' unknown) = '+num(qc.evaluations)+' replays. Every stored label, result and reason was asserted.</div>';
  const t=v.trials[trial],labels=['Present','Absent','Unspecified'];
  h+='<div class="pair"><section>'+title('Equipment × status','Choose a saved scenario to see the deciding evidence.')+
   '<div class="matrix"><small>Item ↓ &nbsp; Buff →</small>'+labels.map(x=>'<small>'+x+'</small>').join('')+v.trials.map((a,i)=>(i%3===0?'<small>'+labels[i/3]+'</small>':'')+'<button class="'+a.result+(i===trial?' chosen':'')+'" data-probe="'+i+'" aria-pressed="'+(i===trial)+'">'+esc(a.result)+'</button>').join('')+'</div><div id="decision"><p>'+esc(t.reason)+'</p><small>'+t.gates.map(x=>link(x.evidence.field+' @ '+num(x.evidence.at),'flat',x.evidence.flat)).join(' · ')+'</small></div></section>';
  h+='<section>'+title('What remains open','These limits apply to the selected stock data. Native code and live gameplay have not been observed.')+
   [[panelLink('Conditions',3),num(cc.remainingBoundary)+' unknown · '+num(cc.suppliedPolicy)+' need a timer policy'],[panelLink('Call targets',4),num(c.openSites)+' still open in every tested case'],[panelLink('Missing records',1),num(res.counts.ids)+' IDs · '+num(res.counts.links)+' uses'],[panelLink('Asset search',6),num(p.counts.resourceIDs)+' gameplay IDs lack a provider'],[goTab('Vendor assets','review'),num(v.limits.pilot)+' still block release']].map(([k,text])=>'<div class="marker row">'+k+'<span>'+text+'</span></div>').join('')+'</section></div>';
  h+=fold('Source receipts · '+Object.keys(data.verification).length+' studies',pre({generation:data.generation,snapshot:r.snapshot,cache:rec.sha,script:r.scripts.sha256,sources:data.verification}));
 }
 if(n===1){
  const a=res.counts;
  h=title('Stored fields without a record row',res.summary+' All 24 shared IDs have stored fields. Five match compiled class names under RTDB.',link('Compare record ↗','resolution','RTDB.SquadFenceBase'))+fenceComparison()+findings(res.findings)+
  '<p>'+(a.edition?'Including otherwise unassigned fields that share the record prefix brings the total with identical values to '+num(a.withPrefixIdentical)+'. ':'')+'For Character.CPO_Enemy_Items_Base, four classes share the same single field. Only InventoryItemGroup also appears as a target of the itemGroups field.</p>'+
  ledger('resolutions',res.rows,'Filter by item, class or ID')+fold('Competing spellings',phaseRows('collisions',res.conflicts)+link('All disputed fields ↗','collisions'));
 }
 if(n===2){
  h=title('Reconstructed names',sp.summary,link('Search proposals ↗','spellings'))+stats([['Script literals',sp.counts.literals,'Exact stock spelling'],['Dictionary',sp.counts.dictionary,'Another label section'],['Inferred',sp.counts.unique-sp.counts.literals-sp.counts.dictionary,'Sibling and field patterns'],['Member keys',sp.counts.members,'Stored positions checked']])+
  '<div class="note">Each candidate reproduces the record ID and its member keys. Different names can share a key. The original unnamed record stays intact.</div>'+ledger('spellings',sp.rows,'Filter by proposed name, class or source');
 }
 if(n===3){
  const example=cond.examples[index(params.case,cond.examples)];
  h=title('Condition coverage',cond.summary,link('All open conditions ↗','unmodelled'))+
   stats([['New rules',cc.newlyModelled,'Across '+num(cc.previousBoundary)+' reviewed nodes'],['Open',cc.remainingBoundary,num(cc.linkedResidual)+' have record callers'],['Timers',cc.suppliedPolicy,'Require a policy'],['Empty scenario',v.empty.unknown,num(v.empty.true)+' always true · others unknown']])+
   buttons(cond.examples.map(t=>t.name||t.id),'case',cond.examples.indexOf(example))+
   '<div class="marker"><h3>'+link(example.name||example.id,'condition',example.id)+'</h3>'+table(['Scenario','Result','Explanation'],[example,example.alternative,example.absent].map((a,i)=>[
    ['Supplied','Alternative','Missing input'][i]+fold('Inputs',pre(a.scenario)),badge(a.result),esc(a.reason)]))+'</div>'+
    fold('Timer registration · '+num(cc.timerDefinitions)+' definitions','<p>'+esc(cond.timerEvidence.caveat)+'</p>'+table(['Timer','Record','Registration','Same name'],cond.timerEvidence.checks.map(x=>[esc(x.timer),record(x.id,x.name),esc(x.registration),num(x.sameNameDefinitions)])))+
    '<h3>Open conditions</h3>'+ledger('unmodelled',cond.residualLedger,'Filter by handler, reason or record ID');
 }
 if(n===4){
  h=title('Receiver evidence',rx.summary,link('Review the ledger ↗','receivers'))+
    stats([['Competing sites',c.sites,'All original alternatives kept'],['Narrowed',c.narrowedSites,num(c.addedSites)+' additional sites'],['One target',c.singleSites,'In at least one case'],['Still open',c.openSites,'Concrete receiver required']])+
    '<div class="note">A narrower result only applies when its caller and receiver match. '+num(c.openNames)+' of '+num(c.names)+' constructed name sites still lack a resolved candidate. '+num(c.nativeFunctions)+' native declarations have no script body.</div>'+
    '<h3>GetCount · '+link('Two retained implementations','receiverSite',v.checks[1].at)+'</h3>'+
    table(['Owner','Signature','Declaration'],r.scripts.examples.virtual.candidates.map(x=>[esc(x.owner),esc(x.signature),link(x.id,'symbol',x.id)]))+
    rx.examples.map(x=>'<div class="marker"><h3>'+link(x.title,x.case||x.targets?'receiverSite':'receiver',x.case||x.targets?x.at:x.id)+'</h3><p>'+esc(x.detail)+'</p>'+fold('View source',pre(x))+'</div>').join('')+
    fold('Constructed gameplay keys',table(['Name','Key','Source'],rx.appended.map(x=>[esc(x.name),link(x.key,'flat',x.key),link(x.caller,'symbol',x.caller)+' @ '+num(x.site)])));
 }
 if(n===5){
  const a=ex.counts;
  h=title('Why targets were excluded','Each entry records the source instruction, receiver, retained declarations, removed IDs and reason. Context-specific results stay in the separate caller ledger.',link('Search all exclusions ↗','exclusions'))+
    table(['Review step','Steps with removals','Removed alternatives'],[['declaration','Receiver hierarchy'],['virtual','Expression type'],['subscription','Listener registration'],['unsubscription','Listener removal'],['dispatch','Request handler']].map(([key,name])=>[esc(name),num(a[key+'Sites']),num(a[key+'Excluded'])]))+
    '<p>'+num(a.excluded)+' candidate removals across '+num(a.sites)+' review steps. A call site can appear more than once.</p>'+
    phaseRows('exclusions',ex.examples)+fold('Verification fingerprint',pre({ledgerSha256:ex.ledgerSha256,source:ex.sha256,frames:c.auditedFrames,chains:c.auditedChains}));
 }
 if(n===6){
  h=title('Missing asset evidence',p.summary,link('Search assets ↗','providers'))+
    stats([['Gameplay IDs',p.counts.resourceIDs,num(p.counts.uses)+' field uses'],['New names',p.counts.newCandidates,num(p.counts.newCandidateUses)+' uses explained'],['Physical IDs',ph.counts.physicalIDs,'Including Phase 3 exceptions'],['Local meshes',ph.counts.sameOwner,'In selected owners only']])+
    '<div class="note">An embedded object belongs to its host. A similar asset or a matching name does not restore a missing file. The '+num(ph.counts.pilotIDs)+' vendor asset references remain open.</div>'+
    ph.examples.map(x=>'<div class="marker"><h3>'+link(x.title,'physical',x.key)+'</h3>'+classificationLink(x.key)+'<p>'+esc(x.detail)+'</p></div>').join('')+
    fold('Archive checks',findings(ph.findings))+ledger('providers',p.rows,'Filter by ID, candidate path or owner');
 }
 set(top+(n?'<section class="panelBody">'+h+'</section>':h)+note());
 if(filter)filterReport(...filter);
 last={panel:phasePanels[n],trial:v.trials[trial],evidence:v};
 $('receipt').onclick=()=>save('EDGEdb-phase4-'+cat+'-'+edition,{catalog:cat,edition,snapshot:r.snapshot,generation:data.generation,sources:data.verification,...d});
 for(const btn of $('content').querySelectorAll('[data-panel]'))btn.onclick=()=>go({view:'exit',panel:btn.dataset.panel});
 for(const k of ['case','probe'])for(const btn of $('content').querySelectorAll('[data-'+k+']'))btn.onclick=()=>go({view:'exit',panel:n,[k]:btn.dataset[k]});
}
