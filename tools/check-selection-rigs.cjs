'use strict';
const {chromium}=require('playwright'),fs=require('node:fs'),path=require('node:path');
const {pathToFileURL}=require('node:url'),assert=require('node:assert/strict');
const root=path.resolve(__dirname,'..');
const summary=JSON.parse(fs.readFileSync(path.join(root,'planning/selection-rigs.json'),'utf8'));
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true,args:['--disable-background-networking']});
 try{
  const p=await browser.newPage({offline:true,viewport:{width:1390,height:985}});
  const errors=[];p.on('pageerror',e=>errors.push(e.message));p.setDefaultTimeout(18000);
  const url=pathToFileURL(path.join(root,'artifacts/RigSelection.html')).href;
  for(const id of ['stock251','stock25']){
    await p.goto(url+'#catalog='+id);await p.reload();
    await p.waitForSelector('#host');await require('./check-hud.cjs')(p);
    assert.equal(await p.inputValue('#build'),id);
    assert.match(await p.innerText('#count'),/of 199$/);
    const params=new URLSearchParams(new URL(await p.locator('#detail a').first().getAttribute('href')).hash.slice(1));
    assert.equal(params.get('catalog'),id);assert.equal(params.get('group'),'components');
    assert.match(params.get('key'),/^depot:\d+$/);
    if(id==='stock251')await p.screenshot({path:path.join(root,'artifacts/rig-selection.png'),fullPage:true});
    await p.selectOption('#host',{index:1});
    await p.click('#next');await p.waitForSelector('#host');assert.match(await p.innerText('#count'),/8–14/);
    await p.selectOption('#prevState','no identified rig');await p.selectOption('#result','all hosts');
    await p.waitForSelector('#host');assert.match(await p.innerText('#count'),/of 5,593$/);
    assert((await p.innerText('#trace')).toLowerCase().includes('animation set'));
    const [download]=await Promise.all([p.waitForEvent('download'),p.click('#save')]);
    const d=JSON.parse(fs.readFileSync(await download.path(),'utf8'));
    assert.equal(d.snapshot,summary.catalogs[id].snapshot);assert.equal(d.route.hosts,d.variants.length);
    assert.equal(d.route.complete,d.route.hosts);assert(d.geometry.checked);
    assert(Object.keys(d.animations).length>0);
    await p.selectOption('#result','weighted names missing');await p.waitForSelector('#host');
    assert.match(await p.innerText('#count'),/of 10$/);
    await p.selectOption('#prevState','');await p.selectOption('#result','unverified weights');await p.waitForSelector('#host');
    assert((await p.innerText('#detail')).includes('Weights withheld'));
    await p.selectOption('#result','');await p.waitForSelector('#save:enabled');
    assert((await p.innerText('#count')).endsWith(summary.catalogs[id].counts.routes.toLocaleString('en-US')));
    await p.fill('#q','#'+d.route.routeId);await p.waitForFunction(()=>document.getElementById('count').textContent.endsWith('of 1'));
    await p.waitForSelector('#host');
    for(const width of [1200,810,390,320]){
      await p.setViewportSize({width,height:800});
      assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth-window.innerWidth),0,'Overflow '+width);
    }
    await p.setViewportSize({width:1390,height:985});
    console.log('Checked',id);
  }
  assert.deepEqual(errors,[]);
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
