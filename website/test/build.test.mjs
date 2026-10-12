import {test} from 'node:test';
import assert from 'node:assert/strict';
import {execFileSync, spawnSync} from 'node:child_process';
import {readFile, writeFile, mkdir} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';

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
test('production rejects unfilled placeholders before deleting a successful preview', async()=>{
  const before = await readFile(new URL('../dist/index.html',import.meta.url),'utf8');
  const result = spawnSync(process.execPath,['build.mjs','--production'],{cwd:website,encoding:'utf8',windowsHide:true});
  assert.notEqual(result.status,0);
  assert.match(result.stderr,/Production build blocked.*BUSINESS_NAME/);
  assert.equal(await readFile(new URL('../dist/index.html',import.meta.url),'utf8'),before);
});
test('published rate uses all three complete 5,000-sheet runs', async()=>{
  const speed = JSON.parse(await readFile(new URL('../speed.json',import.meta.url),'utf8'));
  for (const result of [speed]) {
    assert.equal(result.rounds.length,3);
    const rates = result.rounds.map(run=>run.sheets * 60 / run.wholeSeconds).sort((a,b)=>a-b);
    assert.equal(result.published,Math.floor(rates[1]));
    for (const run of result.rounds) assert.deepEqual(run.counts,{total:5000,ok:5000,review:0,error:0});
  }
  assert.equal(speed.workers,27);
  assert.equal(speed.sheets,5000);
  const template = JSON.parse(await readFile(new URL(`../../${speed.template}`,import.meta.url),'utf8'));
  const labels = Object.values(template.fieldBlocks).flatMap(block => block.fieldLabels);
  const questions = labels.flatMap(label => {
    const [,first,last] = label.match(/^q(\d+)\.\.(\d+)$/);
    return Array.from({length:Number(last)-Number(first)+1},(_,i)=>Number(first)+i);
  });
  assert.deepEqual(questions,Array.from({length:100},(_,i)=>i+1));
  assert.equal(speed.questions,questions.length);
});
test('a filled production config builds, escapes identity text, and restricts connections', async()=>{
  const config = JSON.parse(await readFile(new URL('../config.json',import.meta.url),'utf8'));
  for (const name of Object.keys(config.placeholders)) config.placeholders[name] = 'TEST value';
  Object.assign(config.placeholders, {BUSINESS_NAME:'TEST <script>unsafe</script>', WEBSITE_DOMAIN:'https://site.test',
    DOWNLOAD_URL:'https://download.test/CRATOR.exe',DOWNLOAD_SHA256:'a'.repeat(64),
    SUPPORT_EMAIL:'support@test.invalid',GRIEVANCE_EMAIL:'grievance@test.invalid'});
  config.API_BASE = 'https://api.test';
  await mkdir(new URL('../.test-runtime/',import.meta.url),{recursive:true});
  const testConfig = new URL('../.test-runtime/production_TEST.json',import.meta.url);
  await writeFile(testConfig,JSON.stringify(config));
  try {
    execFileSync(process.execPath,['build.mjs','--production','--config',fileURLToPath(testConfig)],
      {cwd:website,windowsHide:true});
    const html = await readFile(new URL('../dist/privacy/index.html',import.meta.url),'utf8');
    assert.ok(!html.includes('{{'));
    assert.ok(html.includes('&lt;script&gt;unsafe&lt;/script&gt;'));
    const headers = await readFile(new URL('../dist/_headers',import.meta.url),'utf8');
    assert.match(headers,/connect-src 'self' https:\/\/cloudflareinsights\.com https:\/\/api\.test;/);
    assert.match(headers,/frame-ancestors 'none'/);
    assert.ok(!headers.includes('unsafe-inline'));
  } finally {execFileSync(process.execPath,['build.mjs'],{cwd:website,windowsHide:true});}
});
