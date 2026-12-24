// Additional gameplay studies. Render only escaped stock labels and fixed UI templates.
const detailsTabs=['Seven systems','Condition rules','Script dispatch','Field names','Missing links','Player states','Spatial & AI','Call context','Field roles','Resource use','Version changes','State execution','AI decisions','Script paths','Fallback checks'];
function depth(){
 const e=edition;
 return {domains:r.domains.editions[e],rules:r.rules.editions[e],dispatch:r.dispatch,fields:r.fields.editions[e],gaps:r.gaps.editions[e],ownership:r.ownership.editions[e],spatial:r.spatial.editions[e],context:r.context,consumers:r.consumers.editions[e],perk:{...r.perk.editions[e],methods:r.perk.methods},versions:data.versions.editions[e],states:r.states.editions[e],decisions:r.decisions.editions[e],execution:r.execution,fallbacks:r.fallbacks.editions[e],exceptions:r.fallbacks.phase3,scriptDiff:data['script-diff']}
}
const stats=items=>'<div class="metrics">'+items.map(([label,n,hint])=>metric(label,n,hint)).join('')+'</div>';
const sources=(steps)=>table(['Step','Owner and property','Stored value or link','Location'],steps.map(s=>[
 esc(s.role),record(s.id,s.from)+'<small>'+esc(s.field)+(s.idx==null?'':'['+s.idx+']')+'</small>',
 s.to?record(s.to,s.target):esc(JSON.stringify(s.value)),link(s.flat,'flat',s.flat)+'<small>Field @ '+s.at+' · Value @ '+s.valueAt+'</small>']));
