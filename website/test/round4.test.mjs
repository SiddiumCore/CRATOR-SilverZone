import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFile, readdir, stat, writeFile} from 'node:fs/promises';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {filmSlot} from '../src/film.mjs';

const read = name => readFile(new URL(`../${name}`, import.meta.url), 'utf8');

test('the absent film uses a static frame; a ready film has manual sound playback and a poster', async () => {
  const config = JSON.parse(await read('config.json'));
  assert.equal(config.FILM_READY, false);
  const home = await read('dist/index.html');
  assert.match(home, /data-film-fallback/);
  assert.doesNotMatch(home, /data-hero|data-results|data-player|data-seek|id="see-it"|Watch it work/);
  const assets = {'video/crator-film.mp4': '/film.mp4', 'video/crator-film-poster.webp': '/poster.webp'};
  const ready = filmSlot({ready: true, assets});
  assert.match(ready, /playsinline preload="none"/);
  assert.match(ready, /poster="\/poster.webp"/);
  assert.match(ready, /aria-label="Play CRATOR film with sound"/);
  assert.match(ready, /aria-controls="crator-film"/);
  assert.doesNotMatch(ready.match(/<video([^>]*)>/)[1], /\bautoplay\b|\bmuted\b|\bcontrols=/);
  assert.equal(filmSlot({ready:false, image:'<img alt="sheet">'}).includes('<video'), false);
  await assert.rejects(stat(new URL('../src/hero-data.mjs', import.meta.url)), {code:'ENOENT'});
});

test('turning the film on without the promised files preserves the successful preview', async () => {
  const config = JSON.parse(await read('config.json'));
  config.FILM_READY = true;
  const target = new URL('../.test-runtime/film-missing.json', import.meta.url);
  await writeFile(target, JSON.stringify(config));
  const before = await read('dist/index.html');
  const result = spawnSync(process.execPath, ['build.mjs', '--staging', '--config', fileURLToPath(target)], {
    cwd: fileURLToPath(new URL('../', import.meta.url)), windowsHide:true, encoding:'utf8',
  });
  assert.notEqual(result.status, 0);
  assert.match(result.stderr, /crator-film.mp4/);
  assert.equal(await read('dist/index.html'), before);
});

test('five reading examples have distinct real crops and explicitly optional Google handwriting', async () => {
  const home = await read('dist/index.html');
  assert.match(home, /Bubbles, barcodes, QR codes and handwritten numbers, all on your PC\./);
  const tiles = [...home.matchAll(/<article class="read-tile reveal">([\s\S]*?)<\/article>/g)];
  assert.deepEqual(tiles.map(([,body]) => body.match(/<h3>(.*?)<\/h3>/)[1]),
    ['Filled bubbles', 'Barcodes', 'QR codes', 'Handwritten numbers', 'Handwriting']);
  assert.match(tiles[4][1], /Names and words, with Google's AI if you turn it on\./);
  const paths = tiles.map(([,body]) => body.match(/src="([^"]+)"/)[1]);
  assert.equal(new Set(paths).size, 5);
  for (const path of paths) assert.ok((await stat(new URL('../dist'+path, import.meta.url))).size > 0);
  const shipped = await readdir(new URL('../dist/assets/', import.meta.url));
  assert.ok(shipped.every(name => !/workflow|hero-data/.test(name)));
  const source = await readdir(new URL('../assets/video/', import.meta.url));
  assert.ok(source.every(name => !name.startsWith('workflow')));
});

test('sitemap covers all twelve public canonicals; titles and descriptions are present', async () => {
  const sitemap = await read('dist/sitemap.xml');
  const locations = [...sitemap.matchAll(/<loc>(.*?)<\/loc>/g)].map(m => m[1]);
  const routes = ['', 'features/', 'how-it-works/', 'download/', 'activate/', 'privacy/', 'open-source/',
    'terms/', 'refund/', 'contact/', 'about/', 'pricing/'];
  assert.equal(locations.length, routes.length);
  assert.equal(new Set(locations).size, routes.length);
  for (const route of routes) {
    const canonical = 'https://crator.eleway.in/'+route;
    assert.ok(locations.includes(canonical));
    const html = await read(`dist/${route}index.html`);
    assert.ok(html.includes(`<link rel="canonical" href="${canonical}">`));
    assert.match(html, /<title>[^<]+<\/title>/);
    assert.match(html, /<meta name="description" content="[^"]+">/);
    assert.match(html, /<div class="draft">Launch preview: business details and legal review pending\.<\/div>/);
  }
});
