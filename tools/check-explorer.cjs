'use strict';
// Optional end-to-end check. It owns a temporary loopback server and closes it on exit.
const fs = require('node:fs');
const { spawn } = require('node:child_process');
const { createInterface } = require('node:readline');
const { once } = require('node:events');
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const path = require('node:path');
const root = path.resolve(__dirname, '..');
const number = n => n.toLocaleString('en-US');

// Compare the rendered results with the same snapshot served to this browser.
async function checkCoverage(page, catalog, capture) {
  const scan = catalog.deep;
  assert.equal(scan.checked, catalog.rows);
  assert.equal(scan.checked, scan.decoded + scan.other + scan.failed);
  assert.equal(scan.decoded, scan.withImports + scan.zero);
  const metric = page.locator('#metrics .metric').filter({hasText:'Header entries'});
  assert.equal(await metric.locator('strong').innerText(),number(scan.imports));
  await page.locator('#coverageOpen').click();
  const dialog = page.getByRole('dialog', {name:catalog.displayTitle});
  await dialog.waitFor();
  const summary = await dialog.innerText();
  assert(summary.includes(number(scan.checked) + ' of ' + number(catalog.rows) + ' archive entries checked'));
  assert(summary.includes(number(scan.imports) + ' imports'));
  assert(summary.includes(number(scan.missing) + ' distinct external targets'));
  assert.deepEqual(await dialog.locator('.breakdown strong').allTextContents(),
    [scan.withImports, scan.zero, scan.other, scan.failed, 0].map(number));
  const rows = dialog.locator('tbody tr:visible');
  assert.equal(await rows.count(), scan.formats.length);
  const filter = dialog.getByRole('searchbox', {name:'Filter by format'});
  const target = scan.formats.find(f => f.format==='json');
  assert(target && target.decoded && target.other, 'JSON should have both header and non-header rows');
  await filter.fill('.JSON');
  assert.equal(await rows.count(), 1);
  assert.deepEqual(await rows.locator('th,td').allTextContents(),
    [target.format, ...['checked','decoded','other','failed','imports'].map(field => number(target[field]))]);
  await filter.fill('no-such-file-format');
  assert.equal(await rows.count(), 0);
  await filter.fill('');
  assert.equal(await rows.count(), scan.formats.length);
  await dialog.evaluate(el => { el.scrollTop = 0; });
  await capture('coverage-'+catalog.id);
  await page.setViewportSize({width:320,height:800});
  assert.equal(await dialog.evaluate(d => d.scrollWidth - d.clientWidth), 0, 'Coverage dialog overflows on mobile');
  await dialog.getByRole('button',{name:'Close'}).click();
  await dialog.waitFor({state:'hidden'});
  await page.setViewportSize({width:1440,height:960});
}