const editTest=(key,scenario)=>'<a href="'+esc(local+'/gameplay'+route({view:'browse',group:'condition',key,scenario:JSON.stringify(scenario)}))+'">Edit inputs and inspect the rule ↗</a>';
function investigate(){
 const a=depth(),i=index(params.area,detailsTabs),name=['domains','rules','dispatch','fields','gaps','ownership','spatial','context','ownership','consumers','versions','states','decisions','execution','fallbacks'][i],t=a[name],c=t.counts;
 let body='';
 last=t;
 if(i===0){
  const j=index(params.family,t.examples),v=t.examples[j],b=v.counts;
  last=v;
  let gate='';
  if(v.gate){
   const k=index(params.test,v.gate.tests),s=v.gate.tests[k];
   gate=fold('Test a stored prerequisite',buttons(['Matching','Different','Missing input'],'test',k)+'<div class="marker">'+badge(s.result)+' '+esc(s.reason)+'</div>'+pre(s.scenario)+editTest(v.gate.id,s.scenario),true)
  }
  const unresolved=t.missing?.[0]?.step;
  const gap=v.domain==='Perks'&&unresolved&&a.gaps.records.find(k=>k.id===unresolved.to);
  body=buttons(t.examples.map(x=>x.domain),'family',j)+
   '<section><div class="row"><h2>'+esc(v.title)+'</h2>'+link('Full record trace ↗','domain',v.item.id)+'</div><p>'+esc(v.summary)+'</p>'+
   stats([['Starting records',b.roots,v.domain],['Stored links',b.links,'Across these records'],['With gates',b.gatedRoots,'Condition or perk'],['With status links',b.statusRoots,'Direct and nested']])+
   '<div class="row filters"><code>'+record(v.item.id,v.item.name)+'</code><a href="'+esc(local+'/gameplay'+route({view:'browse',group:'domains',kind:v.domain}))+'">Browse this family ↗</a></div>'+
   gate+sources(v.steps)+'</section>'+
   (gap?'<div class="note">The unresolved level on '+record(unresolved.id,unresolved.from)+' has no record row. '+link('Inspect '+gap.fields+' fields under '+gap.name,'prefix',gap.id)+'. The field names alone cannot establish a usable perk level.'+classificationLink('tdb:'+gap.id)+'</div>':'')+
   fold('All systems · '+num(c.uniqueLinks)+' distinct fields and array links',table(['System','Starting records','Reach a gate','Reach a status'],t.examples.map(x=>[esc(x.domain),num(x.counts.roots),num(x.counts.gatedRoots),num(x.counts.statusRoots)])))
 }else if(i===1||i===6||i===12){
  const j=index(params.rule,t.examples),v=t.examples[j],cases=[v,v.alternative,v.absent],k=index(params.result,cases),s=cases[k];
  last=s;
  body=buttons(t.examples.map(x=>x.name||x.mode),'rule',j)+
   '<section><div class="row"><h2>'+esc(v.name)+'</h2>'+badge(s.result)+'</div><code>'+esc(v.handler)+' · '+esc(v.mode)+'</code>'+
   buttons(['Matching','Different','Missing input'],'result',k)+'<div class="marker">'+esc(s.reason)+'</div>'+
   (v.world?worldTrial(v.world):'')+pre(s.scenario)+editTest(v.id,s.scenario)+fold('Stored values and comparison',pre(v.fields)+pre(v.criterion||v.mode))+'</section>'+
   fold((i===1?'Before the spatial pass · ':i===6?'Before the AI decision pass · ':'Remaining · ')+num(c.remainingBoundary)+' conditions',table(['Why evaluation stops','Records'],Object.entries(t.remainingReasons).sort((a,b)=>b[1]-a[1]).map(([k,v])=>[esc(k),num(v)])),true)
 }else if(i===2){
  const j=index(params.site,t.examples),v=t.examples[j];
  last=v;
  body=buttons(t.examples.map(x=>x.title),'site',j)+
   '<section><h2>'+esc(v.title)+'</h2><p>'+esc(v.detail)+'</p><p>'+link(v.owner+'.'+v.method,'dispatch',v.src)+' <small>@ '+v.at+'</small></p>'+sites([{...v,candidates:v.targets}])+
   link('Inspect caller and dispatch evidence ↗','dispatch',v.src)+fold('Receiver and argument evidence',pre(v.proof))+'</section>'+
   stats([['Narrowed',c.narrowed,num(c.newSingle)+' single targets'],['Still ambiguous',c.afterAmbiguous,'Virtual calls'],['Linked registrations',c.subscriptionLinked,'Callback candidates'],['Linked dispatches',c.dispatchLinked,'Potential handlers']])+
   '<div class="note">The original symbol index preserves every initial candidate. Select a call in this study to see the narrowed set. Neither a registration nor an event reference proves delivery.</div>'
 }else if(i===3){
  const states=['record prefix','no record','candidate agreement','candidate conflict','schema conflict','schema only','candidate only','unlabelled'];
  body='<section><h2>Which names belong to records?</h2><p>'+esc(t.findings[0].detail)+'</p><p>'+esc(t.findings[1].detail)+'</p>'+
  table(['Evidence','Fields','Meaning'],states.map((state,i)=>[
    '<a href="'+esc(local+'/gameplay'+route({view:'browse',group:'fields',kind:state}))+'">'+esc(state)+'</a>',
    num(c[state]),['Additional fields with matching record prefixes.','Fields with a name but no record row in this cache.','Both independent label sources agree.','The proposed suffix and dictionary disagree.','The schema and dictionary produce different names for the same ID.','Stored field with no confirming spelling.','Proposed spelling lacks dictionary support.','Review remaining hypotheses below.'][i]]))+
  '<p>'+link('Search all originally unassigned fields ↗','fields')+'</p></section>'+
  '<article><h3>Beyond the dictionary</h3><p>'+esc(a.gaps.findings[2].detail)+'</p>'+
  table(['Flat ID','Possible spellings','Value'],a.gaps.tail.map(x=>[link(x.flat,'flat',x.flat),x.candidates.map(v=>esc(v.name)+'<small>'+num(v.siblingFlats)+' related fields</small>').join(''),esc(x.pool)+' · '+esc(x.value)]))+'</article>'+
  fold('Glossary conflicts · examples',pre(t.samples['candidate conflict']))
 }else if(i===4){
  const j=index(params.missing,['records','resources']),items=j?t.assets:t.records;
  const renderList=q=>table([j?'Path or depot ID':'Record label','Uses','Evidence','References'],items.filter(x=>matchesEvidence(x,j?x.key:'tdb:'+x.id,q.toLowerCase())).map(x=>[
    (j?link(x.name||x.proposals[0]||x.key,'resource',x.key)+'<small>'+link('Trace consumers ↗','consumer',x.key)+'</small>':record(x.id,x.name))+classificationLink(j?x.key:'tdb:'+x.id),
    num(x.count),j?(x.name?'Known path':x.proposals.length?'Candidate path':'ID only')+'<small>'+esc(x.key)+'</small>':
    link(num(x.fields)+' related fields','prefix',x.id)+'<small>'+(x.otherEdition?'Record in other edition':'No record in either edition')+'</small>',
    x.uses.map(u=>link(u.label||u.flat,'flat',u.flat)+(u.index==null?'':'['+u.index+']')+'<small>@ '+u.at+'</small>').join('')]));
  body='<section><h2>Missing definitions and files</h2><p>'+esc(t.findings[0].detail)+'</p><p>'+esc(t.findings[1].detail)+'</p>'+
   buttons(['Record IDs · '+c.missingIDs,'Resource IDs · '+c.resourceIDs],'missing',j)+
   '<div class="filters"><input aria-label="Filter missing links" id="gapFilter" placeholder="Search IDs, fields, and source names"></div><div id="gapList"></div></section>';
  last=items;
  const version=serial;
  queueMicrotask(()=>{if(version!==serial)return;const filter=()=>{$('gapList').innerHTML=renderList($('gapFilter').value)};$('gapFilter').oninput=filter;filter()})
 }else if(i===5)body=machineBrowser(t);
 else if(i===7)body=contextBrowser(t);
 else if(i===8)body=ownershipBrowser(t);
 else if(i===9)body=consumerBrowser(t);
 else if(i===10)body=versionBrowser(t);
 else if(i===11)body=stateExecution(t);
 else if(i===13)body=executionBrowser(t);
 else body=fallbackBrowser(t);
 set('<section class="depth"><div class="row"><h2>Gameplay <span class="gold">investigations</span></h2><span class="hud-label">Whole-game scan · '+(edition==='base'?'Base cache':'Expansion cache')+'</span></div>'+
 buttons(detailsTabs,'area',i)+'<p style="margin-top:14px">'+esc(i===5?t.findings[0].detail:t.summary)+'</p></section>'+body+note())
}
function deepResult(d){
 if(d.group==='context')return '<h3>'+sym(d.function)+'</h3>'+scriptFrames(d.sites,d.contexts,d.events);
 if(d.group==='machines')return table(['Machine','Entry state','Listed states','Transitions'],d.rows.map(m=>[stateLink(m,m.start,m.name),link(m.start,'state',m.definition+'.'+m.start),num(m.states),num(m.transitions)]));
 if(d.group==='state')return d.rows.map(x=>'<h3>'+stateLink(x.machine,x.state.name,x.machine.name+' · '+x.state.name)+'</h3>'+link('Inspect state execution ↗','lifecycle',x.machine.definition+'.'+x.state.name)+stateDetails(x.machine,x.state,x.incoming)).join('');
 if(d.group==='ownership')return fieldRoles(d.fields);
 if(d.group==='consumers'||d.group==='consumer')return consumerResult(d);
 if(d.group==='domains')return table(['System','Start record','Links','Gates'],d.rows.map(x=>[esc(x.domain),link(x.name||x.id,'domain',x.id),num(x.links),num(x.gates)]));
 if(d.group==='domain')return '<h3>'+record(d.item.id,d.item.name||d.item.id)+'</h3><p>'+esc(d.item.domain)+' · '+num(d.item.links)+' unique reachable links for this record</p>'+sources(d.steps);
 if(d.group==='dispatch')return '<h3>'+link('Original symbol #'+d.symbol,'symbol',d.symbol)+'</h3>'+sites(d.sites)+
  (d.names.length?fold('Constructed names',table(['Name','Enumeration','Base','Expansion'],d.names.map(n=>[record(n.key,n.name),esc(n.member),esc(n.baseKind||'—'),esc(n.ep1Kind||'—')])),true):'')+
  (d.incoming.length?fold('Incoming calls and events',d.incoming.map(x=>'<p>'+link(x.owner+'.'+x.method,'dispatch',x.src)+' · '+esc(x.evidence)+'</p>').join(''),true):'');
 return '<p>Inspect a flat to see its byte positions, alternate spellings and compiled script uses. A matching prefix does not create a missing record.</p>'+fieldRows(d.fields)
}

