'use strict';
// From EDGEdb run node tools/check-evidence.cjs with local Playwright on NODE_PATH.
// Chrome reads the published files and a temporary loopback server only.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const {pathToFileURL, fileURLToPath} = require('node:url');
const {spawn} = require('node:child_process');
const {once} = require('node:events');
const {createInterface} = require('node:readline');
const {chromium} = require('playwright');
const checkHud = require('./check-hud.cjs');

const root = path.resolve(__dirname,'..');
const local = name => path.join(root,name);
const uri = pathToFileURL(local('artifacts/Evidence.html')).href;
const index = JSON.parse(fs.readFileSync(local('planning/evidence.json'),'utf8'));
const byID = new Map(index.rows.map(r=>[r.key,r]));
const methods = Object.keys(index.methods);
const format = n=>n.toLocaleString('en-US');
const widths = [320,390,421,720,721,840,961,1200,1440];
const fullMap = 'depot:10019914969587089628';
const eyebrow = 'depot:8100561727238214562';
const restored = 'depot:10003492020320554045';
const errors = [];
const summary = row=>{
  const {offset,length,sha256,...rest} = row;
  return rest;
};
function readRow(key) {
  const row = byID.get(key);
  const file = fs.openSync(local('planning/evidence.jsonl'),'r');
  const data = Buffer.alloc(row.length);
  try {
    assert.equal(fs.readSync(file,data,0,data.length,row.offset),row.length);
  } finally {fs.closeSync(file)}
  assert.equal(createHash('sha256').update(data).digest('hex'),row.sha256);
  return JSON.parse(data);
}
async function browserPage(browser,origin) {
  const page=await browser.newPage({offline:!origin,serviceWorkers:'block',acceptDownloads:true,
    viewport:{width:1440,height:970}});
  page.setDefaultTimeout(10000);
  page.on('pageerror',e=>errors.push(e.message));
  page.on('console',m=>{if(m.type()==='error')errors.push(m.text())});
  await page.route('**/*',route=>{
    const url = new URL(route.request().url());
    if(['data:','blob:'].includes(url.protocol)||(!origin && url.protocol==='file:')||
        (origin && url.origin===origin))return route.continue();
    errors.push('Nonlocal request '+url.href);
    return route.abort();
  });
  return page;
}
async function fit(page, sizes=widths) {
  await page.evaluate(()=>document.fonts.ready);
  for(const width of sizes) {
    await page.setViewportSize({width,height:970});
    const issues=await page.evaluate(()=>{
      const bad=[];
      if(document.documentElement.scrollWidth>innerWidth)bad.push('document');
      const parts='.hud-top,.stat,.filters,.layout,aside,#results button,.title,#methods article,h2,h3,pre,.question';
      for(const e of document.querySelectorAll(parts)) {
        const rect=e.getBoundingClientRect();
        if(rect.width && (rect.left < -1 || rect.right>innerWidth+1 || e.scrollWidth>e.clientWidth+2))
          bad.push(e.id||e.className||e.nodeName);
      }
      return bad;
    });
    assert.deepEqual(issues,[],'Overflow at '+width+'px '+page.url()+' '+issues);
  }
}
async function selected(page,key) {
  await page.waitForFunction(k=>document.querySelector('.title .meta')?.textContent===k &&
    document.querySelector('#results [aria-current=true]')?.dataset.key===k,key);
  assert.equal(await page.locator('#results [aria-current=true]').count(),1);
  assert.equal(await page.locator('#methods article').count(),6);
}
async function verifyList(page,rows,position=0) {
  const first=Math.floor(position/9)*9;
  const visible=rows.slice(first,first+9);
  const label=rows.length?format(first+1)+'–'+format(first+visible.length)+' / '+format(rows.length):'No results';
  assert.equal(await page.textContent('#count'),label);
  assert.deepEqual(await page.locator('#results button').evaluateAll(btns=>btns.map(b=>b.dataset.key)),
    visible.map(r=>r.key));
  assert.equal(await page.isDisabled('#prev'),first===0);
  assert.equal(await page.isDisabled('#next'),first+9>=rows.length);
  assert.equal(await page.isDisabled('#saveList'),!rows.length);
  if(rows.length)await selected(page,rows[position].key);
  else assert.match(await page.innerText('#detail'),/No matches/i);
}
async function expand(page,key) {
  await selected(page,key);
  const row=readRow(key);
  const cards=page.locator('#methods article');
  assert.equal(await page.textContent('.title h2'),(row.path||row.candidate||row.key).split('\\').pop());
  assert.deepEqual(await page.locator('.chips .flag').allTextContents(),
    ['No direct provider',...(row.flags.includes('risk')?['Potential exposure']:[]),...row.tags.map(t=>index.tags[t])]);
  assert.ok((await page.textContent('.question')).includes(row.question));
  for(const [i,id] of methods.entries()) {
    const card=cards.nth(i);
    assert.ok((await card.locator('h3').textContent()).includes(index.methods[id]));
    assert.equal(await card.locator('p').textContent(),row.methods[id].summary);
    await card.locator('summary').click();
    const json=card.locator('details[open] pre');
    await json.waitFor();
    assert.deepEqual(JSON.parse(await json.textContent()),row.methods[id],id+' detail for '+key);
  }
  await cards.first().locator('summary').click();
  await cards.first().locator('summary').click();
  assert.equal(await cards.locator('pre').count(),6);
  assert.doesNotMatch(await page.innerText('#detail'),/\[object Object\]|\bundefined\b|Could not read/);
  return row;
}
async function download(page,selector,filename) {
  const [d]=await Promise.all([page.waitForEvent('download'),page.locator(selector).click()]);
  try {
    assert.equal(d.suggestedFilename(),filename);
    assert.equal(await d.failure(),null);
    return fs.readFileSync(await d.path(),'utf8');
  } finally {await d.delete()}
}

