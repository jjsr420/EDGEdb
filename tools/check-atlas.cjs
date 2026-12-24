'use strict';
const {chromium}=require('playwright');
const path=require('node:path'),fs=require('node:fs'),assert=require('node:assert/strict');
const {pathToFileURL}=require('node:url');
const root=path.resolve(__dirname,'..');
const url=pathToFileURL(path.join(root,'artifacts/World.html')).href;
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true});
 try{
  const p=await browser.newPage({offline:true,viewport:{width:1400,height:960}});
  const errors=[];p.on('pageerror',e=>errors.push(e.message));
  await p.goto(url);await p.evaluate(()=>document.fonts.ready);
  assert.deepEqual(errors,[]);
  assert.equal(await p.innerText('#total'),'320,325');
  await require('./check-hud.cjs')(p);
  await p.screenshot({path:path.join(root,'artifacts/world-atlas.png'),fullPage:true});
  const src=await p.locator('#links a').first().getAttribute('href');
  assert(src.startsWith('http://127.0.0.1:8765/#catalog=stock251&'));
  assert(src.includes('worldEntry='));
  const [download]=await Promise.all([p.waitForEvent('download'),p.click('#download')]);
  const json=JSON.parse(fs.readFileSync(await download.path(),'utf8'));
  assert.equal(json.catalog,'stock251');assert(json.examples.length>0);
  const initial=await p.innerText('#coords');
  await p.focus('#map');await p.keyboard.press('ArrowLeft');
  assert.notEqual(initial,await p.innerText('#coords'));
  await p.click('#zoomIn');await p.click('#fit');await p.click('#center');
  await p.selectOption('#layer','0');assert.equal(await p.innerText('#total'),'15,453,410');
  await p.selectOption('#source','ep1');assert.equal(await p.innerText('#total'),'8,165,179');
  await p.selectOption('#build','0');assert.equal(await p.innerText('#total'),'8,164,479');
  await p.selectOption('#space','menu');assert.equal(await p.innerText('#total'),'850');
  await p.selectOption('#space','vehicles');assert.equal(await p.innerText('#total'),'682');
  for(const width of [1280,820,390,320]){
   await p.setViewportSize({width,height:800});
   assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth-window.innerWidth),0,'Overflow at '+width);
  }
  assert.deepEqual(errors,[]);
  console.log('Offline atlas passed dimensions, map selection, links, JSON, archive filters and build counts.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
