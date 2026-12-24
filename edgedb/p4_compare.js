// The timeline always runs 2.5 to 2.51. Links select the catalog of the source evidence.
const jumpTo=(catalog,label,group,key)=>'<a href="'+esc(local+'/gameplay'+route({catalog,view:'browse',group,key}))+'">'+esc(label)+'</a>';
const filterLink=(label,group,kind,q='')=>'<a href="'+esc(local+'/gameplay'+route({view:'browse',group,kind,q}))+'">'+esc(label)+'</a>';
const factCards=items=>items.map(x=>'<div class="marker"><b class="cyan">'+esc(x.title)+'</b><p>'+esc(x.detail)+'</p></div>').join('');
function compareValue(x,which,side){
 const v=x[side];
 if(!v)return '<small>Absent</small>';
 if(x.space==='resource')return v.map(p=>esc(p.archive)+'<small>'+num(p.bytes)+' bytes · '+esc(p.digest)+'</small>').join('<br>')||'No provider';
 const what=esc(JSON.stringify(v.value)),more=x.space==='flat'?jumpTo(which,v.type,'flat',x.key)+' · '+esc(v.method):'';
 return (what.length>300?fold('Stored value',what):what)+'<small>'+more+' @ '+v.at+'</small>'
}
const compareTable=rows=>table(['Field or resource','2.5','2.51'],rows.map(t=>[
 esc(t.name||t.key)+'<small>'+esc(t.status)+' · '+esc(t.key)+'</small>',compareValue(t,'stock25','before'),compareValue(t,'stock251','after')]));
const changeList=rows=>table(['Record','Change','2.5 class','2.51 class'],rows.map(x=>[
 link(x.name||x.id,'change',x.id),esc(x.status)+'<small>'+num(x.fields)+' fields</small>',esc(x.oldClass||'—'),esc(x.newClass||'—')]));
