'use strict';
// Run node tools/check-world.cjs against published indexes. Optional --capture
// saves local screenshots. Chrome and the temporary loopback server close on exit.
const assert = require('node:assert/strict');
const {spawn} = require('node:child_process');
const {once} = require('node:events');
const fs = require('node:fs');
const path = require('node:path');
const {createInterface} = require('node:readline');
const {chromium} = require('playwright');
const root = path.resolve(__dirname,'..');
const launcher = fs.readFileSync(path.join(root,'Open EDGEdb.cmd'),'utf8');
const launcherPort = Number(launcher.match(/edgedb serve --port (\d+)/)?.[1]);
assert(launcherPort > 0 && launcherPort <= 65535,'Launcher needs a stable loopback port for atlas links');
const useLauncherPort = process.argv.includes('--launcher-port');

async function check(page,url,catalog) {
  const id = catalog.id, world = catalog.structure.world;
  const errors = [];
  page.setDefaultTimeout(20000);
  page.on('pageerror',error=>errors.push(error.message));
  page.on('response',response=>{
    if (!response.ok() && response.url().startsWith(url+'api/')) errors.push(response.url());
  });
  await page.route('**/*',route=>route.request().url().startsWith(url) ? route.continue() : route.abort());
  const click = selector=>page.locator(selector).first().click();
  const shown = selector=>page.locator(selector).first().waitFor();
  const hash = (field,value)=>page.waitForURL(u=>
    new URLSearchParams(u.hash.slice(1)).get(field)===(value==null ? null : String(value)));
  const action = async callback=>{
    const response = page.waitForResponse(r=>r.url().startsWith(url+'api/world?'));
    await callback();
    const data = await (await response).json();
    assert.equal(data.snapshot,catalog.snapshot);
    assert.equal(data.catalog,id);
    await shown('#worldResult');
    await hash('worldGroup',data.group);
    await hash('worldOffset',data.offset);
    assert.equal(await page.locator('#worldList .hit').count(),data.rows.length);
    assert.equal(await page.locator('#worldNext').isDisabled(),data.nextOffset==null);
    if (data.rows.length) {
      const index = await page.locator('#worldList [aria-current=true]').getAttribute('data-index');
      assert.equal(await page.locator('#worldDetail').getAttribute('data-index'),index);
      assert(data.rows.some(row=>String(row.index)===index));
    }
    return data;
  };
  const group = async name=>{
    const data = await action(()=>click('#worldGroups [data-group="'+name+'"]'));
    assert.equal(data.group,name);
    return data;
  };
  const close = async ()=>{
    if (await page.locator('#structureDialog').isVisible()) {
      await click('#structureClose');
      await hash('structure',null);
    }
  };
  const example = async name=>{
    await close();
    const ref = world[name].example;
    const data = await action(()=>click('#worldExamples [data-group="'+name+'"]'));
    assert.equal(data.group,name);
    for (const field of ['key','sid','ordinal']) assert.equal(data[field],ref[field]);
    assert(data.rows.length>0,'Expected a populated example for '+name);
    return data;
  };
  const layout = async ()=>{
    const dialog = page.locator('#structureDialog');
    assert.equal(await dialog.evaluate(el=>el.scrollWidth-el.clientWidth),0,'Dialog overflow');
    assert.equal(await page.locator('#structureBody').evaluate(el=>el.scrollWidth-el.clientWidth),0,'Content overflow');
    assert.doesNotMatch(await dialog.innerText(),/\bNaN\b|\bundefined\b|\[object Object\]/);
  };
  const capture = async name=>{
    if (id!=='stock251' || !process.argv.includes('--capture')) return;
    const folder = path.join(root,'artifacts');
    fs.mkdirSync(folder,{recursive:true});
    await page.evaluate(()=>document.fonts.ready);
    await page.screenshot({path:path.join(folder,'world-'+name+'-'+id+'.png')});
  };
  const download = async selector=>{
    const [file] = await Promise.all([page.waitForEvent('download'),click(selector)]);
    return fs.readFileSync(await file.path(),'utf8');
  };
  const ownerJump = async row=>{
    await click('#worldDetail [data-chunk="'+row.chunk+'"]');
    await shown('#chunkTitle');
    await hash('chunk',row.chunk);
    await action(()=>click('#worldTab'));
    await shown('#worldDetail[data-index="'+row.index+'"]');
  };

  await page.goto(url+'#catalog='+id);
  const smart = await example('smart');
  await layout();
  await capture('smart');
  assert.deepEqual(JSON.parse(await download('#structureJSON')),smart);
  assert.equal(await download('#structureText'),smart.report);
  const first = smart.rows.findIndex(row=>row.pointCount>0);
  assert(first>=0,'No smart node with points on the example page');
  await page.locator('#worldList .hit').nth(first).click();
  const node = smart.rows[first];
  const points = await action(()=>click('#worldPoints'));
  await hash('worldChunk',node.chunk);
  assert.equal(points.group,'points');
  assert.equal(points.total,node.pointCount);
  assert(points.rows.every(row=>row.chunk===node.chunk));
  await ownerJump(points.rows[0]);
  const all = await action(()=>click('#worldAll'));
  await hash('worldChunk',null);
  assert(all.total>=points.total);
  assert(all.nextOffset!=null,'Expected a multi-page point example');
  const page2 = await action(()=>click('#worldNext'));
  assert.equal(page2.offset,all.nextOffset);
  await action(()=>click('#worldPrevious'));
  const last = await action(async()=>{
    await page.fill('#worldNumber',String(all.total));
    await page.press('#worldNumber','Enter');
  });
  await hash('worldEntry',all.total-1);
  assert.equal(last.nextOffset,null);
  const selected = '#worldDetail[data-index="'+last.rows.at(-1).index+'"]';
  await shown(selected);
  await action(()=>page.reload());
  await shown(selected);
  for (const name of ['properties','clips','rigs','paths']) {
    const result = await group(name);
    assert.equal(result.offset,0);
    await layout();
  }
  const links = await group('links');
  if (links.rows.length) {
    const row = links.rows[0];
    await click('#worldDetail [data-target]');
    await shown('#chunkTitle');
    await hash('key',row.target);
    await hash('sid',row.sid);
    await hash('ordinal',row.ordinal);
    await hash('chunk',row.chunk);
    await hash('byteOffset',row.offset);
  }

  // A linked placement keeps the sector's physical owner separate from the
  // target resource. Follow the reference, then return through a reverse link.
  await close();
  const placement = await action(()=>click('#worldExamples [data-group="placement"]'));
  assert.equal(placement.group,'nodes');
  assert.equal(placement.rows[0].chunk,world.smart.sectorExample.chunk);
  const outbound = await action(()=>click('#worldLinkedResource'));
  assert.equal(outbound.rows[0].direction,'outbound');
  const destination = await action(()=>click('#worldDetail [data-target]'));
  assert.equal(destination.key,outbound.rows[0].target);
  assert.equal(destination.group,'smart');
  const withTarget = smart.rows.find(row=>row.target);
  assert(withTarget,'Expected a smart node referencing a resource');
  await close();
  await page.goto(url+'#'+new URLSearchParams({catalog:id,key:withTarget.target,structure:'1',structureView:'structureReferences'}));
  await shown('#bindingList [data-path]');
  const reverse = await (await page.request.get(url+'api/bindings?'+new URLSearchParams({catalog:id,key:withTarget.target}))).json();
  const linkIndex = reverse.matches.findIndex(row=>row.worldGroup);
  assert(linkIndex>=0,'Expected a smart record on the first page of reverse links');
  const link = reverse.matches[linkIndex];
  const back = await action(()=>page.locator('#bindingList [data-path]').nth(linkIndex).click());
  assert.equal(back.key,link.source);
  assert.equal(back.group,link.worldGroup);
  await hash('worldEntry',link.worldEntry);
  await hash('worldOffset',link.worldOffset);
  await hash('byteOffset',null);
  await page.setViewportSize({width:320,height:790});
  await layout();
  await page.setViewportSize({width:1470,height:1220});

  for (const name of ['nodes','tails']) {
    const data = await example(name);
    await capture(name);
    await layout();
    const index = data.rows.findIndex(r=>Number.isInteger(r.chunk) && r.chunk>=0);
    assert(index>=0,'Expected a sector object owner');
    await page.locator('#worldList .hit').nth(index).click();
    await ownerJump(data.rows[index]);
    await page.fill('#worldOwner',String(data.rows[index].chunk));
    const filtered = await action(()=>page.press('#worldOwner','Enter'));
    assert(filtered.rows.length && filtered.rows.every(row=>row.chunk===data.rows[index].chunk));
    await page.setViewportSize({width:320,height:790});
    await layout();
    await action(()=>click('#worldAll'));
    await layout();
    await page.setViewportSize({width:1470,height:1220});
    const links = await group('links');
    if (links.rows.length) {
      await click('#worldDetail [data-target]');
      await hash('key',links.rows[0].target);
      await shown('#structureContent');
    }
  }
  await close();
  await click('#coverageOpen');
  const coverage = await page.locator('#coverageDialog').textContent();
  assert(coverage.includes('World records'));
  for (const name of ['smart','nodes','tails']) assert(coverage.includes(world[name].records.toLocaleString('en-US')));
  // Open the actual links emitted by the standalone atlas. Only replace the port
  // so this check stays isolated from the user's normal explorer.
  const atlas = await page.context().newPage();
  try {
    await atlas.goto(require('node:url').pathToFileURL(path.join(root,'artifacts/World.html')).href);
    await atlas.selectOption('#build',id==='stock25'?'0':'1');
    for (const name of ['smart','nodes']) {
      if (name==='nodes') await atlas.selectOption('#layer','0');
      const link = new URL(await atlas.locator('#links a').last().getAttribute('href'));
      assert.equal(link.origin,'http://127.0.0.1:'+launcherPort);
      const fields = new URLSearchParams(link.hash.slice(1));
      assert.equal(fields.get('structureSnapshot'),catalog.snapshot);
      assert.equal(fields.get('worldGroup'),name);
      await page.goto('about:blank');
      const data = await action(()=>page.goto(useLauncherPort?link.href:url+link.hash));
      for (const field of ['key','sid','ordinal']) assert.equal(String(data[field]),fields.get(field));
      await shown('#worldDetail[data-index="'+fields.get('worldEntry')+'"]');
    }
  } finally { await atlas.close(); }
  assert.deepEqual(errors,[]);
  console.log(id,'passed world views, filtering, direct jumps, deep links, exports, coverage and mobile layout.');
}