function worldTrial(w){
 return '<div class="note">'+esc(w.scope)+'</div>'+table(['Stored cover origin','East · North · Height','From first origin','Source byte'],w.origins.map((x,i)=>[
 'Point '+(i+1),esc(x.position.map(t=>t.toFixed(2)).join(' · ')),[0,w.nearDistance,w.farDistance][i].toFixed(2)+' m','@ '+x.offset]))+
 fold('World resource and sector links',pre(w))
}
const statePath=(m,state)=>route({view:'investigate',area:5,machine:m.definition,state});
const stateLink=(m,state,label)=>'<a href="'+esc(statePath(m,state))+'">'+esc(label||state)+'</a>';
function stateDetails(m,s,incoming){
 const next=[...new Set(s.targets.flatMap(t=>t.states))],prev=[...new Set(incoming.map(t=>t.name))];
 const links=xs=>xs.map(t=>stateLink(m,t)).join(' ')||'<small>No listed match</small>';
 const readers=s.readers;
 const trace=s.targets.length?table(['Transition token','Match','Declared destinations','Condition token'],s.targets.map(t=>[
  '['+t.index+'] '+esc(t.token),esc(t.basis),links(t.states)+(t.outsideList?'<small>'+link('Fields outside this list','fields','',t.outsideList+'.')+'</small>':''),t.condition===null?'Unaligned':esc(JSON.stringify(t.condition))])):'<p>No transition list was matched.</p>';
 return '<div class="transit"><article><h3>Incoming · '+prev.length+'</h3>'+links(prev)+'</article><article class="focus"><small>SELECTED STATE</small><h2 class="gold">'+esc(s.name)+'</h2><p>'+num(s.fields)+' fields</p>'+link('Open fields ↗','prefix',s.prefix)+'</article><article><h3>Outgoing · '+next.length+'</h3>'+links(next)+'</article></div>'+
 (s.fields?'':'<div class="note">This machine lists the state. No named field group matched its package and name.</div>')+
 '<p>'+s.classes.map(t=>link(t.name,'symbol',t.id)+' · '+esc(t.basis)).join(' &nbsp; / &nbsp; ')+'</p>'+
 (readers.length?fold('Parameter reads · '+readers.length,'<p>Each row pairs a literal argument with a field of the requested type. An inferred class or inherited method remains a candidate.</p>'+
 table(['Parameter','Stored value','Compiled method','Evidence'],readers.map(t=>[link(t.term,'flat',t.flat),esc(JSON.stringify(t.value)),link(t.caller+'.'+t.method,'symbol',t.src)+'<small>@ '+t.at+'</small>',esc(t.basis)+'<small>'+esc(t.reader)+(t.baseDepth?' · base depth '+t.baseDepth:'')+'</small>'])),true):'')+
 fold('Transition order · '+s.targets.length,trace+(s.flat?link('Inspect the transition array ↗','flat',s.flat):''),!readers.length)+
 fold('Incoming references · '+incoming.length,table(['State','Token','Match'],incoming.map(t=>[stateLink(m,t.name),esc(t.token),esc(t.basis)])))
}
function machineBrowser(t){
 const c=t.counts,ms=t.machines,m=ms.find(x=>x.definition===params.machine)||ms.find(x=>x.name==='Locomotion')||ms[0];
 const pick=params.state||(m.name==='Locomotion'?'sprint':m.start),s=m.states.find(x=>x.name===pick)||m.states[0];
 const incoming=m.states.flatMap(x=>x.targets.filter(t=>t.states.includes(s.name)).map(t=>({name:x.name,token:t.token,basis:t.basis})));
 last={machine:m.definition,state:s,incoming};
 const version=serial;
 queueMicrotask(()=>{if(version!==serial)return;
  $('machinePick').onchange=()=>{const x=ms[$('machinePick').selectedIndex];location.hash=statePath(x,x.start)};
  $('statePick').onchange=()=>{location.hash=statePath(m,$('statePick').value)}
 });
 const sel=(id,label,options)=>'<label>'+label+'<select id="'+id+'">'+options+'</select></label>';
 const opts=(list,choice)=>list.map(x=>'<option '+(choice===x?'selected':'')+'>'+esc(x.name)+'</option>').join('');
 const gaps=ms.flatMap(x=>x.states.flatMap(y=>[...(!y.fields?[[esc(x.name),stateLink(x,y.name),'No matched fields']]:[]),
  ...y.targets.filter(z=>!z.states.length).map(z=>[esc(x.name),stateLink(x,y.name),'Unlisted target · '+esc(z.token)])]));
 return stats([['Machines',c.machines,'Listed definitions'],['State entries',c.listedStates,num(c.distinctStates)+' distinct matched groups'],['Transitions',c.transitions,num(c.aliasTransitions)+' by alias'],['Parameter matches',c.stateReads,num(c.explicitStateReads)+' with a named class']])+
 '<section><div class="row"><h2>Player <span class="gold">state transitions</span></h2>'+link('Inspect execution ↗','lifecycle',m.definition+'.'+s.name)+'</div>'+
 '<div class="filters">'+sel('machinePick','Machine',opts(ms,m))+sel('statePick','State',opts(m.states,s))+'<span>Start · '+stateLink(m,m.start)+'</span></div>'+
 '<code>'+esc(s.prefix)+'</code><p>Choose a state on either side to follow a stored transition. Activation and timing depend on the game.</p>'+
 stateDetails(m,s,incoming)+'</section>'+fold('State and transition gaps · '+gaps.length,table(['Machine','State','Evidence'],gaps))+
 fold('Definition and schedule',pre({definition:m.definition,package:m.package,start:m.start,listedIn:m.listedIn})+link('Definition fields ↗','prefix',m.definition))
}
function fieldRoles(fields){
 const items=fields.filter(x=>x.ownership);
 if(!items.length)return '';
 return table(['Field','Evidence','Script and profile','Other cache'],items.map(x=>{
  const o=x.ownership,p=o.profile,a=o.other;
  return [link(x.nameEvidence.label||x.flat,'flat',x.flat)+'<small>'+esc(x.type)+' · @ '+x.at+'</small>',esc(o.role),
   o.readers.map(t=>link(t.caller+'.'+t.method,'symbol',t.src)+'<small>'+esc(t.basis)+' @ '+t.at+'</small>').join('')+
   (p.kinds?esc(p.kinds.join(', '))+(p.occurrences!=null?'<small>'+num(p.sameValue)+' equal values in '+num(p.occurrences)+' matching fields</small>':''):''),
   a?esc(a.method)+(a.record?' · matching record':'')+'<small>'+(a.sameValue?'Same typed value':'Different value or type')+'</small>':'Absent']
 }))
}
function perkCase(){
 const p=depth().perk,c=p.counts;
 return '<section id="perkCase"><div class="row"><h2>Cool perk · purchase and restore</h2>'+record(p.levelId,p.level)+'</div><p>'+esc(p.summary)+'</p>'+
 stats([['Level records',c.levels,'NewPerkLevelData'],['Purchase fields',c.onBuyFields,'Proposed field name'],['Nonzero IDs',c.nonzero,'Purchase packages'],['Tech level',c.rtdbMatches,'Matching flat keys']])+
 p.findings.map(x=>'<div class="marker"><b class="cyan">'+esc(x.title)+'</b><p>'+esc(x.detail)+'</p></div>').join('')+
 '<p>'+link('Regular package','flat',p.regular.package.flat)+(p.purchase?' · '+link('Purchase package','flat',p.purchaseKey.flat):'')+' · '+link('Tech perk level array','flat',p.tech.levels.flat)+'</p>'+
 fold('Script branches and field positions',Object.entries(p.methods).filter(([,m])=>m?.id).map(([k,m])=>link(k,'symbol',m.id)).join(' · ')+pre(p))+'</section>'
}
function ownershipBrowser(t){
 const c=t.counts;
 return stats([['Flat keys',c.inspected,'Previously unassigned'],['Literal getters',c.typedKeys,num(c.getterMatches)+' direct calls'],['Class fields',c.typedClassFields,num(c.sameClassFields)+' share a value'],['Other edition',c.peerRecords,'Matching record and field']])+
 '<section><h2>Reading fields without a record</h2><p>'+esc(t.findings[1].detail)+'</p>'+
 fieldRoles(t.examples.map(x=>({...x,ownership:x,nameEvidence:x})))+
 '<h3>Primary evidence</h3><p>Each field appears once below. A literal script lookup takes priority when multiple categories apply.</p>'+
 table(['Category','Fields'],Object.entries(t.roles).map(([k,n])=>['<a href="'+esc(local+'/gameplay'+route({view:'browse',group:'ownership',kind:k}))+'">'+esc(k)+'</a>',num(n)]))+'</section>'+
 perkCase()+'<section><h3>Remaining name proposals</h3><p>'+esc(t.findings[2].detail)+'</p>'+
 table(['Field ID','Candidate','Typed support'],t.tail.flatMap(x=>x.options.map(v=>[link(x.flat,'flat',x.flat),esc(v.name),v.typedSupport.map(y=>esc(y.kind)+' · '+num(y.occurrences)+' uses').join('<br>')||'No matching class evidence'])))+'</section>'
}