async function checkFullScan(page, catalog, capture) {
  const inspect = async id => {
    await page.fill('#q',id);
    const response = page.waitForResponse(res => {
      const {pathname,searchParams} = new URL(res.url());
      return pathname === '/api/inspect' && searchParams.get('catalog') === catalog.id &&
        searchParams.get('key') === 'depot:'+id;
    });
    await page.press('#q','Enter');
    const payload = await (await response).json();
    assert.equal(payload.snapshot,catalog.snapshot);
    await page.locator('#detail h2').getByText(payload.reading.title,{exact:true}).waitFor();
    return payload;
  };
  const answer = page.locator('#detail .answers');
  // These archive rows are common to both retained builds. Empty and absent header
  // lists have different meanings, even when neither one adds an edge.
  const empty = await inspect('3130948575789652487');
  assert.equal(empty.header.imports, 0);
  assert.match(await answer.innerText(), /list is empty/i);
  const audio = await inspect('184537572979952');
  assert.equal(audio.headerRows[0].status, 'other');
  assert.equal(audio.header, null);
  assert.doesNotMatch(await answer.innerText(), /list is empty|0 imports/i);
  assert.match(await answer.innerText(), /RIFF|no CR2W|another format/i);

  // The metal base material is shared by tens of thousands of resources.
  const result = await inspect('10864223804596296980');
  const {entries,distinct} = result.totals.usedBy;
  assert(entries > 50000 && distinct > 20000 && distinct < entries);
  const explanation = await answer.innerText();
  assert(explanation.includes(number(distinct)+' things'));
  assert(explanation.includes(number(entries)+' entries'));
  assert.match(explanation,/copy takes priority/i);
  assert.match(explanation,/cannot establish/i);
  assert.equal(result.headerRows.length,2);
  const sources = page.locator('#detail .section').filter({hasText:'What mentions this thing?'});
  const count = sources.locator('.heading span');
  const batch = result.usedBy.length;
  const displayed = pages => number(batch*pages)+' of '+number(entries);
  assert.equal(await count.innerText(),displayed(1));
  await capture('reverse-'+catalog.id);
  for (let pages=2; pages<=5; pages++) {
    await sources.getByRole('button',{name:'Show more sources'}).click();
    await sources.getByText(displayed(pages),{exact:true}).waitFor();
  }
  assert.equal(await sources.locator('.jump').count(),4*batch);
  await sources.locator('.entry-group summary').first().click();
  await sources.locator('.entry-group .jump').first().waitFor();
  assert.equal(await sources.locator('.jump').count(),5*batch);
  const ids = await sources.locator('.proof small').allTextContents();
  assert.equal(new Set(ids).size,5*batch,'Each loaded occurrence should appear once');
  console.log(catalog.id, 'coverage, filter and explanations passed.', distinct,'resources across',entries,'incoming links.');
}

async function checkRoutes(page, catalog, capture) {
  // Start at the missing face. No links go out, so the reverse direction
  // should be selected. Require a destination selection before tracing.
  const open = page.locator('#pathsOpen');
  await open.click();
  const dialog = page.locator('#pathsDialog');
  const status = dialog.locator('#pathStatus');
  const routes = dialog.locator('.route');
  assert.equal(await dialog.locator('#pathDirection').inputValue(),'usedBy');
  await dialog.locator('#pathTarget').fill('16981794023684367237');
  await dialog.locator('#pathLookup').click();
  await dialog.locator('[data-key="depot:16981794023684367237"]').click();
  await dialog.locator('#pathDepth').fill('1');
  await dialog.locator('#pathBudget').fill('50');
  const run = async (button) => {
    const ready = page.waitForResponse(r=>new URL(r.url()).pathname==='/api/paths');
    await dialog.locator(button).click();
    const data = await (await ready).json();
    assert.equal(data.snapshot,catalog.snapshot);
    await dialog.locator('#pathSave').waitFor();
    return data;
  };
  const first = await run('#pathRun');
  assert.deepEqual(first.limits,['budget']);
  assert.match(await status.innerText(),/incomplete/i);
  // Hold one request until cancelled to exercise the UI without a timing race.
  let release;
  const held = new Promise(resolve=>{ release=resolve; });
  await page.route('**/api/paths?*',async route=>{
    await held;
    await route.abort().catch(()=>{});
  },{times:1});
  const sent = page.waitForRequest(r=>new URL(r.url()).pathname==='/api/paths');
  await dialog.locator('#pathContinue').click();
  const pending = await sent;
  assert.equal(new URL(pending.url()).searchParams.get('continuation'),first.nextCursor);
  await dialog.locator('#pathCancel').click();
  release();
  assert.match(await status.innerText(),/cancelled/i);
  await dialog.locator('#pathBudget').fill('500');
  const boundary = await run('#pathContinue');
  assert.deepEqual(boundary.limits,['depth']);
  assert.equal(boundary.totalExamined,63);
  assert.equal(boundary.totalPaths,0);
  const next = await run('#pathContinue');
  assert.equal(next.depth,2);
  assert.equal(next.totalPaths,2);
  assert.equal(await routes.count(),2);
  assert.match(await status.innerText(),/partial/i);
  await routes.first().locator('summary').click();
  assert.match(await routes.first().innerText(),/imports\[8\]/);
  assert.match(await routes.nth(1).innerText(),/mechanic/i);
  const [download] = await Promise.all([page.waitForEvent('download'),dialog.locator('#pathSave').click()]);
  const report = fs.readFileSync(await download.path(),'utf8');
  for (const item of ['mechanic.app','service__vendor_ma.app','imports[8]',catalog.snapshot]) {
    assert(report.includes(item),'Missing route evidence '+item);
  }
  const resume = JSON.parse(report.trimEnd().split('\n').at(-1));
  assert.equal(resume.continuation,next.nextCursor);
  assert.equal(resume.depth,3);
  const continued = await page.evaluate(async args=>{
    const response = await fetch('/api/paths?'+new URLSearchParams({...args,budget:10}));
    return await response.json();
  },resume);
  assert.equal(continued.totalExamined,next.totalExamined+10);
  assert.equal(continued.snapshot,catalog.snapshot);
  await routes.first().locator('summary').click();
  await page.setViewportSize({width:320,height:800});
  assert.equal(await dialog.evaluate(n=>n.scrollWidth-n.clientWidth),0,'Route dialog overflows on mobile');
  await page.setViewportSize({width:1440,height:1080});
  await dialog.evaluate(el=>{el.scrollTop=0;});
  await capture('paths-'+catalog.id);
  await dialog.locator('#pathClose').click();
  await open.click();
  assert.equal(await routes.count(),2);
  await dialog.locator('#pathClose').click();
  await page.setViewportSize({width:1440,height:960});
  console.log(catalog.id,'route search, cancel, resume, depth, evidence, phone layout and export passed.');
}