async function offline(browser) {
  const page=await browserPage(browser);
  await page.goto(uri);
  await verifyList(page,index.rows);
  await checkHud(page);
  assert.equal(await page.isDisabled('#state'),true);
  assert.match(await page.textContent('#stamp'),/165,180/);
  assert.equal(await page.textContent('#scope'),index.scope);
  assert.deepEqual(await page.locator('#files a[download]').evaluateAll(a=>a.map(x=>x.href)),
    ['planning/evidence.json','planning/evidence.jsonl'].map(n=>pathToFileURL(local(n)).href));
  for(const id of ['home','class','twins','guide']) {
    const p=fileURLToPath(await page.locator('#'+id).evaluate(a=>a.href));
    if(!fs.existsSync(p))errors.push('Missing offline link '+p);
  }
  await page.click('#next');await verifyList(page,index.rows,9);
  await page.click('#prev');await verifyList(page,index.rows);
  for(const tag of ['restored','bothEvent','hash','unnamed','']) {
    const stat=page.locator('.stat[data-tag="'+tag+'"]');
    await stat.click();
    const expected=index.rows.filter(r=>!tag||r.tags.includes(tag));
    assert.equal(await stat.getAttribute('aria-pressed'),'true');
    assert.equal(await stat.locator('strong').textContent(),format(expected.length));
    await verifyList(page,expected);
  }
  for(const tag of Object.keys(index.tags)) {
    await page.selectOption('#tag',tag);
    const rows=index.rows.filter(r=>r.tags.includes(tag));
    assert.equal(rows.length,index.counts.tags[tag],tag);
    await verifyList(page,rows);
  }
  await page.click('#clear');
  for(const [i,id] of methods.entries()) {
    await page.selectOption('#method',id);
    assert.equal(await page.isDisabled('#state'),false);
    const states=await page.locator('#state option').evaluateAll(opts=>opts.map(o=>o.value));
    assert.deepEqual(states,['',...Object.keys(index.states[id]).sort()]);
    const state=Object.keys(index.states[id]).sort((a,b)=>index.states[id][a]-index.states[id][b])[0];
    await page.selectOption('#state',state);
    const rows=index.rows.filter(r=>r.states[id]===state);
    assert.equal(rows.length,index.states[id][state]);
    await verifyList(page,rows);
    assert.equal(await page.locator('#methods .focused').count(),1);
    assert.equal(await page.locator('#methods article').nth(i).getAttribute('class'),'focused');
    await page.click('#clear');
  }
  await page.fill('#q','no_such_edge_reference_123xyz');
  await verifyList(page,[]);
  await page.fill('#q','eyebrows_MA_01_blonde.mi');
  await verifyList(page,[byID.get(eyebrow)]);
  await page.selectOption('#kind','parent');
  await page.selectOption('#tag','hash');
  await page.selectOption('#method','implicit');
  await page.selectOption('#state','hash_candidate');
  await verifyList(page,[byID.get(eyebrow)]);
  await expand(page,eyebrow);
  assert.match(await page.textContent('.path'),/Candidate/);
  await fit(page);
  await page.click('#clear');
  await page.selectOption('#tag','bothEvent');
  await page.selectOption('#kind','anims');
  await page.selectOption('#method','behavior');
  await page.selectOption('#state','selected-with-event');
  const grouped=index.rows.filter(r=>r.tags.includes('bothEvent')&&r.kind==='anims'&&r.states.behavior==='selected-with-event');
  assert.equal(grouped.length,313);
  await verifyList(page,grouped);
  await page.click('#results button:nth-child(4)');
  await verifyList(page,grouped,3);
  const current=grouped[3].key;
  const deep=await page.locator('.actions a[href^="#"]').evaluate(a=>a.href);
  assert.equal(deep,page.url());
  await page.reload();
  await selected(page,current);
  for(const [id,expected] of Object.entries({tag:'bothEvent',kind:'anims',method:'behavior',state:'selected-with-event'}))
    assert.equal(await page.inputValue('#'+id),expected);
  const list=JSON.parse(await download(page,'#saveList','EDGEdb-list.json'));
  assert.equal(list.schema,'edgedb.evidence.list.1');
  assert.equal(list.snapshot,index.snapshot);
  assert.equal(list.filters,new URL(deep).hash);
  assert.equal(list.count,313);
  assert.deepEqual(list.rows,grouped.map(summary));
  await page.goto(uri+'#key='+encodeURIComponent(fullMap));
  const row=await expand(page,fullMap);
  assert.ok(row.tags.includes('bothEvent'));
  await fit(page);
  assert.equal(await page.locator('.actions a').first().getAttribute('href'),
    'Classifications.html#q='+encodeURIComponent(fullMap));
  const prefix='EDGEdb-'+fullMap.slice(6);
  const detail=JSON.parse(await download(page,'.actions button.accent',prefix+'.json'));
  assert.deepEqual(detail,{...row,sources:index.sources,scope:index.scope});
  const plain=await download(page,'.actions button:not(.accent)',prefix+'.txt');
  for(const text of [row.key,row.path,row.question,index.scope,...Object.values(index.methods),
    ...Object.values(row.methods).map(v=>v.summary)])assert.ok(plain.includes(text),text);
  await page.goto(uri+'#key='+encodeURIComponent(restored));
  await expand(page,restored);
  await page.goBack();
  await selected(page,fullMap);
  await page.goForward();
  await selected(page,restored);
  // Cross a compression boundary, visit the final partial block and revisit the first.
  for(const i of [95,96,index.rows.length-1,0]) {
    await page.goto(uri+'#key='+encodeURIComponent(index.rows[i].key));
    await selected(page,index.rows[i].key);
    await verifyList(page,index.rows,i);
  }
  await page.goto(uri+'#key=depot%3A0000000000000000000000');
  await page.waitForSelector('#detail p');
  await verifyList(page,[]);
  await page.click('#clear');
  await verifyList(page,index.rows);
  await page.close();
  console.log('Offline evidence passed',index.rows.length,'keys in the index,',Object.keys(index.tags).length,
    'tags, six methods, list / JSON / text exports, deep links, EDGE HUD, 320 to 1440px');
}

