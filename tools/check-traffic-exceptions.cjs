'use strict';
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require('playwright'),{pathToFileURL}=require('node:url');
const root=path.resolve(__dirname,'..');
const data=JSON.parse(fs.readFileSync(path.join(root,'artifacts/traffic-exceptions.json'),'utf8'));
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true,args:['--disable-background-networking']});
 try{
  const p=await browser.newPage({offline:true,viewport:{width:1380,height:980}});
  const errors=[];p.on('pageerror',e=>errors.push(e.message));p.setDefaultTimeout(4000);
  const file=pathToFileURL(path.join(root,'artifacts/TrafficExceptions.html')).href;
  await p.goto(file);
  await p.waitForSelector('#list button');await require('./check-hud.cjs')(p);
  await p.screenshot({path:path.join(root,'artifacts/traffic-exceptions.png'),fullPage:true});
  for(const id of ['stock251','stock25']){
    const c=data.catalogs[id];
    await p.selectOption('#build',id);await p.selectOption('#filter','pairs');
    await p.click('#next');assert.match(await p.innerText('#total'),/8–14/);
    await p.click('#prev');
    await p.fill('#q',c.pairs[0].globalNodeId);
    const params=new URLSearchParams(new URL(await p.locator('#detail a').first().getAttribute('href')).hash.slice(1));
    assert.equal(params.get('catalog'),id);assert.equal(params.get('structureSnapshot'),c.snapshot);
    assert.equal(+params.get('worldEntry'),c.pairs[0].forward.handleRecord);
    assert.equal(params.get('worldGroup'),'tails');
    const download=async key=>{
     const [d]=await Promise.all([p.waitForEvent('download'),p.click('#'+key)]);
     return fs.readFileSync(await d.path(),'utf8')
    };
    assert.deepEqual(JSON.parse(await download('save')).record,c.pairs[0]);
    assert((await download('txt')).includes(c.pairs[0].globalNodeId));
    await p.fill('#q','nonsense');assert.equal(await p.isVisible('#result'),false);await p.fill('#q','');
    for(const [f,count] of Object.entries({length:265,anchor:64,both:2,pairs:331,singles:574,kabuki:4,resources:5,zero:1})){
      await p.selectOption('#filter',f);assert((await p.innerText('#total')).endsWith('of '+count));
      assert(await p.isVisible('#detail a:first-of-type'));
      for(const width of [1100,810,390,320]){
       await p.setViewportSize({width,height:800});
       assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth-window.innerWidth),0,f+' overflow at '+width);
      }
      await p.setViewportSize({width:1380,height:980});
    }
  }
  await p.goto(file+'#catalog=stock25');await p.reload();assert.equal(await p.inputValue('#build'),'stock25');
  assert.deepEqual(errors,[]);console.log('Traffic exception UI verified on both builds, all groups, HUD, exports, links and mobile layouts.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
