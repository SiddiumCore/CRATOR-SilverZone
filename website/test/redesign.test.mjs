import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFile, readdir, stat} from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const dist = fileURLToPath(new URL('../dist/', import.meta.url));
const source = fileURLToPath(new URL('../src/', import.meta.url));
const json = async file => JSON.parse(await readFile(fileURLToPath(new URL(file, import.meta.url)), 'utf8'));
async function files(folder) {
  const result = [];
  for (const entry of await readdir(folder, {withFileTypes: true})) {
    const target = path.join(folder, entry.name);
    result.push(...(entry.isDirectory() ? await files(target) : [target]));
  }
  return result;
}
const page = route => readFile(path.join(dist, route, 'index.html'), 'utf8');
const visible = html => html.replace(/<script[\s\S]*?<\/script>/g, '').replace(/<[^>]+>/g, ' ');
const exists = async uri => (await stat(path.join(dist, uri.slice(1)))).isFile();

test('every built page obeys the unchanged strict script and style policy', async () => {
  for (const file of (await files(dist)).filter(file => /\.(html|svg)$/.test(file))) {
    const html = await readFile(file, 'utf8');
    assert.doesNotMatch(html, /<style\b|\sstyle\s*=|\son[a-z]+\s*=/i, file);
    for (const script of html.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/gi)) {
      assert.match(script[1], /src="\/assets\//, file);
      assert.equal(script[2].trim(), '', file);
    }
    assert.doesNotMatch(html, /(?:src|srcset|poster)="(?:https?:|data:|\/\/)/, file);
  }
  const headers = await readFile(path.join(dist, '_headers'), 'utf8');
  assert.match(headers, /media-src 'self'/);
  assert.ok(!headers.includes('unsafe-inline'));
});

test('fonts and images are self-hosted and reduced motion is honoured', async () => {
  const css = await readFile(path.join(source, 'site.css'), 'utf8');
  const motion = await readFile(path.join(source, 'motion.mjs'), 'utf8');
  assert.match(css, /prefers-reduced-motion:\s*reduce/);
  assert.match(motion, /prefers-reduced-motion: reduce/);
  assert.match(css, /font-weight:\s*100 900/);
  const built = (await files(path.join(dist, 'assets'))).find(file => /site\.[0-9a-f]+\.css$/.test(file));
  for (const match of (await readFile(built, 'utf8')).matchAll(/url\("([^"]+)"\)/g)) {
    assert.ok(match[1].startsWith('/assets/'), match[1]);
  }
});

test('Home uses the owner-approved plain copy, measured speed and exact FAQ order', async () => {
  const html = await page('');
  const speed = await json('../speed.json');
  for (const phrase of [speed.published.toLocaleString('en-IN'), (speed.published*60).toLocaleString('en-IN'),
    `Over ${(Math.floor(speed.published/1000)*1000).toLocaleString('en-IN')} OMR sheets a minute. On just one PC.`,
    'A faster PC can go even faster.', 'See the PC we timed it on',
    'Reads everything on the sheet.', 'Your data is completely yours.', 'Find the fields',
    'Every student gets a report.', 'Fast. Really fast.', '₹38,000', '$499', '48 hours',
    'never needs the internet again', '1 year of updates', 'Tap a field to see it on the sheet.']) {
    assert.ok(html.includes(phrase), phrase);
  }
  for (const phrase of ['99.4%', '0 of 126', '6,002', 'Watch it happen in the app', 'video/autodetect',
    'Every bubble, including the doubtful ones', 'Handwriting figures:']) assert.ok(!html.includes(phrase), phrase);
  assert.ok(html.indexOf('id="faq"') < html.indexOf('Try it on your own sheets.'));
  assert.equal([...html.matchAll(/class="home-index"/g)].length, 1);
  const questions = [...html.matchAll(/class="faq-item"><summary>(.*?)<svg/g)].map(m => m[1]);
  assert.deepEqual(questions, ["What's in the free demo?", 'Do I need an OMR machine?', 'What scanner do I need?',
    'Does it need the internet?', 'Can it read handwriting?', "Are my students' sheets uploaded?", 'What does it cost?',
    'Can I move it to a new PC?', "What if it's not right for us?", 'Does it run on Mac?']);
  // Removed on the owner's word: the cursor journey, the "Read on this PC" caption, the old speed heading.
  for (const phrase of ['20 hours', 'By hand', 'by hand', 'Another machine', 'eyebrow', 'journey', 'Read on this PC',
    'Built for whole exams', 'data-cursor']) {
    assert.ok(!html.includes(phrase), phrase);
  }
  assert.equal([...html.matchAll(/class="faq-item"/g)].length, 10);
  assert.match(html, /aria-controls="main-nav"/);
  assert.match(html, /<noscript><link rel="stylesheet" href="\/assets\/no-script\./);
});

test('designer video retains self-hosted posters, phone and full encodes', async () => {
  const html = await page('');
  const videos = await json('../assets/video/videos.json');
  // the hero film (id="crator-film") plays with sound on request; round4.test.mjs covers it
  const tags = [...html.matchAll(/<video\b([^>]*)>([\s\S]*?)<\/video>/g)]
    .filter(([, attributes]) => !/id="crator-film"/.test(attributes));
  assert.equal(tags.length, 1);
  for (const [, attributes, inner] of tags) {
    assert.match(attributes, /\bmuted\b/);
    assert.match(attributes, /\bplaysinline\b/);
    assert.match(attributes, /preload="none"/);
    assert.ok(await exists(attributes.match(/ poster="([^"]+)"/)[1]));
    assert.doesNotMatch(attributes, /\bcontrols\b/);
    const sources = [...inner.matchAll(/<source( media="[^"]+")? src="([^"]+)" type="video\/(webm|mp4)">/g)];
    assert.equal(sources.length, 4);
    for (const [, , src] of sources) assert.ok(await exists(src), src);
  }
  const tabs = [...html.matchAll(/role="tab" class="part"[\s\S]*?data-clip-name="([^"]+)"([\s\S]*?)>/g)];
  assert.equal(tabs.length, 5);
  for (const [, name, rest] of tabs) {
    assert.ok(videos[name] && videos[`${name}-m`], name);
    for (const uri of rest.matchAll(/data-(?:phone-)?(?:webm|mp4|poster)="([^"]+)"/g)) assert.ok(await exists(uri[1]), uri[1]);
  }
});

test('the student analysis comes from the class record: one dialog per shown student, 40 answers each', async () => {
  const html = await page('');
  const klass = JSON.parse(await readFile(path.join(source, 'class.json'), 'utf8'));
  const shown = klass.rows.filter(row => row.answers);
  const templates = [...html.matchAll(/<template data-student="(\d+)">([\s\S]*?)<\/template>/g)];
  assert.deepEqual(templates.map(t => t[1]), shown.map(row => row.roll));
  for (const [, roll, body] of templates) {
    const row = shown.find(r => r.roll === roll);
    assert.equal([...body.matchAll(/class="verdict (correct|wrong|blank|multi|partial)"/g)].length, 40);
    assert.equal(row.answers.filter(a => a[3] === 'correct').length, row.total, roll);
    for (const uri of body.matchAll(/src="([^"]+)"/g)) assert.ok(await exists(uri[1]), uri[1]);
    assert.ok(html.includes(`data-open="${roll}"`));
  }
});

test('the auto-detect figures and field buttons come from the actual detected sheet', async () => {
  const html = await page('');
  const detect = JSON.parse(await readFile(path.join(source, 'autodetect.json'), 'utf8'));
  const bubbles = detect.items.filter(item => !['barcode','icr'].includes(item.kind)).length;
  assert.ok(html.includes(`Found ${bubbles} bubble blocks and ${detect.items.length-bubbles} boxes in ${(detect.stats.ms/1000).toFixed(1)} seconds.`));
  assert.equal([...html.matchAll(/<button[^>]*data-found-item=/g)].length, detect.items.length);
  assert.equal([...html.matchAll(/data-found="\d+"/g)].length, detect.items.length);
  assert.equal([...html.matchAll(/data-found-item="\d+"/g)].length, detect.items.length);
  assert.ok(detect.items.some(item => item.kind === 'barcode' && item.value === '40817236'));
});

test('marketing pages carry no dashes as decoration and no third-party organisation name', async () => {
  for (const route of ['', 'features', 'how-it-works']) {
    const text = visible(await page(route));
    assert.doesNotMatch(text, /[–—]/, route);
  }
  for (const file of (await files(dist)).filter(file => /\.(html|json|txt|mjs|css)$/.test(file))) {
    assert.doesNotMatch(await readFile(file, 'utf8'), /silver\s?zone/i, file);
  }
});

test('Home stays inside the code, hero and complete-scroll budgets, and every file fits Pages', async () => {
  const weights = JSON.parse(await readFile(path.join(dist, 'page-weights.json'), 'utf8'));
  const home = weights.find(entry => entry.page === 'home');
  assert.ok(home.htmlCssJsGzipBytes <= 120_000, home.htmlCssJsGzipBytes);
  assert.ok(home.heroImagesAndFontsBytes <= 150_000, home.heroImagesAndFontsBytes);
  assert.ok(home.maxFullScrollBytes <= 1_600_000, home.maxFullScrollBytes);
  for (const file of await files(dist)) assert.ok((await stat(file)).size < 25 * 1024 * 1024, file);
});
