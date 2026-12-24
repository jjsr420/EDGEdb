'use strict';
// Offline integration checks for the standalone fresh-install report.
const fs = require('node:fs');
const path = require('node:path');
const {fileURLToPath, pathToFileURL} = require('node:url');
const assert = require('node:assert/strict');
const {chromium} = require('playwright');
const root = path.resolve(__dirname,'..');
const file = path.join(root,'artifacts','FreshInstall.html');
const uri = pathToFileURL(file).href;
const read = p => fs.readFileSync(p,'utf8').replace(/\r\n/g,'\n');
const source = read(file);
const template = read(path.join(root,'edgedb','fresh_install.html'));
const [intro,body,tail] = template.split(/<!--(?:STYLE|RESULTS)-->/);
assert.ok(intro && body && tail && source.startsWith(intro) && source.includes(body) && source.endsWith(tail),
  'FreshInstall.html must match the latest template');
const dataset = JSON.parse(source.slice(source.indexOf(body)+body.length,-tail.length));
const receipt = JSON.parse(read(path.join(root,'planning','fresh-install.json')));
assert.deepEqual(dataset.summary,receipt,'Stale embedded comparison');
const {imports,worlds,lipSync,recordCounts,cohorts} = receipt;
const expected = {vendor:12,records:recordCounts.ep1.sharedIds,base:recordCounts.base.otherEditionIds,
  world:worlds.ids,lip:lipSync.ids,resources:27530,videos:3,files:60};
const groups = {
  vendor:{'Cover table':1,'Facial animation':2,'Dodge effect':9},
  records:receipt.recordGroups,
  world:{'Compiled file present':worlds.suppliedIds,'Both missing':worlds.missingIds},
  lip:{'All bindings':lipSync.fullyCoveredIDs,'Some bindings':lipSync.mixedIDs,'No supplied mapping':lipSync.noSuppliedIDs},
  resources:{'External imports':imports.ids,'Default only':imports.defaultOnly,'Soft only':imports.softOnly,
    'Mixed flags':imports.mixed,'No external slot':expected.resources-imports.ids,'Only missing in 2.51':8,
    World:cohorts.world, Material:cohorts.material,Vendor:cohorts.pilot,Gameplay:cohorts.ep1}
};
const fmt = n => n.toLocaleString('en-US');
const size = 14;

