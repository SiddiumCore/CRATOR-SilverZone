import {test} from 'node:test';
import assert from 'node:assert/strict';
import {execFileSync, spawnSync} from 'node:child_process';
import {readFile, writeFile, mkdir} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';

const website = fileURLToPath(new URL('../',import.meta.url));
test('production rejects unfilled placeholders before deleting a successful preview', async()=>{
  const before = await readFile(new URL('../dist/index.html',import.meta.url),'utf8');
  const result = spawnSync(process.execPath,['build.mjs','--production'],{cwd:website,encoding:'utf8'});
  assert.notEqual(result.status,0);
  assert.match(result.stderr,/Production build blocked.*BUSINESS_NAME/);
  assert.equal(await readFile(new URL('../dist/index.html',import.meta.url),'utf8'),before);
});
test('a filled production config builds, escapes identity text, and restricts connections', async()=>{
  const config = JSON.parse(await readFile(new URL('../config.json',import.meta.url),'utf8'));
  for (const name of Object.keys(config.placeholders)) config.placeholders[name] = 'TEST value';
  Object.assign(config.placeholders, {BUSINESS_NAME:'TEST <script>unsafe</script>', WEBSITE_DOMAIN:'https://site.test',
    DOWNLOAD_URL:'https://download.test/CRATOR.exe',DOWNLOAD_SHA256:'a'.repeat(64),
    REFUND_DAYS:'7',SUPPORT_EMAIL:'support@test.invalid',GRIEVANCE_EMAIL:'grievance@test.invalid'});
  config.API_BASE = 'https://api.test';
  await mkdir(new URL('../.test-runtime/',import.meta.url),{recursive:true});
  const testConfig = new URL('../.test-runtime/production_TEST.json',import.meta.url);
  await writeFile(testConfig,JSON.stringify(config));
  try {
    execFileSync(process.execPath,['build.mjs','--production','--config',fileURLToPath(testConfig)],{cwd:website});
    const html = await readFile(new URL('../dist/privacy/index.html',import.meta.url),'utf8');
    assert.ok(!html.includes('{{'));
    assert.ok(html.includes('&lt;script&gt;unsafe&lt;/script&gt;'));
    const headers = await readFile(new URL('../dist/_headers',import.meta.url),'utf8');
    assert.match(headers,/connect-src 'self' https:\/\/api\.test;/);
    assert.match(headers,/frame-ancestors 'none'/);
    assert.ok(!headers.includes('unsafe-inline'));
  } finally {execFileSync(process.execPath,['build.mjs'],{cwd:website});}
});
