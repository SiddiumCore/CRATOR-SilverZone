import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile, writeFile, mkdir, readdir, access} from 'node:fs/promises';
import {spawnSync} from 'node:child_process';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {friendlyShopError, validateDetails} from '../src/buy.mjs';
import {INDIA_STATES} from '../src/buy-page.mjs';
import {COUNTRIES, BLOCKED_COUNTRIES} from '../src/shop-countries.mjs';
import testSiteWorker from '../src/test-site-worker.mjs';

const root = fileURLToPath(new URL('../', import.meta.url));
const read = file => readFile(path.join(root, file), 'utf8');
const config = JSON.parse(await read('config.json'));
const out = process.env.SHOP_TEST_OUT;
const run = (...args) => spawnSync(process.execPath, ['build.mjs', ...args],
  {cwd: root, windowsHide: true, encoding: 'utf8'});
const success = (...args) => {
  const result = run(...args);
  assert.equal(result.status, 0, result.stderr || result.stdout);
};
const exists = async file => {try {await access(path.join(root, file)); return true;} catch {return false;}};
async function htmlFiles(folder = 'dist') {
  const files = [];
  for (const entry of await readdir(path.join(root, folder), {withFileTypes: true})) {
    const file = path.join(folder, entry.name);
    if (entry.isDirectory()) files.push(...await htmlFiles(file));
    else if (entry.name.endsWith('.html')) files.push(file);
  }
  return files;
}
// An independent expected policy, so changing the builder cannot silently loosen these assertions.
const strictCsp = api => "default-src 'none'; script-src 'self' https://static.cloudflareinsights.com; style-src 'self'; "
  + "img-src 'self'; media-src 'self'; font-src 'self'; connect-src 'self' https://cloudflareinsights.com "
  + `${api}; base-uri 'none'; form-action 'none'; frame-ancestors 'none'; object-src 'none'; worker-src 'none'`;
const checkoutCsp = (api, mode) => {
  const cf = `https://${mode === 'sandbox' ? 'sandbox' : 'api'}.cashfree.com`;
  return "default-src 'none'; script-src 'self' https://sdk.cashfree.com https://static.cloudflareinsights.com; "
    + "style-src 'self' 'unsafe-hashes' 'sha256-kI7jaRvy3kOvpUcxDR/djGDkBplp6idRzD8izDS11zI=' "
    + "'sha256-Sly70kCUF5Zb9x/ubu+8ZXzL4/+R8n+8OvJqa0QKG7Y='; "
    + "img-src 'self'; media-src 'self'; font-src 'self'; connect-src 'self' "
    + `${cf} https://cloudflareinsights.com ${api}; base-uri 'none'; form-action ${cf}; frame-ancestors 'none'; `
    + `object-src 'none'; worker-src 'none'; frame-src https://sdk.cashfree.com ${cf} `
    + `https://${mode === 'sandbox' ? 'payments-test' : 'payments'}.cashfree.com`;
};
const expectedHeaders = (api, mode, testSite) => `/*
  Content-Security-Policy: ${strictCsp(api)}
  Strict-Transport-Security: max-age=31536000; includeSubDomains
  X-Content-Type-Options: nosniff
  Referrer-Policy: no-referrer
  Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), usb=()
  X-Frame-Options: DENY
${testSite ? '  X-Robots-Tag: noindex\n' : ''}/assets/*
  Cache-Control: public, max-age=31536000, immutable
${['/buy/', '/buy/index.html'].map(route => `${route}
  ! Content-Security-Policy
  Content-Security-Policy: ${checkoutCsp(api, mode)}
  ! Referrer-Policy
  Referrer-Policy: strict-origin-when-cross-origin
`).join('')}`;

test('Cashfree spinner hashes match the exact style attribute values', () => {
  const styles = [
    ['position: absolute;\ntop: 50%;\nleft: 50%;\ntransform: translate(-50%, -50%);',
      'kI7jaRvy3kOvpUcxDR/djGDkBplp6idRzD8izDS11zI='],
    ['margin:0 auto', 'Sly70kCUF5Zb9x/ubu+8ZXzL4/+R8n+8OvJqa0QKG7Y=']
  ];
  for (const [value, hash] of styles) {
    assert.equal(createHash('sha256').update(value, 'utf8').digest('base64'), hash);
  }
});

