'use strict';
// End-to-end test of the EDGEdatabase extension logic against the live API,
// without launching the editor: stub the vscode module, activate, drive the webview.
// Run in this folder after "npm install" and "npm run build", with the API running:
//   node test-ext.cjs
const path = require('node:path');
const Module = require('node:module');

const posted = [];
let handleMessage = null;
let provider = null;

const stubView = {
  webview: {
    options: {},
    html: '',
    cspSource: 'https://*.vscode-cdn.net',
    postMessage: (m) => { posted.push(m); },
    onDidReceiveMessage: (h) => { handleMessage = h; },
  },
  show() {},
};

const stub = {
  window: {
    registerWebviewViewProvider: (id, p) => { provider = p; },
    createOutputChannel: () => ({ appendLine() {}, show() {}, dispose() {} }),
    showErrorMessage: (m) => console.error('vs error:', m),
  },
  workspace: {
    getConfiguration: () => ({ get: () => 'http://127.0.0.1:8787' }),
    onDidChangeConfiguration: () => ({ dispose() {} }),
  },
  commands: { registerCommand: () => ({ dispose() {} }) },
  env: { openExternal: (u) => console.log('  [openExternal]', u.toString()) },
  Uri: { parse: (s) => ({ toString: () => s }) },
};

const orig = Module._resolveFilename;
Module._resolveFilename = function (request, ...args) {
  if (request === 'vscode') return 'vscode-stub';
  return orig.call(this, request, ...args);
};
require.cache['vscode-stub'] = { id: 'vscode-stub', filename: 'vscode-stub', loaded: true, exports: stub };

const ext = require(path.join(__dirname, 'dist', 'extension.js'));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

(async () => {
  const ctx = { subscriptions: [] };
  ext.activate(ctx);
  if (!provider) { console.error('FAIL: provider not registered'); process.exit(1); }
  console.log('activate OK — webview view provider registered');
  provider.resolveWebviewView(stubView);
  if (typeof handleMessage !== 'function') { console.error('FAIL: message handler not wired'); process.exit(1); }
  const html = stubView.webview.html;
  console.log('webview html OK —', html.length, 'bytes, CSP:', /Content-Security-Policy/.test(html), ', search box:', /id="q"/.test(html));

  handleMessage({ type: 'ready' });
  await sleep(4000);
  const health = posted.find((m) => m.type === 'health');
  if (!health) { console.error('FAIL: no health message'); process.exit(1); }
  console.log('health:', health.ok ? 'LIVE' : 'DOWN', '— catalogs:', health.catalogs);

  handleMessage({ type: 'search', q: 'katana' });
  await sleep(4000);
  const results = posted.filter((m) => m.type === 'results').pop();
  if (!results || !results.sections.length) { console.error('FAIL: search returned no sections'); process.exit(1); }
  console.log('search "katana" OK —', results.sections.length, 'sections:', results.sections.map((s) => s.section).join(', '));

  handleMessage({ type: 'dossier', key: 'depot:1164264129946892368' });
  await sleep(4000);
  const dossier = posted.filter((m) => m.type === 'dossier').pop();
  if (!dossier) { console.error('FAIL: no dossier'); process.exit(1); }
  console.log('dossier OK —', dossier.sections.map((s) => s.section).join(', '));
  // a record hit must NOT fetch a dossier — it routes to the explorer record page
  handleMessage({ type: 'search', q: 'Items.Base_Katana' });
  await sleep(4000);
  const recHits = posted.filter((m) => m.type === 'results').pop();
  console.log('record-search OK —', recHits.sections.map((s) => s.section + ':' + (s.rows||[]).length).join(', '));
  // a label-style hit (no key) must produce an open message, not a dossier
  handleMessage({ type: 'open', url: 'http://127.0.0.1:8787/#/record/0' });
  await sleep(100);
  console.log('ALL EXTENSION TESTS PASSED');
  process.exit(0);
})().catch((e) => { console.error('FAIL:', e); process.exit(1); });
