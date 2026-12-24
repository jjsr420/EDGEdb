'use strict';
// Exercise published, read-only catalogs through a temporary loopback server.
// Run node tools/check-structures.cjs. Add --capture to save the vendor view.
const assert = require('node:assert/strict');
const {spawn} = require('node:child_process');
const {once} = require('node:events');
const fs = require('node:fs');
const path = require('node:path');
const {createInterface} = require('node:readline');
const {chromium} = require('playwright');

const root = path.resolve(__dirname,'..');
const vendor = 'depot:16981794023684367237';
const audio = 'depot:184537572979952';
const duplicate = 'depot:10001812449229124020';

async function check(page,url,catalog) {
  const errors = [];
  const id = catalog.id;
  page.setDefaultTimeout(15000);
  page.on('pageerror',error=>errors.push(error.message));
  page.on('response',res=>{
    if (!res.ok() && res.url().startsWith(url+'api/')) errors.push(res.url());
  });
  await page.route('**/*',route=>route.request().url().startsWith(url) ? route.continue() : route.abort());
  const api = async (key,operation='structure',params={})=>{
    const response = await page.request.get(url+'api/'+operation+'?'+new URLSearchParams({catalog:id,key,...params}));
    assert(response.ok(),response.url());
    const result = await response.json();
    assert.equal(result.snapshot,catalog.snapshot);
    assert.equal(result.key,key);
    return result;
  };
  const click = selector=>page.locator(selector).first().click();
  const shown = selector=>page.locator(selector).first().waitFor();
  const route = (key,value)=>page.waitForURL(u=>new URLSearchParams(u.hash.slice(1)).get(key)===value);
  const visibleField = offset=>shown('#structureFields [aria-current=true][data-offset="'+offset+'"]');
  const enter = async (id,value)=>{
    await page.fill(id,String(value));
    await page.press(id,'Enter');
  };
  const download = async id=>{
    const [file] = await Promise.all([page.waitForEvent('download'),click(id)]);
    return fs.readFileSync(await file.path(),'utf8');
  };
  const checkLayout = async (id='#structureDialog')=>{
    const dialog = page.locator(id);
    assert.equal(await dialog.evaluate(el=>el.scrollWidth-el.clientWidth),0,id+' horizontal overflow');
    assert.doesNotMatch(await dialog.innerText(),/\bNaN\b|\bundefined\b|\[object Object\]/);
  };
  const inspect = async key=>{
    if (await page.locator('#structureDialog').isVisible()) {
      await click('#structureClose');
      await route('structure',null);
    }
    await page.goto(url+'#'+new URLSearchParams({catalog:id,key,structure:'1'}));
    await page.locator('#structureSource').filter({hasText:key}).waitFor();
  };

  // Read offsets and bindings independently for each build.
  const entity = await api(vendor);
  assert.equal(entity.selected.root,'entEntityTemplate');
  assert(entity.object.fields>=400 && entity.compiledDetails.totals.properties>400);
  const appearance = entity.variants[0].target;
  const app = await api(appearance);
  const variant = app.variants[0];
  assert.equal(app.selected.root,'appearanceAppearanceResource');
  const rig = entity.compiledReferences.find(r=>r.field==='rig').target;
  const reverse = (await api(rig,'bindings')).matches;
  const packageIndex = reverse.findIndex(r=>r.package);
  assert(packageIndex>=0,'Expected a compiled rig binding');
  const packageLink = reverse[packageIndex];

  await page.goto(url+'#'+new URLSearchParams({catalog:id,key:vendor}));
  await click('#structureOpen');
  await shown('#chunkOverview button');
  await shown('#structureFields [data-target]');
  await page.evaluate(()=>document.fonts.ready);
  await checkLayout();
  if (id==='stock251' && process.argv.includes('--capture')) {
    const folder = path.join(root,'artifacts');
    fs.mkdirSync(folder,{recursive:true});
    await page.screenshot({path:path.join(folder,'structure-stock251.png')});
  }
  await click('#structureType summary');
  assert((await page.locator('#structureType').textContent()).includes(entity.typeInfo.source));
  const json = JSON.parse(await download('#structureJSON'));
  assert.equal(json.key,vendor);
  assert.deepEqual(json.fields,entity.fields);
  assert.equal(await download('#structureText'),entity.report);

  await enter('#fieldNumber',400);
  await route('fieldOffset','320');
  const field = (await api(vendor,'structure',{fieldOffset:320})).fields[79];
  await visibleField(field.offset);
  await page.reload();
  await visibleField(field.offset);

  // After object and reference pages run out, package properties continue.
  await page.locator('#chunkOverview button').filter({hasText:'Compiled links'}).click();
  await shown('#structureCompiledReferences .entry');
  for (const offset of [200,400]) {
    await click('#compiledNext');
    await route('compiledOffset',String(offset));
  }
  await shown('#structureCompiledFields .entry');
  await checkLayout();
  await click('#structureCompiledFields .entry button');
  await shown('#structureCompiled [aria-current=true]');
  await page.locator('#structureCompiled [aria-current=true]').getByRole('button',{name:'Buffer 0'}).click();
  await shown('#structureBuffers [aria-current=true][data-buffer="0"]');
  await click('[aria-controls="structureObjects"]');
  await enter('#fieldNumber',1);
  await shown('#structureFields [data-target]');
  await click('#structureFields [data-target]');
  await route('key',appearance);
  await click('#structureOpen');
  await shown('#chunkTitle');

  // Object-to-field links use the owner's handle offset, never the destination's start.
  await enter('#chunkQuery',variant.name);
  await route('chunkQ',variant.name);
  await click('#chunkList [data-chunk="'+variant.chunk+'"]');
  await route('chunk',String(variant.chunk));
  await checkLayout();
  await click('#structureIncoming summary');
  await click('#structureIncoming .jump');
  await visibleField(variant.handleOffset);
  await click('[aria-controls="structureFile"]');
  await click('#structureVariants [data-chunk="'+variant.chunk+'"]');
  await route('chunk',String(variant.chunk));
  await route('byteOffset',null);
  await click('[aria-controls="structureReferences"]');
  await shown('#bindingList [data-path]');
  await click('#bindingNext');
  await shown('#bindingList [data-path]');
  await click('#bindingList [data-path]');
  await route('key',vendor);
  await shown('#structureFields [aria-current=true]');
  await page.setViewportSize({width:320,height:790});
  await click('#structureCoverage summary');
  await checkLayout();
  await click('#structureClose');
  await click('#coverageOpen');
  await checkLayout('#coverageDialog');
  const coverage = await page.locator('#coverageDialog').textContent();
  assert(coverage.includes('Internal structures'));
  assert(coverage.includes(catalog.structure.fields.toLocaleString('en-US')));
  await page.keyboard.press('Escape');

  await inspect(audio);
  await shown('#chunkTitle');
  assert((await page.locator('#chunkTitle').textContent()).includes('RIFF audio'));
  assert(await page.locator('#structureType').isHidden());
  await checkLayout();
  await inspect(duplicate);
  const copies = (await api(duplicate)).copies;
  assert(copies.length>1);
  assert.equal(await page.locator('#structureCopy').inputValue(),'');
  for (const [index,copy] of copies.entries()) {
    await page.selectOption('#structureCopy',String(index));
    await route('sid',String(copy.sid));
    await route('ordinal',String(copy.ordinal));
    await shown('#chunkTitle');
    await checkLayout();
  }

  await inspect(rig);
  await click('[aria-controls="structureReferences"]');
  await page.locator('#bindingList [data-path]').nth(packageIndex).click();
  await route('key',packageLink.source);
  await route('byteOffset',null);
  const exact = '#structureCompiledReferences [aria-current=true][data-offset="'+packageLink.offset+'"]';
  await shown(exact);
  await checkLayout();
  await page.reload();
  await shown(exact);
  assert.deepEqual(errors,[]);
  console.log(id,'passed structure navigation, exports, variants, packages, reverse references, media, copies and narrow layout.');
}

(async()=>{
  const child = spawn(process.platform==='win32'?'python.exe':'python3',['-B','-c',
    'from edgedb.service import server\nfrom edgedb.storage import HOME\nimport threading\n'+
    'with server(HOME) as s:\n threading.Thread(target=s.serve_forever,daemon=True).start()\n'+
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
    const stock = catalogs.filter(c=>c.kind==='stock' && c.structure?.checked);
    assert(stock.length,'No published structure index');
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
