import {test} from 'node:test';
import assert from 'node:assert/strict';
import {execFileSync, spawnSync} from 'node:child_process';
import {readFile, writeFile, mkdir, stat} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import path from 'node:path';

const website = fileURLToPath(new URL('../',import.meta.url));
test('open-source index is small, with complete lazy text files and binary downloads', async () => {
  const index = JSON.parse(await readFile(new URL('../../legal/third_party/index.json', import.meta.url), 'utf8'));
  const html = await readFile(new URL('../dist/open-source/index.html', import.meta.url), 'utf8');
  const home = await readFile(new URL('../dist/index.html', import.meta.url), 'utf8');
  assert.match(home, /href="\/open-source\/"/);
  for (const component of index.components) {
    assert.ok(html.includes(`id="${component.id}"`));
    for (const file of component.files) {
      const binary = /\.(docx|rtf)$/i.test(file);
      const relative = `open-source/files/${component.id}/${file}${binary ? '' : '.txt'}`;
      assert.ok(html.includes(`href="/${relative}"`), relative);
      const original = await readFile(new URL(`../../legal/third_party/${component.id}/${file}`, import.meta.url));
      const published = await readFile(new URL(`../dist/${relative}`, import.meta.url));
      if (binary) {
        assert.deepEqual(published, original, relative);
      } else {
        let text;
        try { text = new TextDecoder('utf-8', {fatal: true}).decode(original); }
        catch { text = new TextDecoder('windows-1252').decode(original); }
        assert.equal(published.toString('utf8'), text, relative);
        assert.ok(html.includes(`data-licence="/${relative}"`));
      }
    }
  }
  const qrcode = await readFile(new URL('../../legal/third_party/qrcode-generator-1.4.4/upstream/LICENSE', import.meta.url), 'utf8');
  const escaped = qrcode.replace(/[&<>"']/g, c => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c]));
  assert.ok(!html.includes(escaped));
  assert.ok(Buffer.byteLength(html) < 160_000, 'licences must remain a small index');
  assert.ok(html.includes('Geist OFL licence'));
});
const stillUnfilled = async () => Object.entries(JSON.parse(await readFile(new URL('../config.json',import.meta.url),'utf8'))
  .placeholders).filter(([, value]) => /\{\{/.test(value)).map(([name]) => name);
test('production rejects unfilled placeholders before deleting a successful preview', async t=>{
  const [unfilled] = await stillUnfilled();
  if (!unfilled) return t.skip('every business detail is filled');
  const before = await readFile(new URL('../dist/index.html',import.meta.url),'utf8');
  const result = spawnSync(process.execPath,['build.mjs','--production'],{cwd:website,encoding:'utf8',windowsHide:true});
  assert.notEqual(result.status,0);
  assert.match(result.stderr,new RegExp(`Production build blocked.*${unfilled}`));
  assert.equal(await readFile(new URL('../dist/index.html',import.meta.url),'utf8'),before);
});
test('published rate floors the measured run and supplies the headline and speed band', async()=>{
  const speed = JSON.parse(await readFile(new URL('../speed.json',import.meta.url),'utf8'));
  for (const result of [speed]) {
    assert.equal(result.rounds.length,1);
    const run = result.rounds[0];
    assert.equal(run.reading,6225.4);
    assert.equal(run.seconds,48.189);
    assert.equal(result.published,Math.floor(run.reading));
    assert.deepEqual(run.counts,{total:5000,ok:4996,review:4,error:0});
    assert.deepEqual(run.workers,{processes:12,threadsPerProcess:2});
  }
  assert.equal(speed.workers,27);
  assert.equal(speed.sheets,5000);
  assert.equal(speed.questions,100);
  assert.equal(speed.date,'2026-10-13');
  assert.equal(speed.sheetLine,'100 questions, with a barcode, roll number and set');
  const html = await readFile(new URL('../dist/index.html',import.meta.url),'utf8');
  for (const text of [speed.published.toLocaleString('en-IN'), (speed.published*60).toLocaleString('en-IN'),
    `Scan over ${speed.published.toLocaleString('en-IN')} sheets in just a minute.`, 'Your work 11X faster.',
    speed.sheetLine, speed.timingLine, '5,000 synthetic sheets',
    '27 (Maximum); 12 processes × 2 threads', '13 October 2026']) assert.ok(html.includes(text),text);
  assert.ok(Math.abs(5000*60/speed.published - 48) < 0.2);
  assert.doesNotMatch(html,/13,666|13,000|8,19,960|Sheets with barcodes or handwriting boxes take a little longer|Start-up and Excel export included/);
  const notes = await readFile(new URL('../dist/speed-notes.txt',import.meta.url),'utf8');
  assert.match(notes,/6,225\.4/);
  assert.doesNotMatch(notes,/13,666|Extra measurement|samples\/sample3/);
  const internalNotes = await readFile(new URL('../SPEED.md',import.meta.url),'utf8');
  assert.match(internalNotes,/13,666\.4322/);
});
test('a filled production config builds, escapes identity text, and restricts connections', async()=>{
  const config = JSON.parse(await readFile(new URL('../config.json',import.meta.url),'utf8'));
  for (const name of Object.keys(config.placeholders)) config.placeholders[name] = 'TEST value';
  Object.assign(config.placeholders, {BUSINESS_NAME:'TEST <script>unsafe</script>', WEBSITE_DOMAIN:'https://site.test',
    DOWNLOAD_URL:'https://download.test/CRATOR.exe',DOWNLOAD_SHA256:'a'.repeat(64),
    MAC_DOWNLOAD_URL:'https://download.test/CRATOR-mac.zip',MAC_DOWNLOAD_SHA256:'b'.repeat(64),
    SUPPORT_EMAIL:'support@test.invalid',GRIEVANCE_EMAIL:'grievance@test.invalid'});
  config.API_BASE = 'https://api.test';
  config.SALES_OPEN = true;
  const runtime = process.env.SHOP_TEST_OUT || fileURLToPath(new URL('../.test-runtime/',import.meta.url));
  await mkdir(runtime,{recursive:true});
  const testConfig = path.join(runtime,'production_TEST.json');
  await writeFile(testConfig,JSON.stringify(config));
  try {
    execFileSync(process.execPath,['build.mjs','--production','--config',testConfig],
      {cwd:website,windowsHide:true});
    const html = await readFile(new URL('../dist/privacy/index.html',import.meta.url),'utf8');
    assert.ok(!html.includes('{{'));
    assert.ok(html.includes('&lt;script&gt;unsafe&lt;/script&gt;'));
    const headers = await readFile(new URL('../dist/_headers',import.meta.url),'utf8');
    assert.match(headers,/connect-src 'self' https:\/\/cloudflareinsights\.com https:\/\/api\.test;/);
    assert.match(headers,/frame-ancestors 'none'/);
    assert.ok(!headers.includes('unsafe-inline'));
    assert.ok(!headers.includes('X-Robots-Tag'));
    assert.match(await readFile(new URL('../dist/robots.txt',import.meta.url),'utf8'), /Allow: \/\nSitemap: https:\/\/site.test\/sitemap.xml/);
    const home = await readFile(new URL('../dist/index.html',import.meta.url),'utf8');
    const pricing = await readFile(new URL('../dist/pricing/index.html',import.meta.url),'utf8');
    const download = await readFile(new URL('../dist/download/index.html',import.meta.url),'utf8');
    assert.match(home,/<a data-sales-cta class="button" href="\/download\/#free-demo">Free demo<\/a>/);
    assert.match(pricing,/<button[^>]*data-buy-open[^>]*>Talk to us to buy<\/button>/);
    assert.match(pricing,/href="\/download\/#free-demo">Try the free demo first<\/a>/);
    assert.match(download,/href="https:\/\/download.test\/CRATOR.exe">(?:<svg[\s\S]*?<\/svg>)?Download CRATOR for Windows<\/a>/);
    assert.match(download,/href="https:\/\/download.test\/CRATOR-mac.zip">(?:<svg[\s\S]*?<\/svg>)?Download CRATOR for Mac<\/a>/);
    assert.ok(download.includes(`Mac ZIP SHA-256: <span class="download-code" id="sha-mac">${'b'.repeat(64)}</span>`));
    assert.doesNotMatch(home+pricing+download,/aria-disabled="true"/);
    for (const route of ['', 'features/', 'how-it-works/', 'download/', 'pricing/', 'about/', 'contact/',
      'terms/', 'privacy/', 'refund/', 'activate/', 'open-source/']) {
      const page = await readFile(new URL(`../dist/${route}index.html`,import.meta.url),'utf8');
      assert.doesNotMatch(page,/<button[^>]*data-sales-cta/);
      const links = [...page.matchAll(/<a([^>]*data-sales-cta[^>]*)>/g)];
      assert.ok(links.length >= 3,route);
      for (const [,attributes] of links) assert.match(attributes,/href="[^"]+"/);
    }
    config.SALES_OPEN = false;
    await writeFile(testConfig,JSON.stringify(config));
    execFileSync(process.execPath,['build.mjs','--production','--config',testConfig],{cwd:website,windowsHide:true});
    const gatedDownload = await readFile(new URL('../dist/download/index.html',import.meta.url),'utf8');
    assert.match(gatedDownload,/<button type="button" aria-disabled="true" title="Coming soon" data-sales-cta class="button">(?:<svg[\s\S]*?<\/svg>)?Download CRATOR for Windows<\/button>/);
    assert.match(gatedDownload,/<button type="button" aria-disabled="true" title="Coming soon" data-sales-cta class="button">(?:<svg[\s\S]*?<\/svg>)?Download CRATOR for Mac<\/button>/);
    assert.doesNotMatch(gatedDownload,/href="https:\/\/download.test/);
    // The Mac values are checked like the Windows ones: a bad hash stops a production build.
    config.placeholders.MAC_DOWNLOAD_SHA256 = 'not-a-hash';
    await writeFile(testConfig,JSON.stringify(config));
    const refused = spawnSync(process.execPath,['build.mjs','--production','--config',testConfig],
      {cwd:website,encoding:'utf8',windowsHide:true});
    assert.notEqual(refused.status,0);
    assert.match(refused.stderr,/MAC_DOWNLOAD_SHA256 must have 64 hexadecimal characters/);
  } finally {execFileSync(process.execPath,['build.mjs','--staging'],{cwd:website,windowsHide:true});}
});

test('staging has no preview banner and allows indexing', async()=>{
  execFileSync(process.execPath,['build.mjs','--staging'],{cwd:website,windowsHide:true});
  const home = await readFile(new URL('../dist/index.html',import.meta.url),'utf8');
  // The owner removed the yellow launch-preview bar once every business detail was in (13 October 2026).
  assert.doesNotMatch(home,/Launch preview|class="draft"/);
  const [unfilled] = await stillUnfilled();
  if (unfilled) {
    const pages = await Promise.all(['about', 'contact', 'terms', 'privacy', 'download']
      .map(page => readFile(new URL(`../dist/${page}/index.html`, import.meta.url), 'utf8')));
    assert.ok(pages.join('').includes(`<mark class="placeholder">{{${unfilled}}}</mark>`), unfilled);
  }
  assert.match(home,/<link rel="canonical" href="https:\/\/crator.eleway.in\/">/);
  assert.match(home,/<meta name="crator-api" content="https:\/\/crator-api.eleway.in">/);
  const headers = await readFile(new URL('../dist/_headers',import.meta.url),'utf8');
  assert.doesNotMatch(headers,/X-Robots-Tag/i);
  assert.equal(await readFile(new URL('../dist/robots.txt',import.meta.url),'utf8'),'User-agent: *\nAllow: /\nSitemap: https://crator.eleway.in/sitemap.xml\n');
  const before = home;
  const invalid = spawnSync(process.execPath,['build.mjs','--staging','--production'],{cwd:website,encoding:'utf8',windowsHide:true});
  assert.notEqual(invalid.status,0);
  assert.equal(await readFile(new URL('../dist/index.html',import.meta.url),'utf8'),before);
});