function pathDelta(p,catalog){
 if(!p?.steps.length)return '';
 const t=p.terminal;
 return table(['From','Property','Target'],p.steps.map(x=>[
  jumpTo(catalog,x.name||x.id,'record',x.id),jumpTo(catalog,x.field+(x.idx==null?'':'['+x.idx+']'),'flat',x.flat)+'<small>@ '+x.at+'</small>',
  jumpTo(catalog,x.target||x.to,'record',x.to)]))+'<p>Reached '+link(t.name||t.id,'change',t.id)+' · '+esc(t.oldClass||'absent')+' → '+esc(t.newClass||'absent')+'</p>'
}
function recordDelta(d){
 const x=d.item;
 return '<div class="versions"><h3>'+esc(x.name||x.id)+'</h3><div class="pair">'+['old','new'].map((s,i)=>
 '<article><small>CYBERPUNK '+(i?'2.51':'2.5')+'</small><h2 class="'+(i?'gold':'cyan')+'">'+esc(x[s+'Class']||'Absent')+'</h2>'+
 (x[s+'Class']?jumpTo(i?'stock251':'stock25',x.id,'record',x.id)+' · @ '+x[s+'At']:'No definition')+'</article>').join('')+'</div>'+
 (d.rows.length?compareTable(d.rows):'<p>No direct field difference. Check the dependency paths below.</p>')+
 Object.entries(d.paths).map(([catalog,v])=>{
   const p=v.class?.steps.length?v.class:v.change;
   if(!p?.steps.length)return '';
   return fold((catalog==='stock25'?'2.5':'2.51')+' · '+(p===v.class?'Path to a changed class':'Path to a changed record')+' · '+p.steps.length+' links',pathDelta(p,catalog),!d.rows.length)
 }).join('')+'</div>'
}
function versionBrowser(t){
 const j=index(params.examplecase,t.examples),v=t.examples[j],c=t.counts,b=t.records;
 last=v;
 const version=serial;
 queueMicrotask(()=>{
  if(version!==serial)return;
  const filter=()=>{
   const f=$('diffFilter').value.toLowerCase(),mode=$('diffMode').value;
   let items=mode==='records'?t.changes:t.deltas.filter(x=>x.space===mode);
   if(f)items=items.filter(r=>JSON.stringify(r).toLowerCase().includes(f));
   $('diffSummary').textContent=num(items.length)+' matches'+(items.length>80?' · first 80 shown. Refine the filter for more.':'');
   $('diffList').innerHTML=mode==='records'?changeList(items.slice(0,80)):compareTable(items.slice(0,80))
  };
  $('diffMode').onchange=filter;$('diffFilter').oninput=filter;filter()
 });
 return stats([['New definitions',b.added,num(b.removed)+' removed'],['Class changes',b['class changed'],'Retained IDs'],['Fields changed',b['fields changed'],'Same record class'],['Indirect paths',c.indirect,num(c.indirectClass)+' reach changed classes']])+
 '<section><div class="row"><h2>Stock 2.5 <span class="gold">→ 2.51</span></h2>'+filterLink('Trace unchanged records ↗','changes','indirect')+'</div>'+
 '<p>Both builds are compared for the selected cache. Source links use the build shown above each value.</p>'+
 buttons(t.examples.map(x=>x.title),'examplecase',j)+'<div class="marker"><p>'+esc(v.detail)+'</p></div>'+recordDelta(v)+'</section>'+
 scriptComparison()+'<section><h2>Find a change</h2><div class="filters"><select id="diffMode" aria-label="Compare"><option value="records">Record changes</option><option value="flat">Field changes</option><option value="resource">Referenced files</option><option value="tag">Tags</option><option value="query">Queries</option></select><input id="diffFilter" aria-label="Filter changes" placeholder="Search changes by name, class, value or ID"></div><p id="diffSummary"></p><div id="diffList"></div></section>'+
 fold('Reading the comparison',factCards(t.findings)+pre(t.differences))
}
function stateDetail(x){
 const animation=x.animation.length?table(['State hook','Animation call','Argument','Gate'],x.animation.map(y=>[
   link(y.hook,'execution',y.methodId)+'<small>'+num(y.path.length)+' helper calls</small>',link(y.method,'symbol',y.target)+'<small>'+esc(y.caller)+' @ '+y.at+'</small>',esc(y.argument||'No literal'),
   y.gate?'<b class="gold">'+esc(y.gate.outcome)+'</b><small>'+(y.gate.flat?link(y.gate.field,'flat',y.gate.flat):esc(y.gate.field))+' @ '+y.gate.getterAt+'</small>':'No isolated flag test'])):'<p>No matching call on the inspected direct paths.</p>';
 const fn=m=>link(m.owner+'.'+m.name.split(';')[0],'execution',m.id)+'<small>'+esc(m.basis)+(m.depth?' · base '+m.depth:'')+(m.shadowed?' · overridden':'')+'</small>';
 const life=table(['State hook','Flag','Matching declarations'],x.lifecycle.map(t=>[esc(t.name),t.flag?link(String(t.flag.value),'flat',t.flag.flat):'Unspecified',t.methods.map(fn).join('')||'No match']));
 const jumps=table(['Token','Method test','Candidates'],x.transitions.map(t=>[
  esc(t.token)+'<small>'+esc(t.basis)+'</small>',t.candidate?esc(t.candidate)+(t.condition==='='?'<small>Inferred from =</small>':''):'No aligned method',t.methods.map(fn).join('')||'—']));
 return '<p><code>'+esc(x.prefix)+'</code></p>'+
 (x.gap?'<p>'+num(x.gap.suffixesTested)+' known suffixes checked · '+x.gap.keyHits.length+' matching keys · '+x.gap.incoming.length+' incoming states</p>'+pre(x.gap):
  animation+fold('Lifecycle methods · '+x.lifecycle.length,life,!x.animation.length)+fold('Transition checks · '+x.transitions.length,jumps,x.machine==='HeavyWeapon')+
  fold('Parameter reads, overrides and clip name evidence',pre({parameters:x.parameterReads,animation:x.animation,clip:x.clipNameEvidence})))
}
function stateExecution(t){
 const j=index(params.examplecase,t.examples),x=t.examples[j],c=t.counts;
 last=x;
 return stats([['Lifecycle flags',c.flags,num(c.enabled)+' enabled'],['Method matches',c.enabledWithMethod,num(c.inherited)+' on base classes only'],['Animation paths',c.animationStates,'State entries with calls'],['Shadowed reads',c.shadowedReads,'Base method may be skipped']])+
 buttons(t.examples.map(x=>x.title),'examplecase',j)+
 '<section><div class="row"><h2>'+esc(x.title)+'</h2>'+link('Inspect this state ↗','lifecycle',x.key)+'</div><p>'+esc(x.detail)+'</p>'+stateDetail(x)+'</section>'+
 fold('Missing state groups · '+t.gaps.length,table(['State','Incoming','Similar names in package'],t.gaps.map(x=>[link(x.prefix,'lifecycle',x.key),num(x.incoming.length),esc(x.otherNames.join(', ')||'—')])) )+
 fold('Destinations outside the machine list',table(['State','Token','Listed in'],t.outside.map(x=>[link(x.machine+' · '+x.state,'lifecycle',x.key),esc(x.token),esc(x.alsoListed.join(', '))])))+
 fold('Browse all '+c.entries+' state entries',table(['Machine','State','Methods','Animation calls'],t.overview.map(x=>[esc(x.machine),link(x.state,'lifecycle',x.key),num(x.methods),num(x.calls)])))+
 fold('How to read the evidence',factCards(t.findings))
}

