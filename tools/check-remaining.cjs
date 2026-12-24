'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const {chromium} = require('playwright');
const root = path.resolve(__dirname, '..');
const url = pathToFileURL(path.join(root, 'artifacts', 'RemainingTrace.html')).href;
const data = require(path.join(root, 'planning', 'trace-remaining.json'));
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
    assert.equal(await p.locator('.card').count(), 6);
    const cards = await p.locator('.card .value').allTextContents();
    assert.deepEqual(cards, ['170', '116', '54', '48', '1', '5']);
    assert.match(await p.textContent('h1'), /Remaining stock gaps traced \(165 resources \+ 5 records\)/);
    const links = await p.locator('.page-links a').evaluateAll(as => as.map(a => a.getAttribute('href')));
    assert.ok(links.includes('../planning/trace-remaining.json'));
    assert.ok(links.includes('../docs/TRACE_REMAINING.md'));
    assert.ok(links.includes('Classifications.html'));
    await p.waitForFunction(() => document.querySelectorAll('#tbody tr').length === 170);
    assert.equal(await p.textContent('#count'), '170 of 170 rows');
    await p.selectOption('#cat', 'unowned-confirmed');
    assert.equal(await p.textContent('#count'), '48 of 170 rows');
    assert.equal(await p.locator('#tbody tr').count(), 48);
    await p.selectOption('#cat', 'orphan-confirmed');
    assert.equal(await p.textContent('#count'), '5 of 170 rows');
    let text = await p.locator('#tbody').textContent();
    assert.ok(text.includes('Orphan TweakDB record candidate'));
    assert.ok(!/undefined|\[object Object\]|NaN/.test(text));
    await p.selectOption('#cat', '');
    await p.fill('#q', 'depot:10238372031910139762');
    assert.equal(await p.textContent('#count'), '1 of 170 rows');
    const row = p.locator('#tbody tr').first();
    assert.ok((await row.textContent()).includes('491 host owners'));
    assert.equal(await row.locator('a').getAttribute('href'),
                 'Classifications.html#group=resources&q=depot%3A10238372031910139762');
    await p.fill('#q', 'tdb:132942646175');
    assert.equal(await p.textContent('#count'), '1 of 170 rows');
    assert.equal(await p.locator('#tbody tr a').first().getAttribute('href'),
                 'Classifications.html#group=records&q=tdb%3A132942646175');
    await p.fill('#q', '');
    await p.selectOption('#cat', 'unselected-confirmed');
    assert.equal(await p.textContent('#count'), '1 of 170 rows');
    for (const width of [1440, 960, 760, 591, 390, 320]) {
      await p.setViewportSize({width, height: 860});
      const over = await p.evaluate(() => {
        if (document.documentElement.scrollWidth > innerWidth) return ['document'];
        return Array.from(document.querySelectorAll('.wrap,.controls')).filter(e => e.scrollWidth > e.clientWidth + 1).map(e => e.className);
      });
      assert.deepEqual(over, [], 'overflow at ' + width);
    }
    await p.setViewportSize({width: 1440, height: 900});
    await p.selectOption('#cat', '');
    const [file] = await Promise.all([p.waitForEvent('download'), p.click('#export')]);
    assert.equal(file.suggestedFilename(), 'remaining-stock-gaps-trace.json');
    const exported = JSON.parse(fs.readFileSync(await file.path(), 'utf8'));
    await file.delete();
    assert.equal(exported.length, 170);
    assert.equal(exported.find(r => r.key === 'tdb:132942646175').cls, 'orphan-record');
    assert.deepEqual(errors, []);
    console.log('remaining gaps reader ok', data.counts.total, data.counts.referencedResources, data.counts.stillUnexplained);
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exit(1); });
