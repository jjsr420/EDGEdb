'use strict';
const {chromium}=require('playwright');
const {pathToFileURL}=require('node:url');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const root=path.resolve(__dirname,'..');
const meta=JSON.parse(fs.readFileSync(path.join(root,'planning/traffic-analysis.json'),'utf8'));
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true});
 try{
  const p=await browser.newPage({offline:true,viewport:{width:1380,height:980}});
  const errors=[];p.on('pageerror',e=>errors.push(e.message));
  await p.goto(pathToFileURL(path.join(root,'artifacts/Traffic.html')).href);
  await p.waitForSelector('#list button');
  await require('./check-hud.cjs')(p);
  for (const id of ['stock251','stock25']){
    const expected=meta.catalogs[id];
    if(id==='stock25'){
      await p.selectOption('#build',id);await p.waitForSelector('#list button');
    }
    assert.match(await p.innerText('#count'),/31,548/);
    await p.click('#next');assert.match(await p.innerText('#count'),/9–16/);
    await p.click('#prev');
    await p.fill('#q','4204174337535352649');
    const src=await p.locator('#uses a').first().getAttribute('href');
    const params=new URLSearchParams(new URL(src).hash.slice(1));
    assert.equal(params.get('catalog'),id);
    assert.equal(params.get('structureSnapshot'),expected.snapshot);
    assert.equal(params.get('worldGroup'),'tails');
    const [d]=await Promise.all([p.waitForEvent('download'),p.click('#save')]);
    const saved=JSON.parse(fs.readFileSync(await d.path(),'utf8'));
    assert.equal(saved.trace.id,'4204174337535352649');
    assert.equal(saved.snapshot,expected.snapshot);
    assert.equal(Number(params.get('worldEntry')),saved.trace.uses[0].handleRecord);
    assert(saved.trace.uses[0].pair.complementAt1mm);
    await p.fill('#q','');
    for(const [filter,total] of [['missing',14],['unplaced',4],['duplicate',expected.counts.placedIdsMultiple]]) {
      await p.selectOption('#filter',filter);
      assert((await p.innerText('#count')).endsWith(total.toLocaleString('en-US')));
    }
    await p.selectOption('#filter','gap');
    assert((await p.innerText('#lane')).includes('exceeds'));
    await p.selectOption('#filter','single');
    assert((await p.innerText('#lane')).includes('No opposite'));
    await p.selectOption('#filter','all');
  }
  await p.selectOption('#build','stock251');
  await p.waitForSelector('#list button');
  await p.mouse.move(0,0);
  await p.locator('#build').blur();
  await p.screenshot({path:path.join(root,'artifacts/traffic.png'),fullPage:true});
  for(const width of [1200,810,390,320]){
   await p.setViewportSize({width,height:800});
   await p.selectOption('#filter','unplaced');
   assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth-window.innerWidth),0,'Overflow at '+width);
  }
  await p.goto(pathToFileURL(path.join(root,'artifacts/Traffic.html')).href+'#catalog=stock25');
  await p.reload();
  await p.waitForSelector('#list button');
  assert.equal(await p.inputValue('#build'),'stock25');
  assert((await p.locator('#uses a').first().getAttribute('href')).includes('#catalog=stock25&'));
  assert.deepEqual(errors,[]);
  console.log('Offline traffic checks passed both catalogs, links, filter counts, pagination, download and HUD.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
