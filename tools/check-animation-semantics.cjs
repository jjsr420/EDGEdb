'use strict';
// Validate the private reader from disk and test exact selected rows via loopback.
const assert=require('node:assert/strict');
const path=require('node:path'),fs=require('node:fs'),{pathToFileURL}=require('node:url');
const {chromium}=require('playwright'),{spawn}=require('node:child_process');
const {once}=require('node:events'),{createInterface}=require('node:readline');
const root=path.resolve(__dirname,'..'),folder=path.join(root,'artifacts');
const url=pathToFileURL(path.join(folder,'AnimationSemantics.html')).href;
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
    const search=q=>p.fill('#q',q);
    const filter=v=>p.selectOption('#scope',v);
    const tab=t=>p.click('[data-tab="'+t+'"]');
    const take=async name=>links.push(await p.locator('#detail a').filter({hasText:name}).first().getAttribute('href'));
    const fit=async()=>assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    const expect=async x=>assert.match(await p.textContent('#total'),new RegExp('of '+x+'$'));
    await expect(622);await fit();
    await p.click('#next');await p.click('#prev');
    await filter('override');await expect(4);
    await p.screenshot({path:path.join(folder,'animation-semantics.png')});
    for(const title of ['Animation','Compiled clip','entryPoints','Navigation source','Compiled node']){
      if(title==='entryPoints')links.push(await p.locator('a').filter({hasText:/Points\[/}).first().getAttribute('href'));
      else await take(title);
    }
    await p.click('[data-pair]');await expect(622);
    await filter('work');await expect(60);await take('Body list');await take('Priority');
    await filter('missing');await expect(14);
    const [download]=await Promise.all([p.waitForEvent('download'),p.click('#save')]);
    const obj=JSON.parse(fs.readFileSync(await download.path(),'utf8'));
    assert.equal(obj.rows.length,14);assert.equal(obj.catalog,'stock251');
    await p.selectOption('#build','stock25');await expect(14);
    await tab('wrappers');await expect(19);
    await search('combatLocomotion');await expect(1);await take('checkIfWrapperIsSet');
    await p.reload();await expect(1);
    await p.setViewportSize({width:320,height:700});await fit();
    await tab('gaps');await expect(33);await fit();await take('Animation set');
    await tab('authored');await expect(49);await fit();
    await search('drone_base.anims');await expect(1);
    assert.match(await p.textContent('#detail'),/No decoded/);
    await tab('nav');await expect(155);await fit();
    await take('Compiled node');await take('22 animations');
    await p.click('[data-pair] >> nth=0');await expect(622);
    await tab('pairs');await expect(622);await fit();
    await search('ImpossibleStringZZZ');assert(await p.isDisabled('#save'));
    assert.deepEqual(errors,[]);
    console.log('Reader passed',links.map(l=>new URLSearchParams(l.split('#')[1]).get('worldGroup')));
    await checkJumps(browser,links);
    console.log('Validated',links.length,'source jumps');
  } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});

