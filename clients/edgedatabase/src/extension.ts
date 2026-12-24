import * as vscode from 'vscode';

const CFG = 'edgedatabase.apiUrl';
let baseUrl = 'http://127.0.0.1:8787';

async function api(path: string): Promise<any> {
  const res = await fetch(baseUrl + path, { headers: { accept: 'application/json' } });
  const text = await res.text();
  let data: any = null;
  if (text) { try { data = JSON.parse(text); } catch { data = null; } }
  if (!res.ok) { const e: any = new Error((data && data.error) || `Request failed (${res.status})`); e.status = res.status; throw e; }
  return data;
}

class SearchView implements vscode.WebviewViewProvider {
  public static readonly viewId = 'edgedatabase.search';
  private view?: vscode.WebviewView;

  constructor(private readonly ctx: vscode.ExtensionContext) {}

  resolveWebviewView(view: vscode.WebviewView): void {
    this.view = view;
    view.webview.options = { enableScripts: true };
    view.webview.html = this.html(view);
    view.webview.onDidReceiveMessage(async (msg) => {
      if (msg.type === 'ready') { await this.pushHealth(); this.post({ type: 'base', base: baseUrl }); return; }
      if (msg.type === 'search') {
        const q = String(msg.q ?? '').trim();
        if (q.length < 2) { this.post({ type: 'results', q, sections: [] }); return; }
        try {
          const data = await api(`/api/search?q=${encodeURIComponent(q)}&per=10&deep=1`);
          this.post({ type: 'results', q, sections: data.sections ?? [] });
        } catch (err: any) {
          this.post({ type: 'error', message: err.message });
        }
        return;
      }
      if (msg.type === 'dossier') {
        const key = String(msg.key ?? '');
        try {
          const data = await api(`/api/key/${encodeURIComponent(key)}`);
          this.post({ type: 'dossier', key, sections: data.sections ?? [] });
        } catch (err: any) {
          this.post({ type: 'error', message: err.message });
        }
        return;
      }
      if (msg.type === 'open') {
        const url = vscode.Uri.parse(String(msg.url ?? ''));
        void vscode.env.openExternal(url);
      }
    });
    this.ctx.subscriptions.push(
      vscode.workspace.onDidChangeConfiguration((e) => {
        if (e.affectsConfiguration(CFG)) { baseUrl = readBase(); void this.pushHealth(); this.post({ type: 'base', base: baseUrl }); }
      }),
    );
  }

  private post(msg: any): void { void this.view?.webview.postMessage(msg); }

  private async pushHealth(): Promise<void> {
    try {
      const data = await api('/health');
      this.post({ type: 'health', ok: !!data.ok, catalogs: data.catalogs ?? 0, base: baseUrl });
    } catch {
      this.post({ type: 'health', ok: false, catalogs: 0, base: baseUrl });
    }
  }

