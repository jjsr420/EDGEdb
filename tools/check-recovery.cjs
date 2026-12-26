// Optional browser smoke test for a running local recovery-v1 explorer.
'use strict';
const assert = require('node:assert/strict');
const { chromium } = require('playwright');

async function check() {
  const port = Number(process.env.EDGEDB_API_PORT ?? 8787);
  assert(Number.isInteger(port) && port > 0 && port <= 65535);
  const origin = 'http://127.0.0.1:' + port;
  const browser = await chromium.launch({ channel: 'chrome', headless: true,
    args: ['--disable-background-networking'] });
  try {
    const page = await browser.newPage();
    page.setDefaultTimeout(120000);
    // No remote fonts, preview service, or external navigation in this check.
    await page.route('**/*', route => new URL(route.request().url()).origin === origin
      ? route.continue() : route.abort());
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    page.on('response', r => {
      const url = new URL(r.url());
      if (url.origin === origin && r.status() >= 400) errors.push(r.status() + ' ' + url.pathname);
    });

    await page.goto(origin);
    await page.locator('.signal-panel').waitFor();
    await page.locator('[data-search-chip="q305"]').click();
    const match = page.locator('.result-row[href^="#/file/"]').first();
    await match.waitFor();
    await match.click();
    await page.getByRole('group', { name: 'Build', exact: true }).waitFor();
    console.log('PASS  Overview, search results and file details');

    await page.locator('[data-nav="library"]').click();
    await page.locator('#libSearch').waitFor();
    assert.equal(await page.locator('button[data-table-peek]').count(), 32);
    await page.locator('button[data-table-name="edb_p8_predictions"]').click();
    const labels = page.locator('.drawer-preview-wrap tbody tr td:nth-child(3)');
    await labels.first().waitFor();
    const rows = await labels.allTextContents();
    assert.equal(rows.length, 15);
    assert.equal(rows.filter(x => x === 'observed').length, 1);
    assert.equal(rows.filter(x => x === 'unobserved').length, 14);
    await page.locator('[data-drawer-close]').click();
    console.log('PASS  32 core tables and 15 P8 labels');

    await page.locator('[data-lib-tab="structures"]').click();
    const schemas = page.locator('button.schema-row');
    assert.equal(await schemas.count(), 73);
    await schemas.first().click();
    await page.locator('.schema-table-row button').first().waitFor();
    assert.deepEqual(errors, []);
    console.log('PASS  73 structure schemas and table navigation');
  } finally {
    await browser.close();
  }
}

check().catch(error => { console.error(error); process.exitCode = 1; });