test('production displayed prices equal the licence server production charges', async t => {
  const worker = await readFile(new URL('../../licensing/worker/wrangler.toml', import.meta.url), 'utf8');
  const vars = worker.match(/^\[env\.production\.vars\]\s*\r?\n([\s\S]*?)(?=^\[|(?![\s\S]))/m)?.[1] || '';
  const get = key => vars.match(new RegExp(`^${key}\\s*=\\s*"?(\\d+)"?\\s*$`, 'm'))?.[1];
  const inr = get('SHOP_PRICE_INR_PAISE'), usd = get('SHOP_PRICE_USD_CENTS');
  if (!inr || !usd) return t.skip('SHOP_PRICE_INR_PAISE / SHOP_PRICE_USD_CENTS are not yet in production vars; server work is parallel.');
  assert.equal(Number(config.PRICE_INR.replaceAll(',', '')) * 100, Number(inr));
  assert.equal(Number(config.PRICE_USD.replaceAll(',', '')) * 100, Number(usd));
});

test('test-site video responses, byte ranges and method errors also have noindex', async () => {
  const env = {ASSETS: {fetch: async () => new Response('synthetic video bytes')}};
  for (const init of [{}, {method: 'HEAD'}, {headers: {Range: 'bytes=0-8'}},
    {headers: {Range: 'bytes=999-1000'}}, {method: 'POST'}]) {
    const response = await testSiteWorker.fetch(new Request('https://site.test/assets/example.mp4', init), env);
    assert.equal(response.headers.get('X-Robots-Tag'), 'noindex');
  }
  const wrangler = await read('wrangler.toml');
  assert.match(wrangler, /\[env\.staging\]\s+name = "crator-site-staging"\s+main = "src\/test-site-worker.mjs"/);
  assert.match(wrangler, /workers_dev = true\s+preview_urls = false\s+routes = \[\]/);
});

test('country list includes every assigned ISO code, with only the requested exclusions at checkout', () => {
  assert.equal(COUNTRIES.length, 249);
  assert.equal(new Set(COUNTRIES.map(([code]) => code)).size, 249);
  assert.equal(COUNTRIES.filter(([code]) => code !== 'IN' && !BLOCKED_COUNTRIES.includes(code)).length, 239);
  assert.deepEqual([...BLOCKED_COUNTRIES].sort(), ['AF', 'BY', 'CU', 'IQ', 'IR', 'PK', 'RU', 'SD', 'SY']);
  assert.equal(Object.keys(INDIA_STATES).length, 36);
  assert.equal(INDIA_STATES.Delhi, '07');
  assert.equal(INDIA_STATES.Ladakh, '38');
});

test('friendly errors cover every shop code and do not expose internal details', () => {
  const messages = new Set();
  for (const error of ['shop_closed', 'unavailable', 'payment_unavailable', 'order_not_found', 'bad_request',
    'rate_limited', 'server_error']) {
    const message = friendlyShopError({error, detail: 'private database failure'});
    assert.ok(message.length > 20);
    assert.doesNotMatch(message, /private database|503|502|404/);
    messages.add(message);
  }
  assert.equal(messages.size, 7);
  assert.match(friendlyShopError({error: 'rate_limited', retryAfter: 65}), /2 minute/);
  assert.doesNotMatch(friendlyShopError({error: 'unexpected_secret'}), /unexpected_secret/);
});

test('optional billing, unsafe text and length limits are validated before ordering', () => {
  const valid = {school: 'Example School', name: 'Example Buyer', email: 'buyer@example.com', phone: '9876543210',
    region: 'india', state: 'Delhi', gstin: '', billingName: '', billingAddress: '', accepted: true};
  const options = {stateCode: '07'};
  assert.deepEqual(validateDetails(valid, options), {});
  for (const [field, value] of [['school', 'a'], ['school', 'a'.repeat(81)], ['name', 'a'],
    ['name', 'a'.repeat(81)], ['email', 'user@localhost'], ['phone', '5876543210'],
    ['billingName', 'a'.repeat(81)], ['billingAddress', 'a'.repeat(301)], ['school', 'abc\u0000'],
    ['billingAddress', 'line\tbad']]) assert.ok(validateDetails({...valid, [field]: value}, options)[field], field);
  assert.deepEqual(validateDetails({...valid, billingAddress: 'line one\nline two'}, options), {});
});

test('phone checks accept separators while preserving region and digit rules', () => {
  const valid = {school: 'Example School', name: 'Example Buyer', email: 'buyer@example.com',
    region: 'india', gstin: '', billingName: '', billingAddress: '', accepted: true};
  for (const phone of ['98765 43210', '98765-43210', '98765.43210', '(98765)43210',
    '+91 (98765)-432.10', '0 (98765) 43210'])
    assert.deepEqual(validateDetails({...valid, phone}, {stateCode: '07'}), {}, phone);
  for (const phone of ['+1 555 123 4567', '+1-555-123-4567', '+1.555.123.4567', '+1(555)1234567',
    '+1 (555)-123.4567'])
    assert.deepEqual(validateDetails({...valid, region: 'international', phone}, {validCountry: true}), {}, phone);
  for (const [region, phone] of [['india', '98765/43210'], ['india', '(58765)-43210'],
    ['india', '98765.4321'], ['international', '+91 (98765)-432.10'], ['international', '+1/5551234567']])
    assert.ok(validateDetails({...valid, region, phone}, {stateCode: '07', validCountry: true}).phone, phone);
});

test('email is limited to 100 characters and names remain 2 to 80 characters', () => {
  const valid = {school: 'Example School', name: 'Example Buyer', email: 'buyer@example.com', phone: '9876543210',
    region: 'india', gstin: '', billingName: '', billingAddress: '', accepted: true};
  const options = {stateCode: '07'};
  for (const length of [99, 100, 101, 254]) {
    const email = 'x'.repeat(64) + '@' + 'y'.repeat(length - 69) + '.com';
    const errors = validateDetails({...valid, email}, options);
    if (length > 100) assert.match(errors.email, /100 characters or fewer/);
    else assert.deepEqual(errors, {});
  }
  for (const field of ['school', 'name']) {
    for (const length of [2, 3, 80])
      assert.deepEqual(validateDetails({...valid, [field]: 'x'.repeat(length)}, options), {});
    for (const length of [1, 81])
      assert.match(validateDetails({...valid, [field]: 'x'.repeat(length)}, options)[field], /2 to 80/);
  }
});

test('checkout builds, gates and exact headers in production and test modes', {skip: !out && 'Set SHOP_TEST_OUT to a scratch folder.'}, async t => {
  await mkdir(out, {recursive: true});
  const configFile = path.join(out, 'shop-build-config.json');
  const save = data => writeFile(configFile, JSON.stringify(data));
  try {
    await t.test('closed checkout preserves every existing HTML file against the before-change snapshot', async st => {
      success('--staging');
      assert.equal(await exists('dist/buy/index.html'), false);
      assert.equal(await exists('dist/buy/done/index.html'), false);
      assert.doesNotMatch(await read('dist/_headers'), /cashfree/);
      const baseline = path.join(out, 'baseline-html.json');
      try {await access(baseline);} catch {return st.skip('No before-change snapshot at SHOP_TEST_OUT/baseline-html.json.');}
      const pages = JSON.parse(await readFile(baseline, 'utf8'));
      assert.equal((await htmlFiles()).length, Object.keys(pages).length);
      for (const [file, bytes] of Object.entries(pages)) assert.equal(await read(path.join('dist', file)), bytes, file);
    });
    await t.test('open production builds only scoped checkout headers and dynamic SDK loading', async () => {
      await save({...config, CHECKOUT_OPEN: true});
      success('--production', '--config', configFile);
      assert.equal(await read('dist/_headers'), expectedHeaders(config.API_BASE, 'production', false));
      await writeFile(path.join(out, 'headers-production.txt'), await read('dist/_headers'));
      assert.ok(await exists('dist/buy/done/index.html'));
      for (const file of await htmlFiles()) {
        const html = await read(file);
        assert.doesNotMatch(html, /sdk\.cashfree\.com|<script[^>]*cashfree/i, file);
        assert.equal(/src="[^"]*\/buy\.[^"]*mjs"/.test(html), file.includes(`${path.sep}buy${path.sep}`), file);
      }
      assert.doesNotMatch(await read('dist/sitemap.xml'), /\/buy\//);
      for (const route of ['buy', 'buy/done']) assert.match(await read(`dist/${route}/index.html`), /name="robots" content="noindex"/);
      assert.match(await read('dist/pricing/index.html'), /href="\/buy\/">Buy now/);
      assert.match(await read('dist/pricing/index.html'), /For schools paying by purchase order or bank transfer/);
      for (const policy of ['terms', 'privacy', 'refund']) {
        const source = await readFile(new URL(`../../legal/${policy}.md`, import.meta.url), 'utf8');
        const version = source.match(/^version: (.+)$/m)[1];
        assert.ok((await read('dist/buy/index.html')).includes(`data-${policy}="${version}"`));
      }
      const page = await read('dist/buy/index.html');
      assert.match(page, /name="email" required type="email" maxlength="100"/);
      assert.match(page, /name="phone" required type="tel" placeholder="98765 43210"/);
      for (const field of ['school', 'name'])
        assert.match(page, new RegExp(`name="${field}" required minlength="2" maxlength="80"`));
      assert.ok(page.includes(`₹${config.PRICE_INR}`));
      assert.ok(page.includes(`data-price-usd="${config.PRICE_USD}"`));
    });
    await t.test('sales closed makes every Buy link and payment button inert', async () => {
      await save({...config, CHECKOUT_OPEN: true, SALES_OPEN: false});
      success('--production', '--config', configFile);
      const buy = await read('dist/buy/index.html');
      assert.match(buy, /type="submit" disabled aria-disabled="true"/);
      assert.match(buy, /data-sales-open="false"/);
      for (const file of await htmlFiles()) assert.doesNotMatch(await read(file), /<a[^>]*href="\/buy\/"/);
    });
    await t.test('test site has exact sandbox headers, bar/noindex on every page and disallows robots', async () => {
      success('--test-site', '--config', 'config.test.json');
      const sandbox = JSON.parse(await read('config.test.json'));
      assert.equal(await read('dist/_headers'), expectedHeaders(sandbox.API_BASE, 'sandbox', true));
      await writeFile(path.join(out, 'headers-test-site.txt'), await read('dist/_headers'));
      assert.equal(await read('dist/robots.txt'), 'User-agent: *\nDisallow: /\n');
      for (const file of await htmlFiles()) {
        const html = await read(file);
        assert.match(html, /class="test-site-bar"/);
        assert.match(html, /name="robots" content="noindex"/);
      }
      assert.doesNotMatch(await read('dist/sitemap.xml'), /\/buy\//);
    });
    await t.test('invalid modes and settings fail before replacing a good build', async () => {
      const before = await read('dist/index.html');
      for (const [settings, args, message] of [
        [{...config, CHECKOUT_OPEN: true}, ['--test-site'], /requires sandbox/],
        [{...config, CHECKOUT_OPEN: true, CASHFREE_MODE: 'sandbox'}, ['--production'], /requires production/],
        [{...config, CHECKOUT_OPEN: true, CASHFREE_MODE: 'sandbox'}, ['--staging'], /requires production/],
        [{...config, CHECKOUT_OPEN: 'true'}, [], /must be a boolean/],
        [{...config, CASHFREE_MODE: 'other'}, [], /must be sandbox or production/],
        [{...config}, ['--test-site', '--staging'], /cannot be combined/]
      ]) {
        await save(settings);
        const result = run(...args, '--config', configFile);
        assert.notEqual(result.status, 0);
        assert.match(result.stderr, message);
        assert.equal(await read('dist/index.html'), before);
      }
    });
  } finally {success('--staging');}
});
