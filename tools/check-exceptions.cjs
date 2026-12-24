'use strict';
// Validate the private reader from disk and test exact selected rows via loopback.
const assert=require('node:assert/strict');
const path=require('node:path'),fs=require('node:fs'),{pathToFileURL}=require('node:url');
const {chromium}=require('playwright'),{spawn}=require('node:child_process');
const {once}=require('node:events'),{createInterface}=require('node:readline');
const root=path.resolve(__dirname,'..'),folder=path.join(root,'artifacts');
const url=pathToFileURL(path.join(folder,'Exceptions.html')).href;
async function checkJumps(browser,links){
  const child=spawn(process.platform==='win32'?'python.exe':'python3',['-B','-c',
    'from edgedb.service import server\nfrom edgedb.storage import HOME\nimport threading\n'+
    'with server(HOME) as s:\n threading.Thread(target=s.serve_forever,daemon=True).start()\n'+
    ' print(s.server_port,flush=True)\n input()\n s.shutdown()'],
    {cwd:root,windowsHide:true,stdio:['pipe','pipe','inherit']});
  const lines=createInterface({input:child.stdout});
  try {
    const [port]=await Promise.race([once(lines,'line'),once(child,'exit').then(()=>{throw Error('Server unavailable')})]);
    const page=await browser.newPage();
    page.setDefaultTimeout(12000);
    for(const link of links){
      const target=new URL(link);
      assert.equal(target.origin,'http://127.0.0.1:8765');
      const fields=new URLSearchParams(target.hash.slice(1));
      target.port=port;
      await page.goto('about:blank');
      const group=fields.get('worldGroup');
      if(group){
        const [response]=await Promise.all([page.waitForResponse(x=>x.url().includes('/api/world?')),page.goto(target.href)]);
        const data=await response.json();
        assert.equal(data.group,group);
        for(const k of ['catalog','sid','ordinal','key'])assert.equal(String(data[k]),fields.get(k));
        await page.locator('#worldDetail[data-index="'+fields.get('worldEntry')+'"]').waitFor();
      }else{
        await page.goto(target.href);
        await page.locator('#chunkTitle').waitFor();
        assert.equal(new URLSearchParams(new URL(page.url()).hash.slice(1)).get('chunk'),fields.get('chunk'));
      }
    }
    await page.close();
  } finally {
    child.stdin.end('\n');lines.close();
  }
}
(async()=>{
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--disable-background-networking']});
  try {
    const p=await browser.newPage({offline:true,viewport:{width:1440,height:1080}});
    p.setDefaultTimeout(8000);
    const errors=[],links=[];
    p.on('pageerror',e=>errors.push(e.message));
    await p.goto(url);
    await require('./check-hud.cjs')(p);
    assert.deepEqual(errors,[]);
    assert.equal(await p.innerText('#animationCount'),'836');
    assert.equal(await p.innerText('#worldCount'),'1,090');
    assert.match(await p.innerText('#detail'),/idle_stand_to_idle_low/);
    if(!process.argv.includes('--no-capture'))await p.screenshot({path:path.join(folder,'exceptions.png'),fullPage:true});
    const ids=new Set(require('../planning/classifications.json').resources.map(row=>row.key));
    for(const key of await p.evaluate(()=>data.catalogs.stock251.world.map(row=>row.key)))assert(ids.has(key),key);
    async function download(id){
      const [file]=await Promise.all([p.waitForEvent('download'),p.click(id)]);
      return fs.readFileSync(await file.path(),'utf8');
    }
    async function layout(){
      for(const width of [1366,920,390,320]){
        await p.setViewportSize({width,height:850});
        assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth-window.innerWidth),0,'Overflow at '+width);
        assert.doesNotMatch(await p.innerText('#card'),/undefined|\bNaN\b|\[object Object\]/);
      }
      await p.setViewportSize({width:1366,height:900});
    }
    async function addLinks(){
      const classification=await p.locator('#detail a[href^="Classifications.html#q="]').evaluateAll(nodes=>nodes.map(node=>new URLSearchParams(node.hash.slice(1)).get('q')));
      assert.deepEqual(classification,await p.evaluate(()=>!isClip()&&catalog()==='stock251'?[matches[selected].key]:[]));
      links.push(...await p.locator('#detail a:not([href^="Classifications.html#q="])').evaluateAll(nodes=>nodes.map(node=>node.href)));
    }
    await layout();
    await addLinks();
    await p.click('#next');
    assert.match(await p.innerText('#count'),/7–12/);
    await p.click('#prev');
    assert.match(await download('#text'),/idle_stand_to_idle_low/);
    await p.selectOption('#kind','Action');
    await p.selectOption('#filter','overrideOnly');
    const obj=JSON.parse(await download('#saveMatches'));
    assert(obj.rows.length>0 && obj.rows.every(row=>row.clipTypes.Action&&row.rigAssociations.overrideOnly));
    await p.fill('#search','no_such_exact_record');
    assert(await p.isDisabled('#json'));
    await p.click('#reset');
    await p.fill('#search','Sandevistan');
    const clip=JSON.parse(await download('#json'));
    assert.equal(clip.rows.length,1);
    assert(clip.rows[0].overrideVariables.flat().includes('Sandevistan'));
    await p.click('#world');
    await p.selectOption('#kind','mesh');
    await p.selectOption('#filter','inferred');
    await layout();
    await addLinks();
    await p.selectOption('#build','stock25');
    assert.equal(await p.inputValue('#kind'),'mesh');
    await p.click('#reset');
    await p.selectOption('#kind','placement');
    await p.selectOption('#filter','matching payload');
    const placement=JSON.parse(await download('#json'));
    assert.equal(placement.catalog,'stock25');
    assert.equal(placement.rows[0].status,'matching payload');
    assert(Object.keys(placement.owners).length>0);
    await addLinks();
    await p.click('#reset');
    await p.fill('#search','drone_base.anims');
    await layout();
    await addLinks();
    assert.match(await p.innerText('#detail'),/walk_down_startup/);
    await p.reload();
    assert.equal(await p.inputValue('#search'),'drone_base.anims');
    assert.deepEqual(errors,[]);
    if(process.argv.includes('--file-only')){
      console.log('Offline resource reader and 2.51 classification links passed. Local server checks skipped.');
      return;
    }
    await checkJumps(browser,links);
    console.log('Offline reader, EDGE HUD, filters, build selection, mobile layouts, JSON, text and',links.length,'explorer links passed.');
  }finally{await browser.close()}
})().catch(error=>{console.error(error);process.exitCode=1});
