'use strict';
const {chromium}=require('playwright');
const {spawn}=require('node:child_process'),{once}=require('node:events');
const {createInterface}=require('node:readline');
const path=require('node:path'),fs=require('node:fs'),assert=require('node:assert/strict');
const root=path.resolve(__dirname,'..');
(async()=>{
 const child=spawn('python.exe',['-B','-c',
    'from edgedb.service import server\nfrom edgedb.storage import HOME\nimport threading\n'+
    'with server(HOME,0) as s:\n threading.Thread(target=s.serve_forever,daemon=True).start()\n'+
    ' print(s.server_port,flush=True)\n input()\n s.shutdown()'],
    {cwd:root,windowsHide:true,stdio:['pipe','pipe','inherit']});
 const lines=createInterface({input:child.stdout});
 let browser;
 try{
  const [port]=await Promise.race([once(lines,'line'),once(child,'exit').then(()=>{throw Error('Port unavailable')})]);
  assert.match(port,/^\d+$/);
  const base='http://127.0.0.1:'+port+'/';
  browser=await chromium.launch({channel:'chrome',headless:true,args:['--disable-background-networking']});
  const p=await browser.newPage({viewport:{width:1440,height:1024}});
  p.setDefaultTimeout(30000);
  const errors=[];p.on('pageerror',e=>errors.push(e.message));
  const visit=async(f,group)=>{
   const [r]=await Promise.all([p.waitForResponse(r=>r.url().includes('/api/impact?')),f()]);
   const d=await r.json();assert.equal(d.group,group,JSON.stringify(d.error));assert(d.rows.length);
   await p.locator('#list button').first().waitFor();
   await p.waitForFunction(t=>document.querySelector('#state').textContent.includes(t),d.title);
   assert.equal(await p.locator('#list button').count(),d.rows.length);
   return d;
  };
  const btn=(t)=>p.locator('#detail button').filter({hasText:t}).first().click();
  const save=async id=>{
    const [dl]=await Promise.all([p.waitForEvent('download'),p.click(id)]);
    return fs.readFileSync(await dl.path(),'utf8');
  };
  for(const cat of ['stock251','stock25']){
    await p.goto(base+'#catalog='+cat);
    await p.waitForSelector('#impactOpen');
    const one=await visit(()=>p.click('#impactOpen'),'choices');
    assert.equal(one.catalog,cat);await require('./check-hud.cjs')(p);
    assert.equal(one.rows[0].name,'vendors_ma_vendor_ma_05');
    const two=await visit(()=>btn('Open vendor_ma_05'),'components');
    assert.equal(two.rows[0].chunk,97);
    const i=two.rows.findIndex(v=>v.mesh==='depot:17550195990415026491');
    assert(i>=0);await p.locator('#list button').nth(i).click();
    const three=await visit(()=>btn('Mesh materials'),'materials');
    assert.equal(three.rows[0].lookName,'01_ca_pale');
    assert(three.rows[0].layers.some(x=>x.repeatedNames.includes('Albedo')));
    if(cat==='stock251')await p.screenshot({path:path.join(root,'artifacts','impact.png')});
    assert.equal(await save('#text'),three.report);
    assert.deepEqual(JSON.parse(await save('#json')),three);
    const four=await visit(()=>btn('Albedo'),'sources');
    assert.equal(four.key,'depot:16647747627879665183');
    if(four.nextOffset){
      const second=await visit(()=>p.click('#next'),'sources');
      assert.equal(second.offset,four.nextOffset);await visit(()=>p.click('#prev'),'sources');
    }
    for(const [n,g] of [[3,'overrides'],[4,'skinning'],[5,'sectors'],[6,'cooked']]){
      await visit(()=>p.locator('#samples button').nth(n).click(),g);
    }
    await p.click('#detail a.link');
    await p.waitForSelector('#worldDetail[data-index]');
    await visit(()=>p.goto(base+'impact#catalog='+cat+'&key=6983223067121973451&group=attachments'),'attachments');
    for(const w of [1280,820,390,320]){
      await p.setViewportSize({width:w,height:880});
      assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth-window.innerWidth),0,'overflow '+w);
    }
    await p.setViewportSize({width:1440,height:1024});
    assert.deepEqual(errors,[]);console.log(cat,'passed variant → component → named material → texture, examples, source jumps, downloads and mobile');
  }
 }finally{child.stdin.end('\n');lines.close();if(browser)await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
