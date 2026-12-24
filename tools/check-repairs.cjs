'use strict';
const {chromium}=require('playwright');
const fs=require('node:fs'),path=require('node:path'),{pathToFileURL}=require('node:url'),assert=require('node:assert/strict');
const root=path.resolve(__dirname,'..'),report=require('../planning/repairs.json');
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true,args:['--disable-background-networking']});
 try{
  const page=await browser.newPage({offline:true,viewport:{width:1440,height:1000}});
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('request',r=>{if(/^http/.test(r.url()))errors.push(r.url())});
  await page.goto(pathToFileURL(path.join(root,'artifacts/Repairs.html')).href);
  await page.evaluate(()=>document.fonts.ready);
  await require('./check-hud.cjs')(page);
  async function download(button){
    const [d]=await Promise.all([page.waitForEvent('download'),button.click()]);
    return JSON.parse(fs.readFileSync(await d.path(),'utf8'));
  }
  for(const [cat,data] of Object.entries(report.catalogs)){
   await page.selectOption('#catalog',cat);
   for(const w of [1440,768,320]){
    await page.setViewportSize({width:w,height:870});
    for(const [name,s] of Object.entries(data.studies)){
      if(w>900)await page.locator('nav button[data-key="'+name+'"]').click();
      else await page.selectOption('#study',name);
      assert.equal(await page.textContent('#title'),s.title);
      assert.equal(await page.textContent('#summary'),s.summary);
      assert.ok(!await page.evaluate(()=>document.body.scrollWidth>window.innerWidth),cat+' '+name+' overflow '+w);
      assert.ok(fs.existsSync(path.join(root,'planning',s.source)));
    }
   }
   for(const [study,total] of Object.entries({trust:279,containers:60,fences:24,surfaces:135,text:280,donor:12,dispatch:102,writes:1205,timers:174,widgets:170,calls:63,placedloot:20,worldnames:382,prefabs:1089,resources:253,parents:179,handlers:22,loot:204,identity:cat==='stock251'?15:5})){
     await page.selectOption('#study',study);
     assert.equal(data.studies[study].entries.length,total);
     if(['trust','calls','widgets','writes'].includes(study)){
       const proof=page.locator('#dirRows .row').first();
       await proof.locator('summary').click();
       assert.ok(await proof.locator('details p').count()>0);
     }
     const first=data.studies[study].entries[0];
     await page.selectOption('#dirType',first.state);
     await page.fill('#dirSearch',first.key);
     const exportFile=await download(page.locator('#export'));
     assert.equal(exportFile.matches.length,1);
     assert.deepEqual(exportFile.matches[0],first);
     await page.fill('#dirSearch','unlikely-no-such-reference');assert.equal(await page.textContent('#dirCount'),'No matches');
   }
   await page.selectOption('#study','refs');
   const stats=data.studies.refs.counts,dialogue=data.studies.dialogue.counts,routes=data.studies.reach.counts;
   const trust=data.studies.trust.counts;
   for(const [mode,count] of Object.entries({bothBuilds:trust.common,oneBuild:trust.unique,exactOwner:trust.identical,
        changedOwner:trust.ownerMatch-trust.identical,withEvent:data.studies.events.counts.withEvent,noEvent:data.studies.events.counts.noEvent,all:stats.ids,map:stats.localeIds,mixed:stats.mixedLocale,
        speech:cat==='stock251'?1966:1971,directClip:dialogue.directIds,subtitle:dialogue.subtitleIds,strings:dialogue.allLines,
        cycle:data.studies.origins.counts.cycleStart,hasRoot:routes.reached,noRoot:routes.noWitness,quest:routes.questTargets,world:routes.worldTargets,sector:routes.sectorTargets,game:routes.gameTargets,ep1:routes.ep1Targets,base:routes.baseTargets,
        none:stats.lipIds-stats.localeIds,historic:data.studies.versions.counts.additional,archive:stats.dependencyIds,local:stats.localIds,other:stats.otherBuild})){
     await page.selectOption('#slice',mode);
     const text=await page.textContent('#count');
     assert.ok(count?text.endsWith('of '+count.toLocaleString('en-US')):text==='No matches',mode+' '+text);
   }
   for(const mode of ['directClip','strings','quest','speech','oneBuild','exactOwner','changedOwner','onlyLip','noEvent']){
     await page.selectOption('#slice',mode);
     const top=page.locator('#rows .row').first();
     await top.locator('summary').first().click();
     const trace=await download(top.locator('button.hud-action').first());
     assert.equal(trace.origin.steps.at(-1).target,trace.importId);
     if(mode==='onlyLip')assert.ok(trace.events.onlyLipsync>0);
     assert.equal(trace.provenance.identicalGapSlots,trace.owners.filter(o=>o.identicalGap).length);
     if(mode==='noEvent')assert.equal(trace.events.primaryLines+trace.events.additionalFields,0);
     if(mode==='oneBuild')assert.equal(trace.provenance.classification,'one build');
     if(mode==='exactOwner')assert.ok(trace.owners.some(o=>o.identicalGap && o.sharedGap));
     if(mode==='changedOwner')assert.equal(trace.provenance.classification,'same owner');
     if(mode==='directClip')assert.ok(trace.owners.some(o=>o.clips.some(c=>c.direct>0)));
     if(mode==='speech')assert.ok(trace.speech.example && trace.speech.unmatched>0);
     if(mode==='strings')assert.ok(trace.subtitle.lines>0 && trace.subtitle.located===trace.subtitle.lines);
     if(mode==='quest')assert.ok(trace.paths.some(p=>p.cohort==='quest' && p.steps.at(-1).target===trace.importId));
   }
   await page.selectOption('#slice','historic');
   const historical=page.locator('#rows .row').first();
   await historical.locator('summary').click();
   const h=await download(historical.locator('button.hud-action'));
   assert.ok(h.owners.some(x=>x.revised.some(v=>v.provider&&v.asset)));
   assert.ok(!h.owners.some(x=>x.actors.some(v=>v.present)));
   await page.selectOption('#slice','map');
   await page.click('#next');await page.click('#prev');
   const first=page.locator('#rows .row').first();
   const key=await first.locator('code.import-key').textContent();
   await page.fill('#q',key);
   const doc=await download(page.locator('#export'));
   assert.equal(doc.matches.length,1);
   assert.equal(doc.snapshot,data.snapshot);
   await first.locator('summary').click();
   const trace=await download(first.locator('button.hud-action'));
   assert.equal(trace.owners.length,doc.matches[0].slots);
   assert.deepEqual(trace.provenance,doc.matches[0].provenance);
   assert.equal(trace.owners.flatMap(x=>x.fields).length,doc.matches[0].fields);
   assert.ok(trace.owners.some(x=>x.actors.some(y=>y.present&&y.provider)));
   assert.ok(!await page.evaluate(()=>document.body.scrollWidth>window.innerWidth));
   await page.fill('#q','unlikely-no-such-reference');assert.equal(await page.textContent('#count'),'No matches');
   await page.fill('#q','');await page.selectOption('#slice','all');
   console.log(cat,Object.keys(data.studies).length,'studies, filters, field trace, exports, 320 to 1440px passed');
  }
  assert.deepEqual(errors,[]);
  const {spawn}=require('node:child_process'),{once}=require('node:events'),{createInterface}=require('node:readline');
  const child=spawn('python.exe',['-B','-c','from edgedb.service import server\nfrom edgedb.storage import HOME\nimport threading\nwith server(HOME,0) as server:\n threading.Thread(target=server.serve_forever,daemon=True).start()\n print(server.server_port,flush=True)\n input()\n server.shutdown()'],{cwd:root,windowsHide:true,stdio:['pipe','pipe','inherit']});
  const lines=createInterface({input:child.stdout});
  try{
   const [port]=await Promise.race([once(lines,'line'),once(child,'exit').then(()=>{throw Error('No server')})]);
   const live=await browser.newPage({viewport:{width:1080,height:850}});
   const origin='http://127.0.0.1:'+port;
   await live.route('**/*',route=>new URL(route.request().url()).origin===origin?route.continue():route.abort());
   await live.goto(origin+'/repairs#catalog=stock25&study=handlers');
   await require('./check-hud.cjs')(live);
   assert.equal(await live.textContent('#title'),report.catalogs.stock25.studies.handlers.title);
   const link=await live.locator('#source').evaluate(a=>a.href);
   assert.equal(new URL(link).origin,origin);
   await live.goto(link);
   const row=JSON.parse(await live.locator('body').innerText());
   assert.equal(row.evidence.counts.remainingBoundary,11);
   console.log('Local study link and pinned evidence passed');
  }finally{lines.close();child.stdin.end('\n');if(child.exitCode===null)await once(child,'exit');}
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
