'use strict';
// Exercise the generated, file-only reading editions against their saved counts.
const {chromium} = require('playwright');
const {pathToFileURL} = require('node:url');
const path = require('node:path');
const assert = require('node:assert/strict');
const root = path.resolve(__dirname,'..');
const gaps = require('../planning/gaps.json');
const {builds} = require('../planning/calibration.json');
const fmt = n => n.toLocaleString('en-US');

async function layout(page, name) {
  await require('./check-hud.cjs')(page);
  for (const width of [1280,760,390,320]) {
    await page.setViewportSize({width,height:850});
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth),0,name+' overflow '+width);
  }
  await page.setViewportSize({width:1290,height:930});
  await page.evaluate(()=>scrollTo(0,0));
  if (process.argv.includes('--capture')) await page.screenshot({path:path.join(root,'artifacts',name+'.png')});
}

(async()=>{
  const browser=await chromium.launch({channel:'chrome',headless:true});
  try {
    const p=await browser.newPage({offline:true});
    const urls=[], errors=[];
    p.on('pageerror',e=>errors.push(e.message));
    p.on('request',r=>urls.push(r.url()));
    const files=['REPORT.html','artifacts/Unresolved.html'].map(f=>pathToFileURL(path.join(root,f)).href);
    await p.goto(files[0]);
    const classificationIDs=new Set(require('../planning/classifications.json').resources.map(row=>row.key));
    assert.equal(await p.locator('nav a[href="artifacts/Classifications.html"]').innerText().then(s=>s.toLowerCase()),'2.51 classifications ↗');
    const traces=await p.locator('article.trace a[href*="Classifications.html#"]').evaluateAll(links=>links.map(a=>new URLSearchParams(a.hash.slice(1)).get('q')));
    assert.equal(traces.length,2);
    for(const key of traces)assert(classificationIDs.has(key));
    assert.deepEqual(builds.map(b=>b.snapshot),gaps.snapshots);
    const text = await p.locator('body').textContent();
    for(const b of builds) for(const n of [b.headerImports,b.headersDecoded,b.missingImports,b.snapshot])
      assert(text.includes(fmt(n)));
    assert(text.includes('mechanic.app'));
    for(const b of require('../planning/phase2.json').builds) {
      assert(text.includes(fmt(b.forward.occurrences)));
      assert(text.includes(fmt(b.reverse.largestList)));
    }
    await p.locator('#formats summary').click();
    const rows=p.locator('#formats tbody tr:visible');
    await p.fill('#suffix','.mesh');
    assert.equal(await rows.count(),1);
    await p.selectOption('#version','');
    assert.equal(await rows.count(),2);
    await p.selectOption('#status','failed');
    assert.equal(await rows.count(),0);
    await p.click('#reset');
    assert(await rows.count()>100);
    await p.locator('details').evaluateAll(nodes=>nodes.forEach(n=>n.open=true));
    await layout(p,'report');
    await p.locator('details').evaluateAll(nodes=>nodes.forEach(n=>n.open=false));
    const pdf=await p.pdf({format:'A4',printBackground:true});
    console.log('Printed report pages',pdf.toString('latin1').match(/\/Type\s*\/Page\b/g).length);
    await p.locator('a[href="artifacts/Unresolved.html"]').click();
    await p.waitForURL(files[1]);
    const keys=await p.evaluate(()=>data.rows.filter(r=>r[5]).map(r=>r[0]));
    for(const key of keys)assert(classificationIDs.has(key),key);
    const totals=await p.evaluate(()=>[4,5].map(i=>{
      let ids=0, mentions=0;
      for(const row of data.rows){
        if (!row[i]) continue;
        const [distinct,count,refs]=row[i];
        if (new Set(refs.map(r=>r[0])).size!==distinct || refs.length!==distinct ||
            refs.some(([index,n])=>!data.sources[index]||n<1) ||
            refs.reduce((s,r)=>s+r[1],0)!==count) throw Error('Invalid sources for '+row[0]);
        ids++; mentions+=count;
      }
      return {ids,mentions};
    }));
    assert.deepEqual(totals,builds.map(b=>({ids:b.missingImports,mentions:b.missingOccurrences})));
    const total=gaps.both+gaps.only25+gaps.only251;
    const count=async n=>assert((await p.innerText('#result')).endsWith('of '+fmt(n)));
    await count(total);
    await p.click('#next');
    assert((await p.innerText('#result')).startsWith('26'));
    assert.equal(new URLSearchParams(new URL(p.url()).hash.slice(1)).get('page'),'2');
    await p.click('#prev');
    for(const [v,n] of Object.entries({a:gaps.only25,b:gaps.only251,changed:gaps.changedCounts,both:gaps.both})){
      await p.selectOption('#which',v);
      await count(n);
      assert.equal(await p.locator('#rows a[href^="Classifications.html#q="]').count(),v==='a'?0:Math.min(25,n));
    }
    await p.fill('#search','9562379042030747676');
    await count(1);
    assert.equal(await p.locator('#rows a').getAttribute('href'),'Classifications.html#q=depot%3A9562379042030747676');
    await p.goto(files[1]+'#q=depot%3A9562379042030747676');
    await p.waitForFunction(()=>document.getElementById('search').value==='depot:9562379042030747676');
    await count(1);
    assert.equal(await p.inputValue('#which'),'');
    assert((await p.innerText('#rows')).includes('1,047 sources'));
    const first = p.locator('#rows details').first();
    await first.locator('summary').click();
    await first.locator('.source').first().waitFor();
    await first.getByRole('button',{name:'Show more sources'}).first().click();
    assert(await first.locator('.source').count()>=40);
    await p.fill('#search','');
    await p.selectOption('#which','');
    await p.fill('#source','service__vendor_ma.app');
    await count(2);
    await first.locator('summary').click();
    await first.locator('.source').first().waitFor();
    assert((await first.innerText()).includes('Vendor appearance options'));
    await p.fill('#source','');
    await p.selectOption('#type','Animation set');
    await p.fill('#search','mantisblade_01_enemy_face');
    await count(1);
    await p.fill('#search','');
    await p.selectOption('#type','');
    await p.locator('#rows details').first().evaluate(d=>d.open=true);
    await layout(p,'unresolved');
    const plan = pathToFileURL(path.join(root,'ROADMAP.html')).href;
    await p.goto(plan);
    await p.locator('#side a[href="#p2"]').click();
    await p.locator('#p2.active').waitFor();
    await layout(p,'roadmap');
    const sections=await p.locator('article[data-group="Two workers"]').evaluateAll(els=>els.map(x=>x.id));
    assert.equal(sections.length,9);
    assert.equal(sections[0],'worker-start');
    for(const id of sections){
      await p.goto(plan+'#'+id);
      await p.locator('#'+id+'.active').waitFor();
      for(const width of [1370,835,390,320]){
        await p.setViewportSize({width,height:890});
        assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth-innerWidth),0,id+' overflow '+width);
        assert(await p.evaluate(()=>document.querySelector('.active .eyebrow').getBoundingClientRect().top >=
          document.querySelector('header').getBoundingClientRect().bottom),id+' section label behind header');
      }
    }
    assert.deepEqual(errors,[]);
    assert.deepEqual(urls,[...files,plan]);
    console.log('Both offline readers passed. Checked',fmt(total),'unmatched IDs, filters, pagination and layouts.');
  } finally {
    await browser.close();
  }
})().catch(e=>{console.error(e);process.exitCode=1});
