'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {pathToFileURL}=require('node:url'),{chromium}=require('playwright');
const {spawn}=require('node:child_process'),{once}=require('node:events'),{createInterface}=require('node:readline');
const root=path.resolve(__dirname,'..'),file=n=>path.join(root,'artifacts',n);
const data=JSON.parse(fs.readFileSync(path.join(root,'planning','phase3.json')));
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
  for(const cat of ['stock251','stock25']){
   const url=pathToFileURL(file('Phase3.html')).href+'#catalog='+cat;
   await p.goto(url);await p.waitForSelector('article');
   await require('./check-hud.cjs')(p);assert.deepEqual(errors,[]);
   assert.equal(await p.inputValue('#build'),cat);
   assert.equal(await p.locator('article').count(),6);
   if(cat==='stock251')await p.screenshot({path:file('phase3.png'),fullPage:true});
   await resize(p);
   const [dl]=await Promise.all([p.waitForEvent('download'),p.click('#download')]);
   const json=JSON.parse(fs.readFileSync(await dl.path(),'utf8'));
   assert.deepEqual(json,{...Object.fromEntries(Object.entries(data).filter(([k])=>k!=='catalogs')),catalog:cat,...data.catalogs[cat]});
   for(const [name,reader] of Object.entries(data.readers)){
    const dest=await p.locator('#'+name+' .action a').evaluate(a=>a.href);
    assert.equal(dest,pathToFileURL(file(reader+'.html')).href+'#catalog='+cat);
    const tab=await ctx.newPage();tab.on('pageerror',e=>errors.push(e.message));await tab.goto(dest);
    await require('./check-hud.cjs')(tab);
    assert.equal(await tab.inputValue('#build'),cat);
    await tab.close()
   }
   for(const name of ['components','rigs','materials']){
    await p.click('#'+name+' .action a');await p.waitForSelector('.source');
    await resize(p);
    if(name==='components'){
     const body=await p.locator('#drill').innerText();
     assert(body.includes('AttachmentSlots.WeaponRight') && body.includes('147178870363'))
    }
    if(name==='materials'){
     assert.equal(await p.locator('#copies details').count(),179);
     await p.fill('#copies input','cyberware__03.mi');assert.equal(await p.locator('#copies details').count(),2);
     await p.click('#copies summary');assert(await p.locator('#copies .provider').count()>=2);
     await resize(p)
    }
    const urls=await p.locator('.source').evaluateAll(links=>links.map(a=>a.href));
    const cases=data.catalogs[cat].cases[name];assert.equal(urls.length,cases.length);
    for(const [i,u] of urls.entries()){
     const [res]=await Promise.all([live.waitForResponse(v=>v.url().includes('/api/impact?')),live.goto(u)]);
     assert.equal(res.status(),200,u);const a=await res.json();
     const expected=cases[i],ix=expected.query.focus;
     assert.equal(a.catalog,cat);assert.deepEqual(a.rows[ix],expected.record);
     await live.waitForFunction(n=>document.querySelectorAll('#list button')[n]?.getAttribute('aria-current')==='true',ix);
     assert.equal(await live.locator('#detail h2').textContent(),expected.record.label);
     await resize(live)
    }
    await p.click('.back');await p.waitForSelector('article')
   }
   assert.deepEqual(errors,[]);
   console.log(cat,'passed EDGE HUD, 6 studies, JSON, 179 parent IDs, 10 exact source links, 320–1480px');
   if(cat==='stock251'){await p.selectOption('#build','stock25');await p.waitForFunction(()=>location.hash.includes('stock25&'))}
  }
 }finally{child.stdin.end('\n');lines.close();if(browser)await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