async function loopback(browser) {
  if(!fs.existsSync(local('.local/stock251.json'))) {
    console.log('Skipped loopback check because the private stock251 catalog is unavailable');
    return;
  }
  const code=[
    'from edgedb.service import server','from edgedb.storage import HOME','import threading',
    'with server(HOME,0) as s:',
    ' threading.Thread(target=s.serve_forever,daemon=True).start()',
    ' print(s.server_port,flush=True)',' input()',' s.shutdown()'
  ].join('\n');
  const child=spawn('python.exe',['-B','-c',code],{cwd:root,windowsHide:true,stdio:['pipe','pipe','inherit']});
  const lines=createInterface({input:child.stdout});
  try {
    const [port]=await Promise.race([once(lines,'line'),once(child,'exit').then(()=>{throw Error('Loopback server exited')})]);
    assert.match(port,/^\d+$/);
    const origin='http://127.0.0.1:'+port;
    const page=await browserPage(browser,origin);
    const response=await page.goto(origin+'/evidence#key='+encodeURIComponent(restored),{timeout:30000});
    assert.equal(response.status(),200);
    await expand(page,restored);
    await checkHud(page);
    await fit(page,[320,1440]);
    assert.equal(await page.locator('#class').getAttribute('href'),'/classifications');
    assert.equal(await page.locator('.actions a').first().getAttribute('href'),
      '/classifications#q='+encodeURIComponent(restored));
    const api=new URL(await page.locator('#files a').evaluate(a=>a.href));
    assert.equal(api.origin,origin);
    assert.equal(api.pathname,'/api/evidence');
    api.searchParams.set('key',restored);
    const reply=await page.request.get(api.href);
    assert.equal(reply.status(),200);
    const result=await reply.json();
    assert.equal(result.snapshot,index.snapshot);
    assert.deepEqual(result.matches,[readRow(restored)]);
    await page.close();
    console.log('Loopback page and API matched the published evidence');
  } finally {
    lines.close();
    if(child.exitCode===null) {
      const done=once(child,'exit');
      child.stdin.end('\n');
      await done;
    }
  }
}
(async()=>{
  assert.equal(index.rows.length,27530);
  assert.equal(methods.length,6);
  assert.equal(index.counts.tests,165180);
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--disable-background-networking']});
  try {
    await offline(browser);
    await loopback(browser);
    assert.deepEqual(errors,[]);
  } finally {await browser.close()}
})().catch(error=>{console.error(error);process.exitCode=1});