(async()=>{
  const child = spawn(process.platform==='win32'?'python.exe':'python3',['-B','-c',
    'from edgedb.service import server\nfrom edgedb.storage import HOME\nimport threading\n'+
    'with server(HOME,'+(useLauncherPort?launcherPort:0)+') as s:\n threading.Thread(target=s.serve_forever,daemon=True).start()\n'+
    ' print(s.server_port,flush=True)\n input()\n s.shutdown()'],
    {cwd:root,windowsHide:true,stdio:['pipe','pipe','inherit']});
  const lines = createInterface({input:child.stdout});
  let browser;
  try {
    const [port] = await Promise.race([once(lines,'line'),once(child,'exit').then(()=>{
      throw new Error('Could not start the local explorer');
    })]);
    assert(/^\d+$/.test(port));
    const url = 'http://127.0.0.1:'+port+'/';
    browser = await chromium.launch({channel:'chrome',headless:true,args:['--disable-background-networking']});
    const client = await browser.newContext({viewport:{width:1470,height:1220}});
    const {catalogs} = await (await client.request.get(url+'api/catalogs')).json();
    const stock = catalogs.filter(c=>c.kind==='stock' && c.structure?.world);
    assert(stock.length,'No published world index');
    for (const catalog of stock) {
      const page = await client.newPage();
      try { await check(page,url,catalog); }
      finally { await page.close(); }
    }
    await client.close();
  } finally {
    child.stdin.end('\n');
    lines.close();
    if (browser) await browser.close();
  }
})().catch(error=>{ console.error(error); process.exitCode=1; });