  private html(view: vscode.WebviewView): string {
    const nonce = Array.from({ length: 24 }, () => '0123456789abcdef'[Math.floor(Math.random() * 16)]).join('');
    const csp = `default-src 'none'; style-src ${view.webview.cspSource} 'unsafe-inline'; script-src 'unsafe-inline' 'nonce-${nonce}'; font-src ${view.webview.cspSource};`;
    return `<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="${csp}">
<style>
  body { margin:0; padding:10px 12px 20px; background:#08090d; color:#e3e6ee; font:14px/1.5 Rajdhani,'Segoe UI',sans-serif; }
  .kicker { font:500 10px/1 Consolas,monospace; letter-spacing:.16em; text-transform:uppercase; color:#19f3ff; }
  .status { display:flex; align-items:center; gap:7px; margin:8px 0 10px; font:400 11px Consolas,monospace; color:#8a93a8; }
  .dot { width:8px; height:8px; background:${'var(--ok)'}; }
  .ok { background:#5dffa1; } .bad { background:#ff2a52; }
  .searchrow { display:flex; gap:6px; }
  input { flex:1; min-width:0; background:#10131b; border:1px solid #262c3d; border-left:3px solid #19f3ff; color:#e3e6ee; font:500 14px Rajdhani,'Segoe UI',sans-serif; padding:7px 10px; outline:none; }
  input:focus { border-color:#19f3ff; }
  .results { margin-top:12px; }
  .grp { margin-bottom:10px; }
  .grp h3 { margin:0 0 4px; font:500 10px Consolas,monospace; letter-spacing:.12em; text-transform:uppercase; color:#fcee0a; }
  .hit { display:block; padding:6px 8px; border:1px solid #262c3d; border-bottom:0; background:#10131b; color:#e3e6ee; cursor:pointer; }
  .hit:last-of-type { border-bottom:1px solid #262c3d; }
  .hit:hover { background:#151925; }
  .hit .t { display:block; overflow-wrap:anywhere; }
  .hit .s { display:block; color:#8a93a8; font:400 11px Consolas,monospace; overflow-wrap:anywhere; }
  .dossier { margin-top:12px; border:1px solid #262c3d; border-top:3px solid #19f3ff; background:#10131b; padding:10px 12px; }
  .dossier h2 { margin:0 0 8px; font:600 16px 'Chakra Petch','Segoe UI',sans-serif; text-transform:uppercase; overflow-wrap:anywhere; }
  .dossier pre { margin:0; white-space:pre-wrap; overflow-wrap:anywhere; font:400 11px/1.5 Consolas,monospace; color:#c3c9d8; }
  .actions { margin-top:10px; display:flex; gap:8px; }
  .btn { font:500 10px Consolas,monospace; letter-spacing:.08em; text-transform:uppercase; padding:5px 10px; border:1px solid #262c3d; background:#10131b; color:#e3e6ee; cursor:pointer; }
  .btn:hover { border-color:#19f3ff; color:#19f3ff; }
  .btn.y { background:#fcee0a; border-color:#fcee0a; color:#08090d; font-weight:600; }
  .muted { color:#8a93a8; font:400 12px Consolas,monospace; }
  .err { color:#ff2a52; }
</style></head><body>
<div class="kicker">// EDGEdatabase · shipped-file evidence</div>
<div class="status"><span class="dot" id="dot"></span><span id="stat">connecting…</span></div>
<div class="searchrow"><input id="q" type="text" placeholder="Search the archive… (katana, q305, depot:…)" autocomplete="off" spellcheck="false"></div>
<div class="results" id="results"><p class="muted">Type at least two characters. Results group by type — click one for the key dossier.</p></div>
<script nonce="${nonce}">
  const vs = acquireVsCodeApi();
  const q = document.getElementById('q');
  let timer = null; let lastQ = '';
  q.addEventListener('input', () => {
    clearTimeout(timer);
    const v = q.value.trim();
    if (v.length < 2) return;
    timer = setTimeout(() => { lastQ = v; vs.postMessage({ type: 'search', q: v }); }, 260);
  });
  q.addEventListener('keydown', (e) => { if (e.key === 'Enter') { clearTimeout(timer); lastQ = q.value.trim(); vs.postMessage({ type: 'search', q: lastQ }); } });
  window.addEventListener('message', (m) => {
    const msg = m.data;
    const box = document.getElementById('results');
    if (msg.type === 'health') {
      document.getElementById('dot').className = 'dot ' + (msg.ok ? 'ok' : 'bad');
      document.getElementById('stat').textContent = msg.ok ? ('EDGEdb live · ' + msg.catalogs + ' catalog' + (msg.catalogs === 1 ? '' : 's')) : 'API unreachable at ' + msg.base;
      return;
    }
    if (msg.type === 'error') { box.innerHTML = '<p class="muted err">' + esc(msg.message) + '</p>'; return; }
    if (msg.type === 'results') {
      if (!msg.sections.length) { box.innerHTML = '<p class="muted">No matches for “' + esc(msg.q) + '”.</p>'; return; }
      let h = '';
      for (const s of msg.sections) {
        if (!s.rows || !s.rows.length) continue;
        h += '<div class="grp"><h3>' + esc(sectionLabel(s.section)) + '</h3>';
        for (const r of s.rows.slice(0, 10)) {
          const key = r.k || r.key || '';
          const title = r.name || r.path || r.explanation || key || r.doc || '';
          const sub = key || (r.doc || '');
          const url = explorerUrl(s.section, r);
          const dossier = key.indexOf('depot:') === 0;
          h += '<span class="hit" data-url="' + esc(url) + '"' + (dossier ? ' data-key="' + esc(key) + '"' : '') + '><span class="t">' + esc(String(title)) + '</span>' +
               (sub ? '<span class="s">' + esc(String(sub)) + '</span>' : '') + '</span>';
        }
        h += '</div>';
      }
      box.innerHTML = h;
      box.querySelectorAll('.hit').forEach((el) => el.addEventListener('click', () => {
        if (el.dataset.key) vs.postMessage({ type: 'dossier', key: el.dataset.key });
        else vs.postMessage({ type: 'open', url: el.dataset.url });
      }));
      return;
    }
    if (msg.type === 'dossier') {
      const fileUrl = baseUrlOf() + '/#/file/' + encodeURIComponent(msg.key);
      const isRecord = /^tdb:/i.test(msg.key);
      const url = baseUrlOf() + '/#/' + (isRecord ? 'record/' : 'file/') + encodeURIComponent(msg.key);
      let h = '<div class="dossier"><h2>' + esc(msg.key) + '</h2>';
      for (const s of msg.sections) {
        h += '<p class="kicker" style="margin:10px 0 4px;color:#fcee0a">' + esc(sectionLabel(s.section)) + '</p><pre>' + esc(JSON.stringify(s.rows, null, 1)).slice(0, 4000) + '</pre>';
      }
      h += '<div class="actions"><button class="btn y" data-open="' + esc(url) + '">Open in explorer ↗</button>' +
           '<button class="btn" id="back">← Back to results</button></div></div>';
      box.innerHTML = h;
      const back = document.getElementById('back');
      if (back) back.addEventListener('click', () => { vs.postMessage({ type: 'search', q: lastQ }); });
      box.querySelectorAll('[data-open]').forEach((el) => el.addEventListener('click', () => vs.postMessage({ type: 'open', url: el.dataset.open })));
      return;
    }
  });
  function esc(v) { return String(v ?? '').replace(/[&<>"']/g, (c) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
  function explorerUrl(section, r) {
    const enc = encodeURIComponent;
    switch (section) {
      case 'names': return BASE + '/#/file/' + enc(r.k);
      case 'records': return BASE + '/#/record/' + enc(r.k);
      case 'labels': return BASE + '/#/table/s_p4_dictionary/label?eq_k=' + enc(r.k);
      case 'scripts': return BASE + '/#/table/s_p4_scripts/' + (r.tbl === 'literal' ? 'literal' : 'symbol') + '?like_name=' + enc(r.name || '');
      case 'materials': return BASE + '/#/table/s_materials/' + (['look', 'material', 'part'].indexOf(r.tbl) >= 0 ? r.tbl : 'material') + '?like_name=' + enc(r.name || '');
      case 'classifications': return BASE + '/#/table/public/edb_classifications?eq_key=' + enc(r.key);
      case 'scenes': return BASE + '/#/scene/' + enc(r.k);
      case 'world_sectors': return BASE + '/#/sector/' + enc(r.k);
      case 'quest_resources': return BASE + '/#/quest/' + enc(r.k);
      case 'documents': return BASE + '/#/table/public/edb_documents?eq_doc=' + enc(r.doc || '');
      default: return BASE + '/#/search';
    }
  }

  function sectionLabel(k) {
    return ({ names:'Files & names', records:'TweakDB records', labels:'TweakDB labels', scripts:'Script symbols & literals',
      materials:'Materials, looks & parts', classifications:'Explanations', scenes:'Scenes', world_sectors:'World sectors',
      quest_resources:'Quest phases', documents:'Planning documents', edges_in:'Imported by', edges_out:'Imports',
      classification:'Explanation', copies:'Stored copies', providers:'Providers' })[k] || k;
  }
  let BASE = 'http://127.0.0.1:8787';
  function baseUrlOf() { return BASE; }
  window.addEventListener('message', (m) => { if (m.data.type === 'base') BASE = m.data.base; });
  vs.postMessage({ type: 'ready' });
</script></body></html>`;
  }
}

function readBase(): string {
  const v = vscode.workspace.getConfiguration().get<string>(CFG);
  return (v && v.replace(/\/$/, '')) || 'http://127.0.0.1:8787';
}

export function activate(context: vscode.ExtensionContext): void {
  baseUrl = readBase();
  context.subscriptions.push(
    vscode.window.registerWebviewViewProvider(SearchView.viewId, new SearchView(context), { webviewOptions: { retainContextWhenHidden: true } }),
    vscode.commands.registerCommand('edgedatabase.focus', () => {
      void vscode.commands.executeCommand('edgedatabase.search.focus');
    }),
  );
}

export function deactivate(): void {}
