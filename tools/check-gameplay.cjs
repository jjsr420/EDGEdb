'use strict';
const {chromium}=require('playwright');
const {spawn}=require('node:child_process'),{once}=require('node:events'),{createInterface}=require('node:readline');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{pathToFileURL}=require('node:url');
const root=path.resolve(__dirname,'..'), report=JSON.parse(fs.readFileSync(path.join(root,'planning','phase4.json')));
(async()=>{
 const child=spawn('python.exe',['-B','-c','from edgedb.service import server\nfrom edgedb.storage import HOME\nimport threading\nwith server(HOME,0) as s:\n threading.Thread(target=s.serve_forever,daemon=True).start()\n print(s.server_port,flush=True)\n input()\n s.shutdown()'],{cwd:root,windowsHide:true,stdio:['pipe','pipe','inherit']});
 const lines=createInterface({input:child.stdout});
 let browser;
 try {
 const [port]=await Promise.race([once(lines,'line'),once(child,'exit').then(()=>{throw Error('No test server')})]);
 browser=await chromium.launch({channel:'chrome',headless:true,args:['--disable-background-networking']});
 const ctx=await browser.newContext({offline:true,viewport:{width:1440,height:950}}),off=await ctx.newPage(),on=await browser.newPage(),errors=[];
 for(const p of [off,on]){p.on('pageerror',e=>{console.error(e.message);errors.push(e.message)});p.setDefaultTimeout(10000)}
 off.on('request',req=>{if(/^http/.test(req.url()))errors.push(req.url())});
 const resize=async p=>{
  for(const width of [320,390,840,1440]){
   await p.setViewportSize({width,height:950});
   assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth-innerWidth),0,'Page overflow '+p.url()+' '+width);
  }
 };
 const url='http://127.0.0.1:'+port;
 await off.goto(pathToFileURL(path.join(root,'artifacts','Gameplay.html')).href);
 await off.evaluate(()=>document.fonts.ready);
 assert.equal(await off.locator('h1 span').evaluate(e=>getComputedStyle(e).color),'rgb(252, 238, 10)');
 await off.screenshot({path:path.join(root,'artifacts','gameplay.png'),fullPage:true});
 for(const cat of ['stock251','stock25'])for(const edition of ['ep1','base']){
  const stock=report.catalogs[cat],snapshot=stock.records.editions[edition],example=stock.chain.editions[edition].example;
  const hash='#catalog='+cat+'&edition='+edition;
  await off.goto(off.url().split('#')[0]+hash);
  await off.waitForFunction(f=>document.querySelector('#fingerprint').innerText.includes(f),snapshot.sha.slice(0,16));
  const click=async (a,v)=>{const sel='[data-'+a+'="'+v+'"]';await off.click(sel);await off.waitForSelector(sel+'.on')};
  assert.equal(await off.locator('.gateCards .ok').count(),4);
  await resize(off);
  for(const [i,t] of stock.exit.editions[edition].trials.entries()){
   await off.click('[data-probe="'+i+'"]');
   await off.waitForSelector('[data-probe="'+i+'"].chosen');
   assert.ok((await off.locator('#decision').textContent()).includes(t.reason))
  }
  for(let i=1;i<7;i++){
   await click('panel',i);await resize(off);
   assert.ok(!/undefined|\[object Object\]|NaN/.test(await off.locator('#content').innerText()),'Unrendered view '+i);
   if([1,2,3,6].includes(i)){
    if(i===1){
     await off.fill('#phaseFilter','RTDB.SquadFenceBase');
     const evidence=await off.locator('#phaseRows').innerText();
     assert.match(evidence,/no record row/);assert.match(evidence,/Squads.DefensiveFence/);assert.match(evidence,/Squads.OffensiveFence/);
     const pairs=await off.locator('#squadFence tbody tr').evaluateAll(rows=>rows.map(row=>[...row.cells].slice(1,3).map(td=>td.innerText)));
     assert.deepEqual(pairs,[['0.0','0.0'],['1.0','1.0'],['3.0','3.0']]);
     await off.fill('#phaseFilter','');
    }
    const first=await off.locator('#phaseRows tbody tr').count();
    if(first===20){await off.click('#nextPage');await off.waitForFunction(()=>document.querySelector('#phasePages').textContent.includes('21–'));await off.click('#backPage')}
    await off.fill('#phaseFilter','___no_match_here___');
    assert.equal(await off.locator('#phaseRows tbody tr').count(),0);
    await off.fill('#phaseFilter','');
    assert.equal(await off.locator('#phaseRows tbody tr').count(),first);
   }
   if(i===3){await click('case',2);assert.equal(await off.locator('.badge.unknown').count(),1)}
  }
  const [receipt]=await Promise.all([off.waitForEvent('download'),off.click('#receipt')]);
  const proof=JSON.parse(fs.readFileSync(await receipt.path()));
  assert.equal(proof.verification.sha,snapshot.sha);assert.equal(proof.verification.trials.length,9);
  assert.deepEqual(proof.sources,report.verification);
  await click('tab','trace');
  for(const [i,t] of example.scenarios.entries()){
   await click('test',i);assert.equal(await off.locator('#trial .badge').textContent(),t.result);
  }
  for(const v of ['trace','records','scripts','conditions','review','browse']){
   await click('tab',v);await resize(off);
   if(v==='records'){await off.fill('#classFilter','gyroentry');assert.equal(await off.locator('#classes tbody tr').count(),1)}
   if(v==='conditions'){
    for(let i=0;i<8;i++)await click('example',i);
    await click('result',2);assert.equal(await off.locator('.badge').textContent(),'unknown');
   }
   if(v==='review'){
    await off.selectOption('#model','content');assert.equal(await off.locator('#copies .ok').count(),44);
    await off.selectOption('#model','expansion-first');assert.equal(await off.locator('#copies .ok').count(),42);
    for(let i=1;i<4;i++){await click('study',i);await resize(off)}
   }
  }
  await click('tab','investigate');
  for(let i=0;i<7;i++){
   await click('family',i);
   assert.ok((await off.locator('#content').innerText()).includes(stock.domains.editions[edition].examples[i].title.toUpperCase()));
   await resize(off);
  }
  if(cat==='stock251'&&edition==='ep1')await off.screenshot({path:path.join(root,'artifacts','gameplay-investigations.png'),fullPage:true});
  await click('area',1);await click('rule',2);await click('result',2);
  assert.equal(await off.locator('#content .badge').innerText(),'UNKNOWN');
  await resize(off);
  await click('area',2);await click('site',5);await resize(off);
  await click('area',3);await resize(off);await click('area',4);await resize(off);
  await click('missing',1);await off.fill('#gapFilter','Chimera');
  if(edition==='ep1')assert.ok(await off.locator('#gapList tbody tr').count()>0);
  await resize(off);
  await click('area',5);
  assert.equal(await off.inputValue('#statePick'),'sprint');
  assert.equal(await off.locator('#machinePick option').count(),33);
  assert.ok((await off.locator('main').innerText()).includes('minStickInputThreshold'));
  await resize(off);
  if(cat==='stock251'&&edition==='ep1')await off.screenshot({path:path.join(root,'artifacts','gameplay-states.png'),fullPage:true});
  await off.locator('.transit article:last-child a').filter({hasText:/^slide$/}).first().click();
  await off.waitForFunction(()=>document.querySelector('#statePick').value==='slide');
  await off.selectOption('#machinePick','HeavyWeapon');await off.selectOption('#statePick','safe');
  await off.waitForSelector('text=Fields outside this list',{state:'attached'});
  await click('area',6);await resize(off);
  assert.ok((await off.locator('#content').innerText()).includes('9.69 m'));
  await click('result',1);assert.equal(await off.locator('#content .badge').innerText(),'FALSE');
  await click('result',2);assert.equal(await off.locator('#content .badge').innerText(),'UNKNOWN');
  await click('area',7);await resize(off);await click('examplecase',3);await resize(off);
  await click('area',8);await resize(off);
  assert.ok((await off.locator('#perkCase').innerText()).includes(stock.perk.editions[edition].summary));
  await click('area',9);await resize(off);
  assert.ok((await off.locator('#content').innerText()).includes('Smasher'));
  await click('examplecase',3);await resize(off);
  await click('area',10);await resize(off);
  assert.equal(await off.locator('#diffList tbody tr').count(),80);
  await off.fill('#diffFilter','BaseStats.BonusRicochetDamage');
  assert.equal(await off.locator('#diffList tbody tr').count(),1);
  await off.selectOption('#diffMode','flat');
  assert.ok((await off.locator('#diffList').innerText()).includes('EquipOnPlayer'));
  await click('examplecase',4);await click('scriptcase',2);await resize(off);
  await click('area',11);await resize(off);
  assert.ok((await off.locator('#content').innerText()).includes('pushAnimEventOnEnter'));
  await click('examplecase',1);assert.ok((await off.locator('#content').innerText()).includes('skip'));
  await click('examplecase',4);await resize(off);
  await click('area',12);await click('rule',8);await click('result',2);await resize(off);
  assert.equal(await off.locator('#content .badge').innerText(),'UNKNOWN');
  await click('area',13);await resize(off);
  for(let i=1;i<5;i++){await click('examplecase',i);await resize(off)}
  await click('area',14);await resize(off);
  await off.fill('#fallbackFilter','ricochet');
  assert.ok(await off.locator('#fallbackList tbody tr').count()>0);
  const [download]=await Promise.all([off.waitForEvent('download'),off.click('#download')]);
  const json=JSON.parse(fs.readFileSync(await download.path()));
  assert.equal(json.records.sha,snapshot.sha);assert.equal(json.catalog,cat);
  const open=async(group,key='',q='',scenario='{}')=>{
   const tail='&view=browse&'+new URLSearchParams({group,key,q,scenario});
   const res=on.waitForResponse(r=>{const u=new URL(r.url());return u.pathname==='/api/gameplay'&&u.searchParams.get('group')===group&&u.searchParams.get('edition')===edition&&u.searchParams.get('catalog')===cat});
   await on.goto(url+'/gameplay'+hash+tail);
   const response=await res;
   assert.equal(response.status(),200,await response.text().then(t=>t.slice(0,150)));
   await on.waitForSelector('#answer section');await resize(on);
   return response.json();
  };
  let info=await open('record',example.item.id);assert.equal(info.record.name,example.item.name);assert.equal(info.actions[0].status.name,'BaseStatusEffect.KerenzikovsBoostSystemBuff');
  assert.equal((await open('flat',example.steps[0].flat)).fields[0].value,example.steps[0].value);
  const q=await open('queries');assert.equal(q.total,459);await open('query',q.rows[0].id);
  const res=await open('resource',snapshot.examples.multiple.key);assert.equal(res.providers.length,snapshot.examples.multiple.providers);
  const cond=stock.conditions.editions[edition].examples[0];
  await open('conditions','','Jackie');await open('condition',cond.id);
  assert.equal(await on.locator('#answer .badge').first().textContent(),'unknown');
  await on.fill('#scenario',JSON.stringify(cond.scenario));await on.click('#search button');await on.waitForSelector('#answer .badge.true');
  const trial=await open('chain','','',JSON.stringify(example.scenarios[1].scenario));assert.equal(trial.result,'false');
  const call=stock.scripts.examples.virtual;
  await open('symbols','','ApplyStatusEffectEffector');
  const sym=await open('symbol',call.src);
  assert.equal(sym.calls.find(a=>a.at===call.at).candidates.length,2);
  await open('loose');await open('records','','gyroentry');
  await on.locator('[data-offset="25"]').first().click();
  await on.waitForSelector('#answer [data-offset="50"]');
  const exampleRoot=stock.domains.editions[edition].examples[4].item;
  const domains=await open('domains','','Panam');assert.ok(domains.total>0);
  const pathData=await open('domain',exampleRoot.id);assert.equal(pathData.item.name,exampleRoot.name);
  const direct=await open('dispatch',stock.dispatch.examples[0].src);
  assert.equal(direct.sites.find(t=>t.at===stock.dispatch.examples[0].at).retained,1);
  const available=await open('fields','','NewPerkLevelData');
  assert.ok(available.total>=5);
  const group=await open('prefix','91068214685');
  assert.equal(group.total,5);assert.equal(group.fields[0].nameEvidence.state,'no record');
  const extra=stock.rules.editions[edition].examples[0];
  const replay=await open('condition',extra.id,'',JSON.stringify(extra.scenario));
  assert.equal(replay.result,'true');
  const machines=await open('machines');assert.equal(machines.total,33);
  const state=await open('state','playerStateMachineLocomotion.sprint');
  assert.ok(state.rows[0].state.targets.some(t=>t.basis==='alias'&&t.states.length>=2));
  const roles=await open('ownership','','RTDB.NewPerkLevelData');
  assert.equal(roles.total,5);
  const ctx=await open('context',stock.context.examples[0].id);
  assert.ok(ctx.totals.contexts>0);
  const uses=await open('consumers');assert.equal(uses.total,stock.consumers.editions[edition].counts.resourceIDs);
  const consumer=await open('consumer',stock.consumers.editions[edition].examples[0].key);
  assert.equal(consumer.asset.characters,edition==='base'?2162:3233);
  const selection=on.waitForResponse(r=>r.url().includes('/api/gameplay?')&&new URL(r.url()).searchParams.get('kind')==='selection');
  await on.locator('#answer a').filter({hasText:/^selection$/}).first().click();
  assert.equal((await (await selection).json()).total,consumer.asset.roots);
  await on.waitForFunction(()=>document.querySelector('#answer details summary')?.textContent.includes('Requesting')&&location.hash.includes('kind=selection'));
  await on.waitForSelector('#answer section');
  assert.equal((await open('changes')).total,edition==='base'?556:559);
  const old=await open('change','Character.mq062_ncpd_guard_mb_defender');assert.equal(old.item.fields,5);
  assert.ok((await open('differences','','BonusRicochetDamage')).total>0);
  const fx=await open('lifecycle','playerStateMachineLocomotion.slide');
  assert.ok(fx.rows[0].animation.some(x=>x.gate?.outcome==='pass'));
  const ex=await open('execution',stock.execution.examples[0].id);
  assert.ok(ex.chains.length);
  const fb=await open('fallbacks');assert.equal(fb.total,uses.total);
  const fbItem=await open('fallback',fb.rows[0].key);assert.equal(fbItem.asset.state,fb.rows[0].state);
  const exc=stock.fallbacks.phase3.examples[0];
  const watch=on.waitForResponse(r=>r.url().includes('/api/gameplay?'));
  await on.goto(url+'/gameplay'+hash+'&view=browse&'+new URLSearchParams({group:'exception',kind:exc.kind,key:exc.key}));
  assert.equal((await (await watch).json()).key,exc.key);
  await on.waitForSelector('#answer section');await resize(on);
  assert.ok((await open('depots','','player')).total>0);
  const exit=await open('exit');assert.equal(exit.verification.checks.length,4);
  const named=await open('spellings');assert.equal(named.total,snapshot.counts.unnamedRecords);
  const inferred=await open('record',named.rows[0].id);
  assert.deepEqual(inferred.spellingEvidence,named.rows[0]);assert.ok(!inferred.record.name);
  const absent=await open('record','RTDB.NewPerkLevelData');
  assert.ok(absent.record.missing);assert.equal(absent.comparison.ties,14);
  const list=await open('resolutions');assert.equal(list.total,stock.resolution.editions[edition].counts.ids);
  const rt=await open('resolution','RTDB.NewPerkLevelData');assert.equal(rt.rows[0].ties,14);
  const clash=await open('collisions');assert.ok(clash.total>2000);
  assert.equal((await open('collision',clash.rows[0].flat)).total,1);
  const pending=await open('unmodelled');assert.equal(pending.total,stock.predicates.editions[edition].counts.remainingBoundary);
  const rxs=await open('receivers');assert.equal(rxs.total,3394);
  const rx=await open('receiver',call.src);assert.equal(rx.function.id,call.src);
  const site=await open('receiverSite',call.at);assert.equal(site.targets.length,2);
  const excluded=await open('exclusions');assert.equal(excluded.total,stock.exclusions.counts.sites);
  assert.ok((await open('exclusion',excluded.rows[0].at)).rows[0].excluded.length>0);
  const ps=await open('providers');assert.equal(ps.total,fb.total);
  assert.equal((await open('provider',ps.rows[0].key)).key,ps.rows[0].key);
  assert.equal((await open('resource',ps.rows[0].key)).providerEvidence.name,ps.rows[0].name);
  const obj=stock.providers.physical.examples[0];
  assert.equal((await open('physical',obj.key)).key,obj.key);
  console.log(cat,edition,'passed offline and local views, exports, 47 API operations and 320–1440px');
 }
 assert.deepEqual(errors,[]);
 }finally{
  if(browser)await browser.close();lines.close();child.stdin.end('\n');if(child.exitCode===null)await once(child,'exit');
 }
})().catch(e=>{console.error(e);process.exitCode=1});
