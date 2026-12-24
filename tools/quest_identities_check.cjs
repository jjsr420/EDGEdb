'use strict';
// Validate the private reader from disk and test exact selected rows via loopback.
const assert=require('node:assert/strict');
const path=require('node:path'),fs=require('node:fs'),{pathToFileURL}=require('node:url');
const {chromium}=require('playwright'),{spawn}=require('node:child_process');
const {once}=require('node:events'),{createInterface}=require('node:readline');
const root=path.resolve(__dirname,'..'),folder=path.join(root,'artifacts');
const url=pathToFileURL(path.join(folder,'QuestIdentities.html')).href;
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
  try{
    const p=await browser.newPage({offline:true,viewport:{width:1440,height:1080}});
    const errors=[];
    p.on('pageerror',e=>{console.error(e);errors.push(String(e))});
    p.setDefaultTimeout(10000);
    await p.goto(url+'#catalog=stock251');
    await p.locator('#num').waitFor();
    await require('./check-hud.cjs')(p);
    assert.equal(await p.locator('#list button').count(),1026);
    await p.screenshot({path:path.join(folder,'quest-identities.png')});
    const links=await p.locator('#info a').evaluateAll(list=>list.map(el=>el.href));
    assert.ok(links.some(h=>h.includes('worldGroup=nodes')));
    assert.ok(links.some(h=>h.includes('byteOffset=4665')));
    await p.getByText('Next',{exact:true}).click();
    assert.equal(await p.locator('#num').inputValue(),'2');
    await p.reload();await p.locator('#num').waitFor();
    assert.equal(await p.locator('#num').inputValue(),'2');
    await p.selectOption('#category','other node');
    assert.equal(await p.locator('#list button').count(),81);
    await p.selectOption('#category','cooked only');
    assert.equal(await p.locator('#list button').count(),319);
    links.push(await p.locator('#info a[href*="worldGroup=tails"]').first().getAttribute('href'));
    await p.selectOption('#category','owner differs');
    assert.equal(await p.locator('#list button').count(),1);
    await p.selectOption('#build','stock25');
    assert.match(await p.locator('#stats').innerText(),/38,193/);
    await p.click('#clear');
    await p.fill('#q','q000_montage.questphase');
    assert.ok((await p.locator('#list button').count())>1);
    await p.fill('#q','6931258883361968910');
    assert.equal(await p.locator('#list button').count(),1);
    links.push(await p.locator('#info a[href*="worldGroup=nodes"]').first().getAttribute('href'));
    const dl=p.waitForEvent('download');
    await p.click('.hud-action');
    const out=JSON.parse(fs.readFileSync(await (await dl).path(),'utf8'));
    assert.equal(out.catalog,'stock25');
    assert.equal(out.row.uses,out.row.placements.length);
    assert.equal(out.row.key,'depot:6931258883361968910');
    await p.fill('#q','noneXXmissing');
    assert.equal(await p.locator('#list button').count(),0);
    await p.click('#clear');
    await p.selectOption('#family','AlwaysLoaded');
    assert.ok((await p.locator('#list button').count())>0);
    assert.match(await p.locator('#info').innerText(),/AlwaysLoaded/i);
    await p.setViewportSize({width:320,height:780});
    assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=320));
    assert.deepEqual(errors,[]);
    console.log('Theme, counts, filters, deep links, export and mobile passed. Checking',links.length,'explorer links');
    await checkJumps(browser,links);
    console.log('Explorer jumps passed.');
  } finally {await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1})
