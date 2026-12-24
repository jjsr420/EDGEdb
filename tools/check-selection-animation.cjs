'use strict';
// Validate the private reader from disk and test exact selected rows via loopback.
const assert=require('node:assert/strict');
const path=require('node:path'),fs=require('node:fs'),{pathToFileURL}=require('node:url');
const {chromium}=require('playwright'),{spawn}=require('node:child_process');
const {once}=require('node:events'),{createInterface}=require('node:readline');
const root=path.resolve(__dirname,'..'),folder=path.join(root,'artifacts');
const url=pathToFileURL(path.join(folder,'AnimationSelection.html')).href;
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
      if(fields.has('packageOffset')){
        await page.goto(target.href)
        const selected=page.locator('#structureCompiledReferences [aria-current=true]');
        await selected.waitFor();
        assert.equal(await selected.getAttribute('data-offset'),fields.get('packageOffset'));
      }else if(group){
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
    const search=q=>p.fill('#q',q);
    const filter=v=>p.selectOption('#scope',v);
    const tab=t=>p.click('[data-tab="'+t+'"]');
    const take=async name=>links.push(await p.locator('#detail a').filter({hasText:name}).first().getAttribute('href'));
    const fit=async()=>assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    const expect=async x=>assert.match(await p.textContent('#total'),new RegExp('of '+x+'$'));
    await expect(3);await fit();await p.click('[data-index="0"]');await take('Stored assignment');
    await p.click('[data-index="1"]');await take('Stored assignment');
    await p.screenshot({path:path.join(folder,'selection-animation.png')});
    await p.locator('[data-q="jump_sprint_low_loop"]').click();
    assert.match(await p.textContent('#detail'),/ma_oda_smg_exploration/);
    await take('Animation #');
    await tab('names');await expect('122,618');
    await filter('rivals');await expect('5,735');
    await filter('together');await expect('3,600');
    await p.click('#next');await p.click('#prev');
    await tab('sets');await expect('14,024');await filter('multiple');await expect(12);
    await tab('tests');await expect(487);await filter('disjoint');await expect(3);
    const [download]=await Promise.all([p.waitForEvent('download'),p.click('#save')]);
    assert.equal(JSON.parse(fs.readFileSync(await download.path(),'utf8')).rows.length,3);
    await tab('rigs');await expect('5,157');await tab('order');await expect(12);await take('Stored assignment');
    await tab('lists');await expect('5,384');await filter('workspot');await take('Stored assignment');
    await tab('vars');await filter('tested');await expect(38);await take('checkIfWrapperIsSet');
    await p.selectOption('#build','stock25');await expect(38);
    await p.setViewportSize({width:320,height:700});await fit();
    await tab('names');await expect('122,577');await fit();
    await filter('rivals');await expect('5,722');
    await p.reload();await expect('5,722');
    await tab('oda');await fit();await expect(3);
    await search('ImpossibleStringZZZ');assert(await p.isDisabled('#save'));
    assert.deepEqual(errors,[]);console.log('Browser pass');
    await checkJumps(browser,links);
    console.log('Verified',links.length,'jumps');
  } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});