const execLink=x=>link((x.owner?x.owner+'.':'')+x.name.split(';')[0],'execution',x.id);
const stepTable=steps=>table(['Caller','Instruction','Target'],steps.map(x=>[
 execLink(x.fromSymbol),esc(x.mode||'call')+' @ '+x.at+(x.alternatives>1?'<small>'+num(x.alternatives)+' candidates</small>':''),execLink(x.target)+(x.target.native?'<small>Native boundary</small>':'')]));
function chainBox(x){
 return '<h3>'+esc(x.name)+' · '+num(x.prior)+' → '+num(x.retained)+'</h3><p>'+esc(x.evidence)+'</p>'+stepTable(x.steps)+
 '<p>'+x.targets.map(t=>sym(t)).join(' · ')+'</p>'
}
function namesTable(names){
 return table(['Constructed name','Source','In this gameplay cache'],names.map(x=>{
  const v=x.matches?.[edition];
  return [v?.match?link(x.value,v.match==='record'?'record':'flat',x.key):esc(x.value),
    link('Function '+x.src,'execution',x.src)+'<small>'+esc(x.kind)+' @ '+x.at+'</small>',
    v?esc(v.match||'No match')+'<small>'+esc(v.kind||'')+'</small>':x.matches?.cname?'Compiled name':'No confirmed match']
 }))
}
function listenerTable(rows){
 return table(['Listener','Register','Remove'],rows.map(x=>[
  esc(x.selector||x.listener||x.api)+'<small>'+esc(x.rule)+'</small>',execLink(x.fromSymbol)+'<small>@ '+x.at+'</small>',execLink(x.removalSymbol)+'<small>@ '+x.removal+'</small>']))
}
function executionBrowser(t){
 const j=index(params.examplecase,t.examples),x=t.examples[j],c=t.counts;last=x;
 return stats([['Sites narrowed',c.narrowedSites,num(c.addedSites)+' additional sites'],['Single target',c.singleSites,'In at least one context'],['Additional names',c.recoveredNames,'Construction sites'],['Native paths',c.nativeReachable,'Methods reaching native code']])+
 buttons(t.examples.map(x=>x.title),'examplecase',j)+
 '<section><div class="row"><h2>'+esc(x.title)+'</h2>'+link('Open compiled paths ↗','execution',x.id)+'</div><p>'+esc(x.detail)+'</p>'+
 (x.chain?chainBox(x.chain):x.lifetime?listenerTable([x.lifetime]):x.operand?namesTable([x.operand])+stepTable(x.operand.steps):x.matches?namesTable(x.matches):stepTable(x.steps))+
 fold('Full instruction evidence',pre(x))+'</section>'+fold('Coverage across the script file',factCards(t.findings)+pre(c))
}
function liveExecution(t){
 const paths=Object.entries(t.paths).map(([k,v])=>v?.length?fold(k+' · '+v.length+' steps',stepTable(v),k==='native'):'').join('');
 return '<h3>'+sym(t.function)+'</h3>'+paths+
 (t.chains.length?fold('Receiver paths · '+t.chains.length,t.chains.map((x,i)=>fold(x.name+' · '+x.depth+' calls',chainBox(x),!i)).join(''),true):'')+
 (t.names.length?fold('Computed names',namesTable(t.names),true):'')+
 (t.lifetimes.length?fold('Listener registration and removal',listenerTable(t.lifetimes),true):'')+
 (t.calls.length?fold('Calls',stepTable(t.calls),true):'')+(t.callers.length?fold('Called by',stepTable(t.callers)):'')+
 (t.operations.length?fold('Dynamic operations',pre(t.operations)):'')+
 '<p>Each path records a possibility. Native behavior and event delivery require separate evidence.</p>'
}
function fallbackRows(rows){
 return table(['Missing resource','Finding','Evidence'],rows.map(x=>[link(x.name||x.label||x.key,'fallback',x.key)+'<small>'+esc(x.key)+'</small>'+classificationLink(x.key,x.classification),esc(x.state),esc(x.detail)]))
}
function fallbackBrowser(t){
 const j=index(params.examplecase,t.examples),x=t.examples[j];last=x;
 const version=serial;
 queueMicrotask(()=>{if(version!==serial)return;
  const filter=()=>{$('fallbackList').innerHTML=fallbackRows(t.rows.filter(r=>matchesEvidence(r,r.key,$('fallbackFilter').value.toLowerCase())))};
  $('fallbackFilter').oninput=filter;filter()
 });
 return buttons(t.examples.map(x=>x.title),'examplecase',j)+
 '<section><div class="row"><h2>'+esc(x.title)+'</h2>'+link('Inspect evidence ↗','fallback',x.key)+'</div><p>'+esc(x.detail)+'</p><code>'+link(x.key,'consumer',x.key)+'</code>'+classificationLink(x.key)+
 (x.alternatives?.length?table(['Candidate or peer','Relation','Evidence'],x.alternatives.map(a=>[link(a.name||a.key,'resource',a.key),esc(a.relation),esc(a.detail)])):'')+fold('Source fields and related records',pre(x))+'</section>'+
 fold('Phase 3 exceptions and alternative evidence',factCards(t.findings)+physicalEvidence(depth().exceptions),true)+
 '<section><h2>Every absent gameplay resource</h2><div class="filters"><input id="fallbackFilter" aria-label="Filter alternatives" placeholder="Filter IDs, records or evidence"></div><div id="fallbackList"></div></section>'
}
function compareResult(d){
 if(d.group==='depots')return '<p>'+['changed','added','removed'].map(k=>filterLink(k,'depots',k)).join(' · ')+'</p>'+compareTable(d.rows.map(x=>({...x,space:'resource'})));
 if(d.group==='change')return recordDelta(d);
 if(d.group==='changes')return '<p>'+['class changed','fields changed','added','removed','indirect','class path','all'].map(k=>filterLink(k,'changes',k)).join(' · ')+'</p>'+changeList(d.rows);
 if(d.group==='differences')return '<p>'+['flat','tag','query','resource'].map(k=>filterLink(k,'differences',k)).join(' · ')+'</p>'+compareTable(d.rows);
 if(d.group==='lifecycle')return d.rows.map(x=>'<h3>'+esc(x.machine)+' · '+esc(x.state)+'</h3>'+stateDetail(x)).join('');
 if(d.group==='execution')return liveExecution(d);
 if(d.group==='fallbacks')return fallbackRows(d.rows);
 if(d.group==='exception')return exceptionDetail(d);
 return '<h3>'+link(d.asset.label||d.asset.key,'consumer',d.asset.key)+'</h3>'+classificationLink(d.asset.key,d.asset.classification)+'<p>'+esc(d.asset.detail)+'</p>'+
 (d.alternatives?.length?table(['Related resource','Relation','Evidence'],d.alternatives.map(x=>[link(x.name||x.key,'resource',x.key),esc(x.relation),esc(x.detail)])):'')+
 ['uses','selectors','scripts','counterparts'].map(k=>d[k]?.length?fold(k,pre(d[k]),k==='uses'):'').join('')
}

