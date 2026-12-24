'use strict';
// Compare the browser download against live receipts, including their digests.
const assert=require('node:assert/strict');
const {createHash}=require('node:crypto');
const fs=require('node:fs'),path=require('node:path');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
const root=path.resolve(__dirname,'..');
const url=pathToFileURL(path.join(root,'artifacts','Investigations.html')).href;
const current=JSON.parse(fs.readFileSync(path.join(root,'.local/structures/current.json'),'utf8'));
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true,args:['--disable-background-networking']});
 try{
   const context=await browser.newContext({offline:true,viewport:{width:1400,height:900}});
   const p=await context.newPage();
   const errors=[],requests=[];
   p.on('pageerror',e=>errors.push(e.message));
   p.on('request',r=>{if(/^https?:/.test(r.url()))requests.push(r.url());});
   await p.goto(url);
   await require('./check-hud.cjs')(p);
   assert.deepEqual(errors,[]);
   assert.equal(await p.inputValue('#build'),'stock251');
   if(!process.argv.includes('--no-capture'))await p.screenshot({path:path.join(root,'artifacts','investigations.png'),fullPage:true});
   const ids=new Set(require('../planning/classifications.json').resources.map(r=>r.key));
   const names={traffic:'traffic-analysis',world:'world-resolution',animation:'animation-analysis',impact:'impact'};
   for(const id of ['stock251','stock25']){
     await p.selectOption('#build',id);
     assert.equal(await p.locator('#classified').isVisible(),id==='stock251');
     const keys=await p.locator('#classified a[href^="Classifications.html#q="]').evaluateAll(links=>links.map(a=>new URLSearchParams(a.hash.slice(1)).get('q')));
     assert.equal(new Set(keys).size,id==='stock251'?13:0);
     for(const key of keys)assert(ids.has(key),key);
     if(id==='stock251')await p.locator('#classified summary').click();
     const [download]=await Promise.all([p.waitForEvent('download'),p.click('#download')]);
     const json=JSON.parse(fs.readFileSync(await download.path(),'utf8'));
     assert.equal(json.catalog,id);
     assert.equal(json.snapshot,current.catalogs[id].snapshot);
     assert.equal(json.generation,current.generation);
     assert.equal(await p.locator('article').count(),4);
     for(const [name,stem] of Object.entries(names)){
       const raw=fs.readFileSync(path.join(root,'planning',stem+'.json'));
       const receipt=JSON.parse(raw);
       assert.equal(createHash('sha256').update(raw).digest('hex'),json.receiptHashes[name]);
       assert.deepEqual(json[name].counts||json[name].externalPoints,
                        receipt.catalogs[id].counts||receipt.catalogs[id].externalPoints);
       assert.equal(await p.locator('#'+name+' .fact').count(),3);
       const link=new URL(await p.locator('#'+name+'Link').evaluate(a=>a.href));
       assert.equal(new URLSearchParams(link.hash.slice(1)).get('catalog'),id);
       if(name==='impact')assert.equal(link.origin+link.pathname,'http://127.0.0.1:8765/impact');
       else{
         assert.equal(link.protocol,'file:');
         assert(fs.existsSync(require('node:url').fileURLToPath(link)));
         if(name!=='traffic')assert.equal(new URLSearchParams(link.hash.slice(1)).get('tab'),name);
         const dest=await p.context().newPage();
         try {
           dest.on('pageerror',e=>errors.push(e.message));
           await dest.goto(link.href);
           assert.equal(await dest.inputValue('#build'),id);
           if(name!=='traffic')assert.equal(await dest.locator('#'+name).getAttribute('aria-pressed'),'true');
         } finally { await dest.close() }
       }
     }
     for(const w of [1400,980,820,390,320]){
       await p.setViewportSize({width:w,height:840});
       assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth-window.innerWidth),0,'Page overflow '+w);
       assert.deepEqual(await p.evaluate(()=>[...document.querySelectorAll('.fact,article,.head')].filter(el=>el.scrollWidth>el.clientWidth+1).map(el=>el.innerText)),[],'Panel overflow '+w);
     }
     if(await p.locator('#comparison').getAttribute('open')===null)await p.locator('#comparison summary').click();
     assert(await p.locator('#counts tr').count()>35);
     assert.doesNotMatch(await p.innerText('body'),/NaN|undefined|\[object Object\]/);
     await p.locator('#comparison summary').click();
   }
   await p.goto(url+'#catalog=stock25');await p.reload();
   assert.equal(await p.inputValue('#build'),'stock25');
   assert.deepEqual(errors,[]);assert.deepEqual(requests,[]);
   console.log('Both builds passed offline dashboard checks, downloads, source hashes, routing and HUD across five widths.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
