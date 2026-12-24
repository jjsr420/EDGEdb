'use strict';
const {chromium}=require('playwright');
const {pathToFileURL}=require('node:url');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true,args:['--disable-background-networking']});
 try{
  const page=await browser.newPage({offline:true,viewport:{width:1440,height:1080}});
  const errors=[];page.on('pageerror',e=>{errors.push(e.message);console.error(e.message)});
  const url=pathToFileURL(path.resolve('artifacts/EquipmentSelection.html')).href;
  for(const catalog of ['stock251','stock25'])for(const edition of ['ep1','base']){
   await page.goto('about:blank');
   await page.goto(url+'#catalog='+catalog+'&edition='+edition);
   await page.locator('#current').waitFor({timeout:15000});
   assert.equal(await page.locator('#detail h2').textContent(),'AttachmentSlots.PanamVehicleTurret');
   assert.equal(await page.locator('#list button').count(),20);
   assert.match(await page.locator('#detail').innerText(),/turret/);
   console.log(catalog,edition,'loaded');
   if(catalog==='stock251'&&edition==='ep1'){
    await require('./check-hud.cjs')(page);
    await page.screenshot({path:path.resolve('artifacts/EquipmentSelection.png')});
    const result=page.waitForEvent('download');await page.click('.hud-action');const out=JSON.parse(fs.readFileSync(await (await result).path(),'utf8'));
    assert.equal(out.key,'147178870363');assert.equal(out.uses.length,2);
    await page.fill('#q','WeaponRight');
    assert.ok((await page.locator('#list button').count())>=1);
    await page.click('#reset');
    await page.selectOption('#scope','Equipped characters');
    assert.match(await page.innerText('#page'),/5,280/);
    assert.match(await page.innerText('#detail'),/Equipment paths/);
    await page.click('#next');assert.match(await page.innerText('#page'),/^51/);
    await page.setViewportSize({width:320,height:800});
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=320));
    await page.setViewportSize({width:1440,height:1080});
   }
   await page.selectOption('#scope','Missing loot');
   assert.equal(await page.locator('#list button').count(),edition==='base'?21:14);
  }
  assert.deepEqual(errors,[]);
  console.log('Four caches, selection filters, source data, pagination, JSON export, HUD and mobile passed.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
