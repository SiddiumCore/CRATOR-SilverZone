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

test('Home tells our story with AI, measured accuracy and speed, and every required disclosure', async () => {
  const html = await page('');
  for (const phrase of ['8,942', '5,36,520', '6,002', 'Scanning and your own checking take extra',
    'Demo usage statistics are compulsory', 'Optional Google AI', 'a virtual machine has 1,000 scans',
    'Internet is needed at activation and each batch', 'Measured on a 20-core PC', 'AI that knows when to ask',
    '99.4%', '0 of 126', 'Measured, not promised.', 'Have an old sheet?', 'Every student gets their own analysis.']) {
    assert.ok(html.includes(phrase), phrase);
  }
  // Removed on the owner's word: the cursor journey, the "Read on this PC" caption, the old speed heading.
  for (const phrase of ['20 hours', 'By hand', 'by hand', 'Another machine', 'eyebrow', 'journey', 'Read on this PC',
    'Built for whole exams', 'data-cursor']) {
    assert.ok(!html.includes(phrase), phrase);
  }
  assert.equal([...html.matchAll(/class="faq-item"/g)].length, 8);
  assert.match(html, /aria-controls="main-nav"/);
  assert.match(html, /<noscript><link rel="stylesheet" href="\/assets\/no-script\./);
});

test('the hero sheet, its class results and the ranked list all agree', async () => {
  const html = await page('');
  const sheet = JSON.parse(await readFile(path.join(source, 'hero-sheet.json'), 'utf8'));
  const klass = JSON.parse(await readFile(path.join(source, 'class.json'), 'utf8'));
  const speed = await json('../speed.json');
  assert.equal(sheet.score, sheet.answers.filter(answer => answer.correct).length);
  const checks = sheet.answers.filter(answer => answer.check);
  assert.equal(checks.length, 1);
  assert.ok(checks[0].erased && checks[0].correct, 'the flagged answer is the erased-and-changed one, kept correct');
  const row = klass.rows.find(r => r.roll === sheet.roll);
  assert.equal(row.total, sheet.score);
  assert.equal(row.max, sheet.total);
  assert.equal(klass.rows.length, klass.students);
  assert.deepEqual(klass.rows.map(r => r.total), klass.rows.map(r => r.total).sort((a, b) => b - a));
  assert.match(html, new RegExp(`data-rate="${speed.published}"`));
  const current = html.match(/<li class="current" data-current[^>]*>([\s\S]*?)<\/li>/)[1];
  assert.ok(current.includes(sheet.roll) && current.includes(`${sheet.score}/${sheet.total}`));
  const order = html.match(/data-order="([^"]+)"/)[1].split(' ');
  assert.equal(order.length, klass.students - 1);
  assert.ok(!order.some(item => item.startsWith(sheet.roll)));
  for (const value of [sheet.roll, sheet.sheetNo]) assert.ok(html.split(value).length > 3, value);
});

test('every video is self-hosted with a poster, phone and full encodes, and chapters inside its length', async () => {
  const html = await page('');
  const videos = await json('../assets/video/videos.json');
  const tags = [...html.matchAll(/<video\b([^>]*)>([\s\S]*?)<\/video>/g)];
  assert.equal(tags.length, 3);
  for (const [, attributes, inner] of tags) {
    assert.match(attributes, /\bmuted\b/);
    assert.match(attributes, /\bplaysinline\b/);
    assert.match(attributes, /preload="none"/);
    assert.ok(await exists(attributes.match(/data-poster="([^"]+)"/)[1]));
    const sources = [...inner.matchAll(/<source( media="[^"]+")? src="([^"]+)" type="video\/(webm|mp4)">/g)];
    assert.equal(sources.length, 4);
    for (const [, , src] of sources) assert.ok(await exists(src), src);
  }
  const seeks = [...html.matchAll(/data-seek="([\d.]+)"\s+data-until="([\d.]+)"/g)].map(m => [Number(m[1]), Number(m[2])]);
  assert.equal(seeks.length, 4);
  seeks.forEach(([from, until], i) => {
    assert.ok(from < until && until <= videos.workflow.duration);
    if (i) assert.equal(from, seeks[i - 1][1]);
  });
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

test('the accuracy and auto-detect figures on the page are the measured ones', async () => {
  const html = await page('');
  const accuracy = await json('../accuracy.json');
  const detect = JSON.parse(await readFile(path.join(source, 'autodetect.json'), 'utf8'));
  assert.equal(accuracy.answers, accuracy.answersExact + accuracy.answersFlagged + accuracy.answersWrongUnflagged);
  assert.equal(accuracy.answersWrongUnflagged, 0);
  assert.equal(accuracy.doubleFlagged, accuracy.doubleMarks);
  for (const figure of [accuracy.answers, accuracy.answersExact].map(n => n.toLocaleString('en-IN'))) {
    assert.ok(html.includes(figure), figure);
  }
  assert.ok(visible(html).replace(/\s+/g, ' ').includes(`the ${accuracy.answersFlagged} double marks flagged, none wrong`));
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
