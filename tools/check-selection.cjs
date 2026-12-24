'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {pathToFileURL}=require('node:url'),{chromium}=require('playwright');
const {spawn}=require('node:child_process'),{once}=require('node:events'),{createInterface}=require('node:readline');
const root=path.resolve(__dirname,'..'),file=n=>path.join(root,'artifacts',n);
const data=JSON.parse(fs.readFileSync(path.join(root,'planning','selection.json')));
(async()=>{
 const child=spawn('python.exe',['-B','-c','from edgedb.service import server\nfrom edgedb.storage import HOME\nimport threading\nwith server(HOME,8765) as s:\n threading.Thread(target=s.serve_forever,daemon=True).start()\n print(s.server_port,flush=True)\n input()\n s.shutdown()'],{cwd:root,windowsHide:true,stdio:['pipe','pipe','inherit']});
 const lines=createInterface({input:child.stdout});
 let browser;
 try{
  const [port]=await Promise.race([once(lines,'line'),once(child,'exit').then(()=>{throw Error('No test server')})]);
  assert.equal(port,'8765');
  browser=await chromium.launch({channel:'chrome',headless:true,args:['--disable-background-networking']});
  const ctx=await browser.newContext({offline:true,viewport:{width:1480,height:960}}),p=await ctx.newPage();
  const live=await browser.newPage({viewport:{width:1220,height:930}}),errors=[];
  for(const tab of [p,live]){tab.on('pageerror',e=>errors.push(e.message));tab.setDefaultTimeout(10000)}
  p.on('request',r=>{if(/^https?:/.test(r.url()))errors.push(r.url())});
  const resize=async tab=>{
   for(const width of [1280,1030,820,390,320]){
    await tab.setViewportSize({width,height:900});
    const overflow=await tab.evaluate(()=>document.documentElement.scrollWidth-innerWidth);
    assert.equal(overflow,0,'Overflow '+width+' px '+tab.url());
   }
   await tab.setViewportSize({width:1480,height:960})
  };
const visit=async url=>{
   const [response]=await Promise.all([live.waitForResponse(r=>r.url().includes('/api/impact?')),live.goto(url)]);
   assert(response.ok(),url);const record=await response.json();
   assert(record.rows.length,url);
   const ix=Number(new URL(url).hash.match(/focus=(\d+)/)?.[1]||0);
   await live.waitForFunction(i=>document.querySelectorAll('#list button')[i]?.getAttribute('aria-current')==='true',ix);
   return record.rows[ix]
  };
  for(const cat of ['stock251','stock25']){
   const url=pathToFileURL(file('Selection.html')).href+'#catalog='+cat;
   await p.goto(url);await p.waitForSelector('article');
   await require('./check-hud.cjs')(p);assert.deepEqual(errors,[]);
   assert.equal(await p.inputValue('#build'),cat);
   assert.equal(await p.locator('article').count(),6);
   if(cat==='stock251')await p.screenshot({path:file('selection.png'),fullPage:true});
   await resize(p);
   const [dl]=await Promise.all([p.waitForEvent('download'),p.click('#download')]);
   assert.deepEqual(JSON.parse(fs.readFileSync(await dl.path(),'utf8')),{...Object.fromEntries(Object.entries(data).filter(([k])=>k!=='catalogs')),catalog:cat,...data.catalogs[cat]});
   for(const [name,reader] of Object.entries(data.readers)){
    const dest=await p.locator('#'+name+' .action a').evaluate(a=>a.href);
    assert.equal(dest,pathToFileURL(file(reader+'.html')).href+'#catalog='+cat);
    const tab=await ctx.newPage();tab.on('pageerror',e=>errors.push(e.message));await tab.goto(dest);
    await require('./check-hud.cjs')(tab);
    assert.equal(new URL(tab.url()).hash.includes(cat),true);await tab.close();
   }
   await p.click('#materials .action a');await p.waitForSelector('#compare details');
   assert.equal(await p.locator('#compare details').count(),44);
   await p.fill('#compare input','cyberware__03.mi');assert.equal(await p.locator('#compare details').count(),2);
   await p.locator('#compare summary').first().click();
   const copy=await visit(await p.locator('#compare .opt a').first().evaluate(a=>a.href));
   assert(copy.parentDifferences.length);
   await resize(p);await p.click('.back');
   await p.click('#visibility .action a');await p.waitForSelector('#shadow');
   for(const [mode,totals] of Object.entries(data.catalogs[cat].shadows.modes)){
    await p.selectOption('#shadow',mode);
    assert.equal(await p.locator('#shadow').evaluate(e=>e.closest('section').querySelectorAll('.measure').length),Object.keys(totals).length)
   }
   await resize(p);
   const sector=await visit(await p.locator('.worldLink').evaluate(a=>a.href));
   assert.equal(sector.chunk,data.catalogs[cat].world.examples.differentGlobal.chunk);
   assert(sector.worldVisibility.some(x=>x.field==='castShadows'));
   await p.click('.back');await p.click('#exit .action a');await p.waitForSelector('#variant');
   assert.equal(await p.locator('details').count(),38);
   await p.locator('details summary').first().click();await resize(p);
   await p.fill('#variant','nothing_here');assert.equal(await p.locator('details').count(),0);
   await p.fill('#variant','');assert.equal(await p.locator('details').count(),38);
   for(const href of await p.locator('a.route').evaluateAll(nodes=>nodes.map(a=>a.href))){
    const row=await visit(href);
    const group=new URLSearchParams(new URL(href).hash.slice(1)).get('group');
    assert.equal(group,row.classification);assert.equal(await live.locator('#modes button').count(),5);
    await resize(live);
   }
   const turret=await visit('http://127.0.0.1:8765/impact#catalog='+cat+'&key=3843054550470175322&group=equipment');
   assert.equal(turret.definitions.length,2);assert(turret.definitions.every(r=>r.entitySlotName==='turret'&&r.hits[0][2]==='turret_neck'));
   await p.click('.back');assert.deepEqual(errors,[]);
   console.log(cat,'passed 5 readers, 4 checks, EDGE HUD, build JSON, filters, geometry and live texture classifications, 320–1480 px')
  }
 }finally{child.stdin.end('\n');lines.close();if(browser)await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