function scriptComparison(){
 const d=data['script-diff'],c=d.counts,a=data.depots.counts,j=index(params.scriptcase,d.examples),x=d.examples[j];
 const change=x=>'<small>'+esc(x.owner||'Global')+'</small>'+esc(x.signature);
 const only=(list,catalog)=>list.map(x=>jumpTo(catalog,(x.owner||'Global')+'.'+x.name,'execution',x.id)).join('<br>');
 return '<section><h2>Scripts across builds</h2><p>'+esc(d.summary)+'</p>'+
 stats([['Matched signatures',c.paired,'Owner and signature'],['Index or line shifts',c.shiftOnly,'No normalized change'],['Enum values only',c.enumOnly,'Stable member names'],['Other differences',c.otherChanges,'Inspect both methods']])+
 buttons(d.examples.map(x=>x.title),'scriptcase',j)+'<div class="marker"><p>'+esc(x.detail)+'</p>'+jumpTo('stock251','Open 2.51 method ↗','execution',x.id)+'</div>'+
 fold('Instruction evidence',pre(x))+fold('All '+num(c.changedBodies)+' changed function bodies',
 table(['Function','2.5','2.51','Evidence'],d.changes.map(y=>[change(y),jumpTo('stock25',y.stock25.id,'execution',y.stock25.id),
 jumpTo('stock251',y.stock251.id,'execution',y.stock251.id),y.enumOnly?'Enum ordinal only':fold('Compare',pre({first25:y.first25,first251:y.first251,removed:y.removedCalls,added:y.addedCalls}))])))+
 fold('Unpaired signatures', '<div class="pair"><article><h3>Only in 2.5</h3>'+only(d.only25,'stock25')+'</article><article><h3>Only in 2.51</h3>'+only(d.only251,'stock251')+'</article></div>')+'</section>'+
 '<section><h2>Stock archive comparison</h2><p>'+num(a.oldCopies)+' physical entries in 2.5 and '+num(a.newCopies)+' in 2.51. Provider comparisons preserve archive name, payload digest, size and multiplicity. A change in ordinal alone is ignored.</p>'+
 stats([['Stable IDs',a.unchanged,'Same providers'],['Changed IDs',a.changed,'Payload or provider'],['Added IDs',a.added,'2.51 only'],['Removed IDs',a.removed,'2.5 only']])+
 '<p>'+link('Find archive differences ↗','depots')+(live?'':' · <a href="../planning/p4-depots.json">Full archive difference JSON ↗</a>')+'</p></section>'
}
const exceptionLink=x=>'<a href="'+esc(local+'/gameplay'+route({view:'browse',group:'exception',key:x.key,kind:x.kind}))+'">'+esc(x.title)+'</a>';
function physicalEvidence(t){
 return '<h3>Phase 3 physical exceptions</h3><p>'+esc(t.summary)+'</p>'+table(['Investigation','Finding'],t.examples.map(x=>[exceptionLink(x),esc(x.detail)]))+fold('Evidence by category',factCards(t.findings)+pre(t.counts))
}
function exceptionDetail(t){
 return '<h3>'+esc(t.name||t.key)+'</h3><p>'+esc(t.detail)+'</p>'+['event','rows','peers','uses','assignments','companions','candidates','example'].map(k=>
 t[k]?fold(k,pre(t[k]),k==='event'||k==='example'):'').join('')
}
