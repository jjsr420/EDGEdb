'use strict';
// Exercise the published file reader with a separate copy of the machine-readable index.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {fileURLToPath, pathToFileURL} = require('node:url');
const {chromium} = require('playwright');
const root = path.resolve(__dirname, '..');
const url = pathToFileURL(path.join(root,'artifacts','Classifications.html')).href;
const index = require('../planning/classifications.json');
const fmt = n => n.toLocaleString('en-US');
const params = href => new URLSearchParams(new URL(href).hash.slice(1));
const widths = [1440,1280,1071,960,760,591,590,390,320];
const rows = index.resources;
const pilot = rows.filter(r=>r.cohorts.includes('pilot'));
const record = index.records.find(r=>r.path==='RTDB.SquadFenceBase');
const face = pilot.find(r=>r.path.endsWith('mantisblade_01_enemy_face.anims'));

(async()=>{
  assert.equal(index.catalog,'stock251');
  assert.deepEqual([rows.length,index.records.length,pilot.length],[27530,24,12]);
  const browser = await chromium.launch({channel:'chrome',headless:true,args:['--disable-background-networking']});
  try {
    const context=await browser.newContext({offline:true,serviceWorkers:'block',acceptDownloads:true});
    const errors=[];
    context.on('page',p=>p.on('pageerror',e=>errors.push(e.message)));
    context.on('request',r=>{if(!/^(file|blob|data):/.test(r.url()))errors.push(r.url())});
    context.setDefaultTimeout(12000);
    const p=await context.newPage();
    await p.goto(url);
    await require('./check-hud.cjs')(p);
    assert.deepEqual(await p.evaluate(()=>[db.schema,db.snapshot,db.generation,db.counts,db.labels]),
                     [index.schema,index.snapshot,index.generation,index.counts,index.labels],'Stale embedded index');
    // Validate even entries that appear only on later pages of a long search.
    const broken=await p.evaluate(()=>{
      const invalid=[];
      for(const row of [...db.resources,...db.records]){
        try {
          const detail=evidence(row);
          if(row.studies.some(s=>!detail[s])||/\bundefined\b|\[object Object\]|\bNaN\b/.test(report(row,detail)))
            invalid.push(row.key);
        }catch(e){invalid.push([row.key,e.message])}
        if(invalid.length===5)break;
      }
      return invalid;
    });
    assert.deepEqual(broken,[],'Incomplete source or export evidence');

    async function layout() {
      for(const width of widths){
        await p.setViewportSize({width,height:860});
        const over=await p.evaluate(()=>{
          const nodes=document.querySelectorAll('main,.stats,.tile,.controls,.panel,.bar,.badges,details,summary,pre');
          const out=Array.from(nodes).filter(e=>e.scrollWidth>e.clientWidth+1).map(e=>e.id||e.className||e.tagName);
          if(document.documentElement.scrollWidth>innerWidth)out.push('document');
          return out;
        });
        assert.deepEqual(over,[],'Horizontal overflow at '+width+'px '+p.url());
      }
      await p.setViewportSize({width:1440,height:900});
    }
    async function results(expected,page=0){
      const n=expected.length,start=20*page,end=Math.min(start+20,n);
      const label=n?fmt(start+1)+'–'+fmt(end)+' of '+fmt(n)+' matches':'No matches. Clear the filters to see every ID.';
      await p.waitForFunction(([text,key])=>document.getElementById('count').textContent===text&&
        (!key||document.querySelector('#rows > details > summary')?.textContent.includes(key)),
        [label,expected[start]?.key]);
      const parts=await p.locator('#rows > details > summary').allTextContents();
      assert.equal(parts.length,end-start);
      expected.slice(start,end).forEach((row,i)=>{
        assert(parts[i].includes(row.key),row.key+' absent at '+(start+i));
        assert(parts[i].includes(row.reason),'Missing rationale for '+row.key);
      });
      assert.deepEqual(await p.evaluate(()=>['prev','next','text','json'].map(id=>document.getElementById(id).disabled)),
                       [!page,end===n,!n,!n]);
      assert.equal(await p.textContent('#page'),fmt(page+1)+' / '+fmt(Math.max(1,Math.ceil(n/20))));
      assert.deepEqual(errors,[]);
    }
    async function download(selector,name){
      const [file]=await Promise.all([p.waitForEvent('download'),p.locator(selector).click()]);
      assert.equal(file.suggestedFilename(),'EDGEdb-251-'+name);
      const content=fs.readFileSync(await file.path(),'utf8');
      await file.delete();
      return content;
    }
    async function exported(expected,group){
      const data=JSON.parse(await download('#json',group+'.json'));
      for(const k of ['schema','catalog','snapshot','generation','scope','labels','sources'])assert.deepEqual(data[k],index[k],k);
      assert.equal(data.selection,new URL(p.url()).hash.slice(1));
      assert.equal(data.count,expected.length);
      assert.deepEqual(data.results,expected);
      const text=await download('#text',group+'.txt');
      assert(text.startsWith('EDGEdb · 2.51 · '+fmt(expected.length)+' results'));
      for(const r of expected)assert(text.includes(r.key)&&text.includes(r.reason),'Incomplete text for '+r.key);
      assert.doesNotMatch(text,/\bundefined\b|\[object Object\]|\bNaN\b/);
    }
    async function checkGroup(group){
      const base=index[group],stats=index.counts[group];
      await results(base);
      assert.equal(await p.getAttribute('#'+group,'aria-pressed'),'true');
      assert.equal(await p.isVisible('#cohort'),group==='resources');
      const flags=await p.locator('#stats button').evaluateAll(buttons=>buttons.map(b=>b.dataset.flag));
      assert.deepEqual(flags.sort(),Object.keys(stats.flags).sort());
      for(const flag of flags){
        const tile=p.locator('#stats [data-flag="'+flag+'"]'),expected=base.filter(r=>r.flags.includes(flag));
        assert.equal(await tile.locator('strong').textContent(),fmt(expected.length));
        assert.equal(await tile.locator('span').first().textContent(),index.labels[flag]);
        await tile.click();
        await p.locator('#stats [data-flag="'+flag+'"][aria-pressed=true]').waitFor();
        await results(expected);
        assert.equal(params(p.url()).get('flag'),flag);
        await tile.click();
        await p.locator('#stats [data-flag="'+flag+'"][aria-pressed=false]').waitFor();
        await results(base);
      }
      const reviews=await p.locator('#review option').evaluateAll(nodes=>nodes.map(n=>n.value).filter(Boolean));
      assert.deepEqual(reviews.sort(),Object.keys(stats.review).filter(k=>stats.review[k]).sort());
      for(const review of reviews){
        const expected=base.filter(r=>review==='open'?r.review!=='explained':r.review===review);
        assert.equal(expected.length,stats.review[review]);
        await p.selectOption('#review',review);
        await results(expected);
        assert.equal(params(p.url()).get('review'),review);
      }
      await p.click('#clear');
      await results(base);
      await p.click('#next');
      await results(base,1);
      await p.click('#prev');
      await results(base);
    }

    await layout();
    await checkGroup('resources');
    for(const cohort of ['world','material','base','ep1','external','extra','overlap','pilot']){
      const expected=rows.filter(r=>cohort==='external'?r.slots>0:cohort==='extra'?r.slots===0:
        cohort==='overlap'?r.slots>0&&r.cohorts.length>0:r.cohorts.includes(cohort));
      await p.selectOption('#cohort',cohort);
      await results(expected);
    }
    const pilotUrl=p.url();
    await exported(pilot,'resources');
    await p.selectOption('#kind','anims');
    const facial=pilot.filter(r=>r.kind==='anims');
    await results(facial);
    await p.goBack();
    await results(pilot);
    assert.equal(p.url(),pilotUrl);
    await p.goForward();
    await results(facial);
    await p.selectOption('#review','explained');
    await p.click('[data-flag="closed"]');
    await p.locator('[data-flag="closed"][aria-pressed=true]').waitFor();
    await results(facial.filter(r=>r.review==='explained'&&r.flags.includes('closed')));
    await p.fill('#search','MaNtIsBlAdE_01 face');
    await results([face]);
    await p.fill('#search','no-such-edgedb-match');
    await results([]);
    await p.click('#records');
    await checkGroup('records');
    await exported(index.records,'records');
    await p.selectOption('#kind',record.kind);
    await results([record]);
    await exported([record],'records');
    await p.click('#resources');
    await results(rows);

    async function expanded(row,follow=false){
      const target=url+'#q='+encodeURIComponent(row.key);
      await p.goto(target);
      await results([row]);
      const panel=p.locator('#rows > details[open] .panel');
      await panel.waitFor();
      assert.equal(await p.getAttribute('#'+row.group,'aria-pressed'),'true');
      assert.equal(await p.inputValue('#search'),row.key);
      assert.doesNotMatch(await panel.innerText(),/\bundefined\b|\[object Object\]|\bNaN\b/);
      const links=await panel.locator('a').evaluateAll(a=>a.map(n=>n.href));
      for(const href of links){
        const location=new URL(href);
        assert.equal(location.protocol,'file:');
        assert(fs.existsSync(fileURLToPath(location)),href);
      }
      const self=links.find(h=>h.startsWith(url+'#'));
      assert.equal(params(self).get('q'),row.key);
      assert.equal(params(self).get('group'),row.group);
      const fresh=links.find(h=>h.includes('FreshInstall.html#')),repair=links.find(h=>h.includes('Repairs.html#'));
      assert.equal(params(fresh).get('view'),row.group);
      assert.equal(params(fresh).get('q'),row.id||row.key);
      assert.equal(Boolean(repair),row.group==='records'||row.slots>0);
      if(repair){
        assert.equal(params(repair).get('study'),row.group==='records'?'fences':'refs');
        assert.equal(params(repair).get('catalog'),'stock251');
      }
      await panel.locator('details summary').click();
      await panel.locator('pre').waitFor();
      const {evidence,...summary}=JSON.parse(await panel.locator('pre').textContent());
      assert.deepEqual(summary,row);
      assert.deepEqual(Object.keys(evidence).sort(),[...row.studies].sort());
      const item=JSON.parse(await download('.panel button', (row.id||row.key.slice(6))+'.json'));
      assert.equal(item.count,1);
      assert.deepEqual(item.results,[{...row,evidence}]);
      if(!follow)return;
      await layout();
      for(const href of [fresh,repair].filter(Boolean)){
        const other=await context.newPage();
        try {
          await other.goto(href);
          const isRecord=href===repair&&row.group==='records';
          const field=href===fresh?'#search':isRecord?'#dirSearch':'#q';
          assert.equal(await other.inputValue(field),row.id||row.key,href);
          assert.match(await other.innerText(isRecord?'#dirCount':'#count'),/^1–1 of 1(?: results)?$/,href);
        }finally{await other.close()}
      }
    }
    await expanded(face,true);
    await expanded(rows.find(r=>!r.slots),true);
    await expanded(rows.find(r=>r.flags.includes('compiled')));
    await expanded(rows.find(r=>r.kind==='json'&&r.flags.includes('conditional')));
    await expanded(record,true);
    await expanded(rows.find(r=>r.studies.includes('trace-widgetdeps')));
    const wdPanel=await p.locator('#rows > details[open] .panel').innerText();
    assert(wdPanel.includes('Direct widget references ·'));
    assert(wdPanel.includes('Root fields ·'));
    const links=await p.locator('header a,footer a').evaluateAll(a=>a.map(n=>n.href));
    for(const href of links){
      assert.equal(new URL(href).protocol,'file:');
      assert(fs.existsSync(fileURLToPath(href)),href);
    }
    assert(links.some(h=>h.endsWith('/docs/CLASSIFICATIONS.md')));
    assert(links.some(h=>h.endsWith('/docs/CLASSIFY_RESOURCES.md')));
    assert.deepEqual(errors,[]);
    console.log('Offline classifications passed. Both groups, flags, review states, cohorts, combinations, history, exports, links, EDGE HUD and '+widths.length+' widths.');
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});