(async()=>{
  const browser = await chromium.launch({channel:'chrome', headless:true, args:['--disable-background-networking']});
  try{
    const page = await browser.newPage({offline:true,serviceWorkers:'block',viewport:{width:1440,height:945}});
    page.setDefaultTimeout(6000);
    const errors=[];
    const paths = new Set();
    page.on('pageerror',error=>errors.push(error.message));
    page.on('console',msg=>{if(msg.type()==='error')errors.push(msg.text())});
    page.on('request',request=>{
      const url = new URL(request.url());
      if(!['file:','data:','blob:'].includes(url.protocol))errors.push('Remote request '+url.href);
    });
    await page.goto(uri);
    await require('./check-hud.cjs')(page);
    assert.deepEqual(await page.locator('#nav a').evaluateAll(a=>a.map(x=>x.dataset.key)),Object.keys(expected));
    assert.deepEqual(await page.locator('.metric .val').allTextContents(),['27,530','12 / 12','24 / 24','3 / 3']);

    const summaryFile = await page.locator('header a[download]').evaluate(a=>a.href);
    assert.deepEqual(JSON.parse(read(fileURLToPath(summaryFile))),receipt);
    async function active(tab){
      await page.locator('#nav a[data-key="'+tab+'"][aria-current=page]').waitFor();
      assert.equal(await page.locator('#nav [aria-current=page]').count(),1);
      assert.ok((await page.innerText('#note')).length>30);
      for(const url of await page.locator('a[href]').evaluateAll(links=>links.map(a=>a.href))){
        const parsed = new URL(url);
        assert.equal(parsed.protocol,'file:','Nonlocal link '+url);
        paths.add(fileURLToPath(parsed));
      }
    }
    async function count(n,offset=0){
      const shown = Math.min(n,offset+size);
      const label = n?fmt(offset+1)+'–'+fmt(shown)+' of '+fmt(n)+' results':'No matching entries';
      assert.equal(await page.textContent('#count'),label);
      assert.equal(await page.locator('#rows details').count(),shown-offset);
      assert.equal(await page.isDisabled('#save'),!n);
      assert.equal(await page.isDisabled('#prev'),offset===0);
      assert.equal(await page.isDisabled('#next'),shown===n);
    }
    async function layout(tab){
      const overflow = await page.evaluate(()=>{
        const w=innerWidth;
        return Math.max(document.documentElement.scrollWidth,document.body.scrollWidth)-w;
      });
      assert.ok(overflow<=0,tab+' overflow by '+overflow+'px at '+page.viewportSize().width+'px');
      assert.ok(!/undefined|\[object Object\]|NaN/.test(await page.innerText('#rows')),'Invalid row in '+tab);
    }
    async function download(tab,n,query='',group=''){
      const [item]=await Promise.all([page.waitForEvent('download'),page.click('#save')]);
      assert.equal(item.suggestedFilename(),'EDGEdb-fresh-'+tab+'.json');
      const payload=JSON.parse(read(await item.path()));
      assert.deepEqual([payload.view,payload.group,payload.query,payload.results.length],[tab,group,query,n]);
      for(const k of ['catalog','build','snapshot','scope'])assert.deepEqual(payload[k],receipt[k]);
      assert.deepEqual(payload.evidence,receipt.sources);
      assert.deepEqual(payload.archives,dataset.archives);
      assert.deepEqual(payload.slotOrder,dataset.slotOrder);
      await item.delete();
      return payload.results;
    }
    for(const width of [1440,1024,768,390,320]){
      await page.setViewportSize({width,height:870});
      for(const [tab,total] of Object.entries(expected)){
        const rows=tab==='lip'?dataset.resources.filter(x=>x.map):dataset[tab];
        assert.equal(rows.length,total);
        await page.locator('#nav a[data-key="'+tab+'"]').click();
        await active(tab);
        await count(total);
        assert.equal(await page.inputValue('#search'),'');
        assert.equal(await page.isVisible('#group'),!!groups[tab]);
        const first=page.locator('#rows details').first();
        await first.locator('summary').click();
        const pre=first.locator('pre').first();
        await pre.waitFor();
        const detail=JSON.parse(await pre.textContent());
        for(const [key,v] of Object.entries(rows[0]))assert.deepEqual(detail[key],v,tab+' detail '+key);
        if(tab==='records'){
          assert.equal(detail.name,'RTDB.SquadFenceBase');
          assert.deepEqual(detail.comparison,receipt.fence);
          assert.deepEqual(detail.accessors,dataset.lookup.squadFields);
          assert.deepEqual(detail.typedGetter,dataset.lookup.recordPath.types[detail.candidate]);
        }
        if(tab==='lip'||tab==='resources'){
          assert.deepEqual(detail.slotOrder,dataset.slotOrder);
          assert.ok(detail.archives.length>0 && detail.archives.every(a=>a.name));
        }
        await layout(tab);
        await first.locator('summary').click();
        if(width!==320)continue;
        if(tab==='vendor'){
          const exported=await download(tab,12);
          assert.equal(exported.reduce((n,row)=>n+row.analysis.fields,0),41390);
          assert.deepEqual(exported.slice(0,3).map(row=>row.analysis.cases.length),[19,17,0]);
          for(const [i,item] of exported.entries()){
            const opened=page.locator('#rows details').nth(i);
            await opened.locator('summary').click();
            await opened.locator('pre').waitFor();
            assert.equal(await opened.locator('p strong').innerText(),item.analysis.title);
            assert.ok((await opened.locator('p a[href$=".md"]').getAttribute('href')).endsWith(item.analysis.study+'.md'));
            assert.equal((await opened.locator('p a[href^="Classifications"]').getAttribute('href')),'Classifications.html#q='+encodeURIComponent(item.key));
            assert.ok(item.classification.flags.includes('missing'));
            assert.equal(item.analysis.contentSwapRows,0);
            assert.equal(item.analysis.fields,item.compiledFields);
            assert.deepEqual(item.analysis,receipt.vendor[i].analysis);
            if(item.analysis.cases?.length)assert.ok((await opened.locator('.cases').innerText()).includes(item.analysis.cases[0].name));
            await layout(tab);
            await opened.locator('summary').click();
          }
          for(const q of ['q115_mech_test.ent','sq006_ramen_cook.ent','kerenzikov_dodge_dodge_back_01']){
            await page.fill('#search',q);
            await count(1);
          }
          await page.fill('#search','');
        }
        if(total>size){
          await page.click('#next');
          await count(total,size);
          await page.click('#prev');
          await count(total);
        }
        if(groups[tab]){
          const options=await page.locator('#group option').evaluateAll(a=>a.map(x=>x.value));
          assert.deepEqual(options.sort(),['',...Object.keys(groups[tab])].sort(),tab+' filter choices');
          for(const [key,n] of Object.entries(groups[tab])){
            await page.selectOption('#group',key);
            await count(n);
            await layout(tab);
            if(tab==='resources' && key==='Mixed flags'){
              const rows=await download(tab,n,'',key);
              assert.ok(rows.every(x=>x.default>0 && x.soft>0));
            }
          }
          await page.selectOption('#group','');
        }
        if(tab==='records'){
          await page.selectOption('#group','Items');
          await page.fill('#search','  rtdb.SQUADFENCEBASE  ');
          await count(0);
          await page.selectOption('#group','RTDB');
          await count(1);
          const match=await download(tab,1,'  rtdb.SQUADFENCEBASE  ','RTDB');
          assert.equal(match[0].id,receipt.fence.id);
          await page.selectOption('#group','');
        }
        const sample=rows[0];
        const query=sample.id||sample.key||sample.compiledKey||sample.actualSha256;
        await page.fill('#search',query);
        await count(1);
        const results=await download(tab,1,query);
        assert.deepEqual(results[0],sample);
        await page.fill('#search','__nonexistent_fresh_install_label__');
        await count(0);
      }
      console.log('Fresh install report, all tabs and expanded rows at '+width+'px passed');
    }

    // Hash routes are intentionally independent of transient text-filter state.
    await page.goto(uri+'#view=records&q=RTDB.SquadFenceBase');
    await active('records');
    await count(1);
    assert.equal(await page.inputValue('#search'),'RTDB.SquadFenceBase');
    await page.click('#nav a[data-key=files]');
    await active('files');
    await count(expected.files);
    await page.goBack();
    await active('records');
    await count(1);
    await page.goForward();
    await active('files');
    await count(expected.files);
    await page.fill('#search','__nothing_matched__');
    await count(0);
    await page.click('#nav a[data-key=files]');
    await count(expected.files);
    await page.goto(uri+'#view=unknown');
    await active('vendor');
    await count(expected.vendor);
    const missing=[...paths].filter(p=>!fs.existsSync(p));
    assert.deepEqual(errors,[],'Browser errors or external requests');
    assert.deepEqual(missing,[],'Broken local links');
    console.log('All category counts, JSON exports, paging, deep links, history and local links passed offline');
  }finally{
    await browser.close();
  }
})().catch(e=>{console.error(e);process.exitCode=1});
