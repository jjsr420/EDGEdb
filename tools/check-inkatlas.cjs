'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const {chromium} = require('playwright');
const root = path.resolve(__dirname, '..');
const url = pathToFileURL(path.join(root, 'artifacts', 'InkAtlas.html')).href;
const data = require(path.join(root, 'planning', 'trace-inkatlas.json'));
(async () => {
  const browser = await chromium.launch({channel: 'chrome', headless: true, args: ['--disable-background-networking']});
  try {
    const context = await browser.newContext({offline: true, serviceWorkers: 'block', acceptDownloads: true});
    const errors = [];
    context.on('page', p => p.on('pageerror', e => errors.push(e.message)));
    context.on('request', r => { if (!/^(file|blob|data):/.test(r.url())) errors.push(r.url()); });
    context.setDefaultTimeout(15000);
    const p = await context.newPage();
    await p.goto(url);
    await require('./check-hud.cjs')(p);
    assert.equal(await p.locator('.tile').count(), 2);
    assert.match(await p.textContent('#intro'), /All 67 missing \.inkatlas IDs/);
    assert.match(await p.textContent('#intro'), /61 IDs have matching authored and compiled/);
    assert.match(await p.textContent('#intro'), /6 IDs appear only in authored items/);
    assert.equal(await p.locator('.tile[data-cls="dual"] strong').textContent(), '61');
    assert.equal(await p.locator('.tile[data-cls="authored-only"] strong').textContent(), '6');
    await p.waitForFunction(() => document.querySelectorAll('#rows > details').length === 25);
    assert.match(await p.textContent('#count'), /1–25 of 67 matches/);
    await p.locator('#rows > details > summary').first().click();
    let body = await p.locator('#rows > details .body').first().textContent();
    assert.ok(body.includes('Requested path ·'));
    assert.ok(body.includes('Authored textureAtlas references ·'));
    assert.ok(body.includes('Root slots and field witnesses'));
    assert.ok(!/undefined|\[object Object\]|NaN/.test(body));
    assert.equal(await p.locator('.tile[data-cls="authored-only"]').getAttribute('aria-pressed'), 'false');
    await p.locator('.tile[data-cls="authored-only"]').click();
    assert.match(await p.textContent('#count'), /of 6 matches/);
    assert.equal(await p.locator('#rows > details').count(), 6);
    assert.equal(await p.locator('.tile[data-cls="authored-only"]').getAttribute('aria-pressed'), 'true');
    await p.click('#clear');
    await p.fill('#search', 'run_and_gun_bkgrnd_spritesheet');
    assert.match(await p.textContent('#count'), /^1–1 of 1 matches$/);
    const only = await p.locator('#rows > details').textContent();
    assert.ok(only.includes('depot:10427689374557874026'));
    await p.locator('#rows > details > summary').click();
    body = await p.locator('#rows > details .body').textContent();
    assert.ok(body.includes('shooter.inkwidget'));
    assert.ok(body.includes('externalDependenciesForInternalItems[0]'));
    assert.ok(body.includes('byte 13088'));
    assert.ok(body.includes('Platform'));
    assert.ok(body.includes('authored ·'));
    assert.ok(body.includes('compiled ·'));
    await p.click('#clear');
    await p.fill('#search', 'resources.inkatlas');
    assert.match(await p.textContent('#count'), /^1–1 of 1 matches$/);
    const bad = await p.evaluate(() => {
      const out = [];
      for (const k of Object.keys(byID)) {
        const t = detailText(k, byID[k]);
        if (/undefined|\[object Object\]|NaN/.test(t)) out.push(k);
        if (out.length === 3) break;
      }
      return out;
    });
    assert.deepEqual(bad, []);
    await p.click('#clear');
    for (const width of [1440, 960, 760, 591, 390, 320]) {
      await p.setViewportSize({width, height: 860});
      const over = await p.evaluate(() => {
        const out = Array.from(document.querySelectorAll('main,.stats,.tile,.controls,.bar,.paging,details,summary,pre'))
          .filter(e => e.scrollWidth > e.clientWidth + 1).map(e => e.id || e.className || e.tagName);
        if (document.documentElement.scrollWidth > innerWidth) out.push('document');
        return out;
      });
      assert.deepEqual(over, [], 'overflow at ' + width);
    }
    await p.setViewportSize({width: 1440, height: 900});
    const [jsonFile] = await Promise.all([p.waitForEvent('download'), p.locator('#json').click()]);
    assert.equal(jsonFile.suggestedFilename(), 'EDGEdb-251-inkatlas.json');
    const saved = JSON.parse(fs.readFileSync(await jsonFile.path(), 'utf8'));
    await jsonFile.delete();
    assert.equal(saved.count, 67);
    assert.equal(saved.schema, data.schema);
    assert.deepEqual(saved.results.map(r => r.key), Object.keys(data.byID).sort());
    const [textFile] = await Promise.all([p.waitForEvent('download'), p.locator('#text').click()]);
    assert.equal(textFile.suggestedFilename(), 'EDGEdb-251-inkatlas.txt');
    const text = fs.readFileSync(await textFile.path(), 'utf8');
    await textFile.delete();
    assert.ok(text.includes('depot:10427689374557874026'));
    assert.ok(text.includes('externalDependenciesForInternalItems[0]'));
    assert.ok(!/\bundefined\b|\[object Object\]|\bNaN\b/.test(text));
    assert.match(await p.textContent('#page'), /^1 \/ 3$/);
    assert.deepEqual(errors, []);
    console.log('atlas reader ok', data.counts.ids, data.counts.authoredRefs, data.counts.compiledRefs);
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exit(1); });
