'use strict';
// Build the offline reading edition from trusted project Markdown only.
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const { marked } = require('marked');

const root = path.resolve(__dirname, '..');
const read = file => fs.readFileSync(path.join(root, file), 'utf8').replace(/\r\n/g, '\n');
const escape = s => s.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;');
const sources = [
  ['ROADMAP.md', 'Roadmap'],
  ['docs/ARCHITECTURE.md', 'Architecture'],
  ['docs/VERIFICATION.md', 'Verification'],
  ['HANDOFF.md', 'Two workers']
];
const ids = new Set();
const phases = [];
const links = [];
const pages = [];
let edition;
for (const [file, group] of sources) {
  const [preface, ...chapters] = read(file).trim().split(/^## /m);
  assert(preface.startsWith('# ') && chapters.length, 'Expected chapters in ' + file);
  if (group === 'Roadmap') edition = preface.split('\n').find(line => line.startsWith('**Planning')).replaceAll('**', '');
  else assert.equal(preface.trim().split('\n').length, 1, 'Move the preface into the first chapter');
  links.push('<h2>' + group + '</h2>');
  for (const chapter of chapters) {
    const [heading, ...lines] = chapter.split('\n');
    const phase = /^(P\d+) · (.+)$/.exec(heading);
    const title = phase ? phase[2] : heading;
    const code = phase ? phase[1] : '';
    const id = (code || title).toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/-+$/, '');
    assert(id && !ids.has(id), 'Duplicate or missing chapter ID ' + id);
    ids.add(id);
    if (phase) phases.push(code);
    const body = lines.join('\n');
    if (phase) {
      for (const item of ['**Depends on**', '**Outcome**', '**Deliver**', '**Exit**', '### Work packages']) {
        assert(body.includes(item), code + ' lacks ' + item);
      }
      const tasks = [...body.matchAll(/^- \*\*(P\d+\.\d+) · /gm)].map(match => match[1]);
      assert(tasks.length >= 4);
      tasks.forEach((task, i) => assert.equal(task, code + '.' + (i + 1)));
    }
    const badge = code ? '<span>' + code + '</span>' : '';
    links.push('<a href="#' + id + '">' + badge + escape(title) + '</a>');
    const markup = marked.parse(body, { gfm: true })
      .replaceAll('href="../', 'href="')
      .replaceAll('href="HANDOFF.md"', 'href="#worker-start"')
      .replaceAll('<table>', '<div class="table" tabindex="0" role="region" aria-label="Scrollable data table"><table>')
      .replaceAll('</table>', '</table></div>')
      .replaceAll('<p><strong>Exit</strong>', '<p class="exit"><strong>Exit</strong>')
      .replaceAll('<p><strong>Depends on</strong>', '<p class="meta"><strong>Depends on</strong>')
      .replaceAll('<p><strong>Deliver</strong>', '<p class="deliver"><strong>Deliver</strong>');
    pages.push('<article id="' + id + '" data-group="' + group + '" tabindex="-1">' +
      '<div class="eyebrow">' + group + (code ? ' &nbsp; / &nbsp; ' + code : '') + '</div>' +
      '<h1>' + escape(title) + '</h1>' + markup + '</article>');
  }
}
assert.deepEqual(phases, Array.from({ length: 11 }, (_, i) => 'P' + i));
const html = read('tools/reader.html')
  .replace('/*EDGE_HUD*/', () => read('edgedb/type.css') + read('edgedb/hud.css'))
  .replace('<!--EDITION-->', () => escape(edition))
  .replace('<!--NAV-->', () => links.join('\n'))
  .replace('<!--ARTICLES-->', () => pages.join('\n'));
for (const [, link] of html.matchAll(/href="([^"]+)"/g)) {
  if (link.startsWith('#')) assert(ids.has(link.slice(1)), 'Missing chapter ' + link);
  else if (!link.startsWith('https://')) assert(fs.existsSync(path.join(root, link.split('#')[0])), 'Broken local link ' + link);
}
if (process.argv.includes('--check')) {
  if (read('ROADMAP.html') !== html) throw new Error('Stale edition. Run node tools/build-roadmap.cjs');
} else {
  fs.writeFileSync(path.join(root, 'ROADMAP.html'), html);
}
console.log('EDGEdb reading edition · ' + pages.length + ' sections · ' + phases.length + ' phases · ' +
  (process.argv.includes('--check') ? 'current' : 'built'));