async function check() {
  const child = spawn(process.platform === 'win32' ? 'python.exe' : 'python3', ['-c',
    'from edgedb.service import server\nfrom edgedb.storage import HOME\nimport threading\n' +
    'with server(HOME) as s:\n threading.Thread(target=s.serve_forever,daemon=True).start()\n' +
    ' print(s.server_port,flush=True)\n input()\n s.shutdown()'],
    {cwd:root, windowsHide:true, stdio:['pipe','pipe','inherit']});
  const lines = createInterface({input:child.stdout});
  let browser;
  try {
    const [port] = await Promise.race([once(lines,'line'), once(child,'exit').then(() => {
      throw new Error('Could not start local explorer');
    })]);
    const url = 'http://127.0.0.1:' + port + '/';
    browser = await chromium.launch({channel:'chrome',headless:true});
    const page = await browser.newPage({viewport:{width:1440,height:960}});
    page.setDefaultTimeout(6000);
    const errors = [];
    page.on('pageerror',err => errors.push(err.message));
    page.on('response',res => {if (!res.ok() && res.url().includes('/api/')) errors.push(res.url());});
    await page.route('**/*',route => route.request().url().startsWith(url) ? route.continue() : route.abort());
    const shown = s => page.locator('#detail').getByText(s,{exact:true}).first().waitFor();
    const capture = async name => {
      if (process.argv.includes('--capture')) {
        fs.mkdirSync(path.join(root,'artifacts'),{recursive:true});
        await page.screenshot({path:path.join(root,'artifacts',name+'.png')});
      }
    };
    const inventory = page.waitForResponse(res => new URL(res.url()).pathname === '/api/catalogs');
    await page.goto(url+'#catalog=demo&key=effect%3Amissing');
    await require('./check-hud.cjs')(page);
    const {catalogs} = await (await inventory).json();
    await shown('Needs more information');
    await page.selectOption('#scenario','civilian');
    await shown('Rule excluded');
    await page.selectOption('#scenario','smg');
    await shown('Rule satisfied');
    await capture('scenario');
    await page.locator('#examples').getByText('Sport paint').click();
    await page.selectOption('#scenario','sport-incomplete');
    await page.locator('.answers').getByText(/whether the paint pack is enabled/).waitFor();
    await page.selectOption('#profile','reversed');
    await page.locator('#detail .entry').filter({hasText:'core.archive'}).getByText('Selected').waitFor();
    await page.locator('#examples').getByText('Repeated ID').click();
    await page.locator('#detail h2').getByText('depot:18446744073709551615').waitFor();
    await page.locator('#examples').getByText('Decode issue').click();
    await page.locator('#detail').getByText(/lacks a readable binding/).waitFor();
    const tested = [], full = [];
    for (const label of ['3.0.5813403','3.0.5832351']) {
      const button = page.locator('#catalogs button').filter({hasText:label});
      if (!await button.count()) continue;
      await button.click();
      const catalog = catalogs.find(c => c.build === label && c.kind === 'stock');
      if (catalog?.deep) {
        await checkCoverage(page, catalog, capture);
        await checkFullScan(page, catalog, capture);
        full.push(label);
      }
      await page.fill('#q','ma_gang_smg_action_combat.anims');
      await page.press('#q','Enter');
      await shown('ma_gang_smg_action_combat.anims');
      await page.locator('#matches .hit').first().waitFor();
      assert.equal(await page.locator('#scenario').isVisible(),false);
      await capture('stock');
      await page.locator('#detail .jump[title$="man_base.rig"]').first().click();
      await shown('man_base.rig');
      await page.goBack();
      await shown('ma_gang_smg_action_combat.anims');
      await page.fill('#q','16981794023684367237');
      await page.press('#q','Enter');
      await shown('service__vendor_ma.ent');
      const pilot = page.locator('#examples button[title*="mantisblade_01_enemy_face.anims"]');
      if (await pilot.count()) {
        await pilot.click();
        await page.locator('#detail h2').getByText('Mantis blade facial animation').waitFor();
        await page.locator('#detail .flow').getByText('Vendor character template').waitFor();
        const [download] = await Promise.all([page.waitForEvent('download'),
          page.getByRole('button',{name:'Save explanation'}).click()]);
        assert(fs.readFileSync(await download.path(),'utf8').includes('Vendor appearance options → Mantis blade facial animation'));
        await page.locator('.technical summary').click();
        await shown('depot:9562379042030747676');
        await page.locator('.technical summary').click();
        await capture('trace');
        if (catalog?.deep) await checkRoutes(page,catalog,capture);
        await page.locator('#detail .flow').getByText('Vendor appearance options').click();
        const more = page.getByRole('button',{name:'Show more references'});
        const outgoing = page.locator('#detail .section').last();
        await more.click();
        await outgoing.locator('.jump').nth(99).waitFor({state:'attached'});
        await more.click();
        await more.waitFor({state:'detached'});
        assert.deepEqual(await outgoing.locator('.error').allTextContents(),[]);
        assert.equal(await outgoing.locator('.jump').count(),146);
        await page.locator('#detail .jump').filter({hasText:'Vendor character template'}).first().click();
        await page.locator('#detail h2').getByText('Vendor character template').waitFor();
        await page.fill('#q','vendor appearance');
        await page.press('#q','Enter');
        await page.locator('#detail h2').getByText('Vendor appearance options').waitFor();
      } else if (process.argv.includes('--pilot')) assert.fail('Missing pilot header data');
      tested.push(label);
    }
    for (const width of [390,320,768,1024,1440]) {
      await page.setViewportSize({width,height:800});
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth),0,'Overflow at '+width);
      if (width===390) await capture('mobile');
    }
    if (process.argv.includes('--stock')) assert.equal(tested.length,2);
    if (process.argv.includes('--deep')) assert.equal(full.length,2,'Both full stock scans are required');
    assert.deepEqual(errors,[]);
    console.log('Scenario, selector, recovery, navigation and widths passed. Stock builds',tested);
  } finally {
    child.stdin.end('\n');
    lines.close();
    if (browser) await browser.close();
  }
}
check().catch(err => { console.error(err); process.exitCode = 1; });