function scriptFrames(sites,frames,events){
 const s=t=>link((t.owner?t.owner+'.':'')+t.name.split(';')[0],'context',t.id);
 const choices=t=>t.targets.map(x=>sym(x)).join('<br>')||'No declaration';
 return (frames.length?fold('Caller-specific alternatives · '+num(frames.length),table(['Caller','Call inside','Candidates','Targets'],frames.map(f=>[
  s(f.fromSymbol)+'<small>@ '+f.site+'</small>',s(f.inSymbol)+'<small>'+esc(f.name)+' @ '+f.at+'</small>',
  num(f.prior)+' → '+num(f.retained)+'<small>'+esc(f.receiver||f.argument||f.mode)+'</small>',choices(f)])),true):'')+
 (sites.length?fold('Local assignments and receivers',table(['Call','Candidates','Evidence','Remaining targets'],sites.map(t=>[
  esc(t.name)+'<small>@ '+t.at+'</small>',num(t.prior)+' → '+num(t.retained),esc(t.evidence),t.retained>4?fold('See all '+t.retained,choices(t)):choices(t)])),true):'')+
 (events.length?fold('Subscriptions, events and signals',events.map(t=>'<div class="marker"><h3>'+esc(t.name)+'</h3><p>'+s(t.source)+' @ '+t.at+'</p><p>'+esc(t.evidence)+'</p>'+
  (t.targets.length?'<p>'+choices(t)+'</p>':'')+(t.links.length?table(['Relation','Source','Instruction'],t.links.map(x=>[esc(x.relation),s(x.source),'@ '+x.at])):'')+'</div>').join(''),true):'')+
 (!sites.length&&!frames.length&&!events.length?'<p>No call or event evidence on this page.</p>':'')
}
function contextBrowser(t){
 const j=index(params.examplecase,t.examples),x=t.examples[j],c=t.counts;
 last=x;
 return buttons(t.examples.map(x=>x.title),'examplecase',j)+
 '<section><div class="row"><h2>'+esc(x.title)+'</h2>'+link('Open full context ↗','context',x.id)+'</div><p>'+esc(x.detail)+'</p>'+
 scriptFrames(x.site?[x.site]:[],x.contexts||[],x.event?[x.event]:[])+fold('Instructions and type evidence',pre(x))+'</section>'+
 stats([['Ambiguous sites',c.sites,'Before context'],['Narrowed',c.narrowedSites,'In one or more cases'],['One candidate',c.singleSites,'In at least one case'],['Matched field keys',c.fieldsWithSender,num(c.observedFields)+' observed keys']])+
 '<div class="note">Results depend on the caller and receiver. Native routing and listener lifetime remain unknown.</div>'
}
function consumerBrowser(t){
 const j=index(params.examplecase,t.examples),x=t.examples[j],c=t.counts;
 last=x;
 return stats([['Absent IDs',c.resourceIDs,num(c.resourceUses)+' references'],['Have owners',c.withOwner,num(c.unowned)+' only on loose fields'],['Selection paths',c.withRoot,'Distinct missing IDs'],['Characters',c.distinctCharacters,'Distinct stored records']])+
 buttons(t.examples.map(x=>x.title),'examplecase',j)+
 '<section><div class="row"><h2>'+esc(x.title)+'</h2>'+link('Follow all consumers ↗','consumer',x.key)+'</div><p>'+esc(x.summary)+'</p><code>'+link(x.key,'resource',x.key)+'</code>'+classificationLink(x.key)+
 (x.steps.length?sources(x.steps):'')+fold('Archive and selection evidence',pre(x.evidence)+pre(x.archiveUses))+
 link('Search every missing resource ↗','consumers')+'</section>'+
 t.findings.map(x=>'<article><h3>'+esc(x.title)+'</h3><p>'+esc(x.detail)+'</p></article>').join('')
}
function consumerResult(d){
 if(d.group==='consumers')return table(['Resource / example field','Uses','Reachable from','Evidence'],d.rows.map(x=>[
  link(x.name||x.key,'consumer',x.key)+'<small>'+esc(x.label||'')+'</small>'+classificationLink(x.key,x.classification),num(x.uses)+'<small>'+num(x.owners)+' owners</small>',
  num(x.roots)+' selectors<small>'+num(x.characters)+' characters</small>',esc(x.state)+'<small>'+num(x.archives)+' archive references</small>']));
 return '<h3>'+link(d.asset.name||d.asset.key,'resource',d.asset.key)+'</h3>'+classificationLink(d.asset.key,d.asset.classification)+'<p>'+num(d.asset.uses)+' field occurrences · '+num(d.asset.roots)+' upstream selectors · '+num(d.asset.characters)+' characters</p>'+['owner','selection','reference'].map(role=>'<a href="'+esc(route({view:'browse',group:'consumer',key:d.asset.key,kind:role}))+'">'+role+'</a>').join(' · ')+' · '+link('All paths','consumer',d.asset.key)+
 fold('Requesting fields and imports',pre(d.uses)+pre(d.archiveUses)+pre(d.dependencyRows))+
 d.rows.map((x,i)=>fold((x.name||x.id)+' · '+x.role,sources(x.steps)+fold('Entry evidence',pre(x.evidence)),i===0)).join('')
}
