import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFile, readdir} from 'node:fs/promises';
import {execFileSync} from 'node:child_process';

const read = file => readFile(new URL(file, import.meta.url), 'utf8');
test('all shipped video formats use limited-range YUV420 and BT.709', async () => {
  const folder = new URL('../assets/video/', import.meta.url);
  const manifest = JSON.parse(await read('../assets/video/videos.json'));
  const videos = (await readdir(folder)).filter(file => /\.(webm|mp4)$/.test(file));
  // the designer clips come in pairs (videos.json); the hero film is a single MP4
  assert.equal(videos.filter(file => !file.startsWith('crator-film')).length, Object.keys(manifest).length * 2);
  for (const file of videos) {
    const probe = JSON.parse(execFileSync('ffprobe', ['-v','error','-select_streams','v:0','-show_entries',
      'stream=pix_fmt,color_range,color_space,color_primaries,color_transfer','-of','json',
      decodeURIComponent(new URL(file, folder).pathname).replace(/^\/(\w:)/,'$1')], {windowsHide:true,encoding:'utf8'}));
    const stream = probe.streams[0];
    assert.equal(stream.pix_fmt, 'yuv420p', file);
    assert.equal(stream.color_range, 'tv', file);
    assert.equal(stream.color_space, 'bt709', file);
    assert.equal(stream.color_primaries, 'bt709', file);
    assert.equal(stream.color_transfer, 'bt709', file);
  }
});

test('prices have a single config source and purchase enquiries go to email and WhatsApp', async () => {
  const config = JSON.parse(await read('../config.json'));
  assert.equal(config.PRICE_INR, '38,000');
  assert.equal(config.PRICE_USD, '499');
  // The owner's names (13 October 2026): Eleway, a venture of the registered company.
  assert.equal(config.placeholders.BUSINESS_NAME, 'Eleway');
  assert.equal(config.placeholders.PARENT_BUSINESS_NAME, 'Dauren Princely Global Pvt Ltd');
  assert.match(await read('../dist/index.html'), /© 2026 Eleway, a venture of Dauren Princely Global Pvt Ltd\./);
  const pricing = await read('../dist/pricing/index.html');
  assert.match(pricing, /₹38,000/);
  assert.match(pricing, /\$499 outside India/);
  // Buying is by email or WhatsApp whether or not downloads are open.
  assert.match(pricing, /<button[^>]*data-buy-open[^>]*>Talk to us to buy<\/button>/);
  assert.match(pricing, /href="mailto:shop.eleway@gmail.com"/);
  assert.match(pricing, /href="https:\/\/wa.me\/917838944917"/);
  const source = await read('../src/home.mjs') + await read('../build.mjs');
  assert.doesNotMatch(source, /38,000|\$499/);
});

test('legal sources are identical to the app copies and have the new terms', async () => {
  for (const name of ['terms','privacy','refund','contact']) {
    const legal = await read(`../../legal/${name}.md`);
    assert.equal(legal, await read(`../../web/src/legal/${name}.md`), name);
    assert.match(legal, /review: lawyer-pending/);
    assert.doesNotMatch(legal, /virtual\s+machines?|\bVM\b|within 30 days|normally for 365 days/i);
    if (name !== 'contact') assert.match(legal, /## In short\n\n(?:- .+\n){3,5}/);
    if (name !== 'contact') {
      const html = await read(`../dist/${name}/index.html`);
      assert.match(html, /class="legal-summary"/);
      assert.ok(html.indexOf('class="legal-summary"') < html.indexOf('class="contents"'), name);
    }
    if (['terms','refund'].includes(name)) {
      assert.match(legal, /48 hours of purchase/);
      assert.match(legal, /PC.*online|connected to the internet/);
      assert.match(legal, /statutory|mandatory consumer/);
    }
  }
});

test('themes initialise externally before styles and all pages prohibit named demo workarounds', async () => {
  const routes = ['', 'features/', 'how-it-works/', 'download/', 'pricing/', 'about/', 'contact/',
    'terms/', 'privacy/', 'refund/', 'activate/', 'open-source/'];
  for (const route of routes) {
    const html = await read(`../dist/${route}index.html`);
    assert.match(html, /<html lang="en" data-theme="dark">/);
    assert.ok(html.indexOf('theme.') < html.indexOf('<link rel="stylesheet"'));
    assert.match(html, /data-theme-toggle aria-label="Switch to light mode" aria-pressed="false"/);
    assert.match(html, /a venture of/);
    assert.doesNotMatch(html, /virtual\s+machines?|\bVM\b/i);
  }
  const css = await read('../src/site.css');
  assert.match(css, /animation: tab-orbit 7s linear infinite/);
  assert.match(css, /prefers-reduced-motion: reduce[^}]*segmented::before[^}]*animation: none/s);
  assert.doesNotMatch(css, /prefers-color-scheme/);
});
