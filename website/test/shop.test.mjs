import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile, writeFile, mkdir, readdir, access} from 'node:fs/promises';
import {spawnSync} from 'node:child_process';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {friendlyShopError, validateDetails, gstinChecksumOk, billingDetails} from '../src/buy.mjs';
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
  for (const error of ['shop_closed', 'unavailable', 'payment_unavailable', 'order_not_found', 'invoice_not_found', 'bad_request',
    'rate_limited', 'server_error']) {
    const message = friendlyShopError({error, detail: 'private database failure'});
    assert.ok(message.length > 20);
    assert.doesNotMatch(message, /private database|503|502|404/);
    messages.add(message);
  }
  assert.equal(messages.size, 8);
  assert.equal(friendlyShopError({error: 'invoice_not_found'}),
    'Your invoice is not ready yet. Try again in a minute.');
  assert.match(friendlyShopError({error: 'rate_limited', retryAfter: 65}), /2 minute/);
  assert.doesNotMatch(friendlyShopError({error: 'unexpected_secret'}), /unexpected_secret/);
});

test('unsafe contact text and length limits are validated before ordering', () => {
  const valid = {school: 'Example School', name: 'Example Buyer', email: 'buyer@example.com', phone: '9876543210',
    region: 'india', state: 'Delhi', hasGstin: false, accepted: true};
  const options = {stateCode: '07'};
  assert.deepEqual(validateDetails(valid, options), {});
  for (const [field, value] of [['school', 'a'], ['school', 'a'.repeat(81)], ['name', 'a'],
    ['name', 'a'.repeat(81)], ['email', 'user@localhost'], ['phone', '5876543210'], ['school', 'abc\u0000']])
    assert.ok(validateDetails({...valid, [field]: value}, options)[field], field);
});

test('phone checks accept separators while preserving region and digit rules', () => {
  const valid = {school: 'Example School', name: 'Example Buyer', email: 'buyer@example.com',
    region: 'india', hasGstin: false, address1: '123 Synthetic Road', city: 'Example City', accepted: true};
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
    region: 'india', hasGstin: false, accepted: true};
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

// Computed from a fictional PAN-like body, never a real business identifier.
const syntheticGstin = (state = '07') => {
  const chars = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ', body = `${state}ABCDE1234F1Z`;
  const sum = [...body].reduce((total, char, i) => {
    const product = chars.indexOf(char) * (i % 2 ? 2 : 1);
    return total + Math.floor(product / 36) + product % 36;
  }, 0);
  return body + chars[(36 - sum % 36) % 36];
};
const invoiceBuyer = {school: 'Synthetic School', name: 'Example Buyer', email: 'buyer@example.com',
  phone: '9876543210', region: 'india', state: 'Delhi', hasGstin: true, gstin: syntheticGstin(),
  legalName: 'Synthetic Institution', tradeName: 'Synthetic School', address1: '123 Synthetic Road',
  address2: 'Unit 2', city: 'Example City', pin: '110001', postalCode: '', accepted: true};
const invoiceOptions = {stateCode: '07', validCountry: true};
const exportBuyer = {...invoiceBuyer, region: 'international', phone: '+15551234567', country: 'US'};

test('GSTIN format, checksum and state code mirror the order contract', () => {
  for (const gstin of ['07AALCD5390G1ZF', '29AAICP2912R1ZR', syntheticGstin(), syntheticGstin('29')])
    assert.equal(gstinChecksumOk(gstin), true, gstin);
  for (const gstin of ['', '07AALCD5390G1ZE', '07ABCDE1234F1Z5', syntheticGstin().toLowerCase(),
    'AA' + syntheticGstin().slice(2), syntheticGstin().slice(1), syntheticGstin() + '0',
    syntheticGstin().slice(0, 5) + '-' + syntheticGstin().slice(6)])
    assert.equal(gstinChecksumOk(gstin), false, gstin);
  for (const gstin of ['', 'bad', '07AALCD5390G1ZE'])
    assert.equal(validateDetails({...invoiceBuyer, gstin}, invoiceOptions).gstin,
      "This GSTIN doesn't look right. Check each character.");
  assert.deepEqual(validateDetails({...invoiceBuyer, gstin: ` ${syntheticGstin().toLowerCase()} `}, invoiceOptions), {});
  assert.equal(validateDetails({...invoiceBuyer, gstin: syntheticGstin('29')}, invoiceOptions).gstin,
    'The first two GSTIN digits must match your chosen state or union territory.');
  assert.deepEqual(validateDetails({...invoiceBuyer, gstin: syntheticGstin('29')}, {stateCode: '29'}), {});
  assert.ok(validateDetails(invoiceBuyer).state);
});

for (const [mode, buyer, required, optional] of [
  ['B2B', invoiceBuyer, ['gstin', 'legalName', 'address1', 'city', 'pin'], ['tradeName', 'address2']],
  ['B2C', {...invoiceBuyer, hasGstin: false}, [], []],
  ['export', exportBuyer, ['address1', 'city'], ['legalName', 'address2', 'postalCode']]
]) {
  test(`${mode} invoice required, optional and omitted fields`, () => {
    assert.deepEqual(validateDetails(buyer, invoiceOptions), {});
    for (const field of required) {
      assert.ok(validateDetails({...buyer, [field]: ''}, invoiceOptions)[field], field);
      assert.ok(Object.hasOwn(billingDetails(buyer), field), field);
    }
    for (const field of optional) {
      const value = field === 'postalCode' ? 'AB12 3-CD' : 'Synthetic';
      assert.deepEqual(validateDetails({...buyer, [field]: value}, invoiceOptions), {}, field);
      assert.equal(billingDetails({...buyer, [field]: value})[field], value);
      assert.deepEqual(validateDetails({...buyer, [field]: ''}, invoiceOptions), {}, field);
      assert.equal(Object.hasOwn(billingDetails({...buyer, [field]: ''}), field), false, field);
    }
    const fields = ['gstin', 'legalName', 'tradeName', 'address1', 'address2', 'city', 'pin', 'postalCode'];
    for (const field of fields.filter(field => ![...required, ...optional].includes(field))) {
      // The form retains inactive values for switching back; those values are excluded before validation/send.
      const stale = {...buyer, [field]: 'invalid\u0000' + 'x'.repeat(110)};
      assert.equal(Object.hasOwn(billingDetails(stale), field), false, field);
      assert.deepEqual(validateDetails(stale, invoiceOptions), {}, field);
    }
    for (const field of ['billingName', 'billingAddress', 'hasGstin'])
      assert.equal(Object.hasOwn(billingDetails({...buyer, [field]: 'obsolete'}), field), false);
  });
}

for (const [mode, buyer] of [['B2B', invoiceBuyer], ['export', exportBuyer]]) {
  for (const [field, min, max, required] of [
    ['legalName', 2, 100, mode === 'B2B'], ...(mode === 'B2B' ? [['tradeName', 0, 100, false]] : []),
    ['address1', 3, 100, true], ['address2', 0, 100, false], ['city', 2, 60, true]
  ]) {
    test(`${mode} ${field} length boundaries, trimming and control characters`, () => {
      for (const length of [min, max])
        assert.deepEqual(validateDetails({...buyer, [field]: 'x'.repeat(length)}, invoiceOptions), {}, `${length}`);
      for (const length of [...(required ? [0] : []), ...(min ? [min - 1] : []), max + 1])
        assert.ok(validateDetails({...buyer, [field]: 'x'.repeat(length)}, invoiceOptions)[field], `${length}`);
      for (const control of ['\u0000', '\t', '\n', '\r', '\u007f', '\u0085', '\ud800'])
        assert.ok(validateDetails({...buyer, [field]: `abc${control}def`}, invoiceOptions)[field], control);
      assert.deepEqual(validateDetails({...buyer, [field]: `  ${'x'.repeat(max)}  `}, invoiceOptions), {});
      assert.equal(billingDetails({...buyer, [field]: ' Synthetic '})[field], 'Synthetic');
      if (required) assert.ok(validateDetails({...buyer, [field]: '   '}, invoiceOptions)[field]);
      else assert.equal(Object.hasOwn(billingDetails({...buyer, [field]: '   '}), field), false);
    });
  }
}

test('PIN and export postal-code boundaries and allowed characters', () => {
  for (const pin of ['100000', '999999', ' 110001 '])
    assert.deepEqual(validateDetails({...invoiceBuyer, pin}, invoiceOptions), {});
  for (const pin of ['', '012345', '12345', '1234567', '123 45', 'ABCDEF', '12345\n6'])
    assert.equal(validateDetails({...invoiceBuyer, pin}, invoiceOptions).pin, 'Enter the 6-digit PIN code.');
  for (const postalCode of ['', '  ', 'AB', '12', 'AB12 3-CD', 'A'.repeat(12)])
    assert.deepEqual(validateDetails({...exportBuyer, postalCode}, invoiceOptions), {});
  for (const postalCode of ['A', 'A'.repeat(13), '-AB', 'A_B', 'AB/12'])
    assert.match(validateDetails({...exportBuyer, postalCode}, invoiceOptions).postalCode, /2 to 12/);
});

for (const [mode, buyer, fields, message] of [
  ['B2B', invoiceBuyer, ['legalName', 'tradeName', 'address1', 'address2', 'city'],
    'Please use English letters and numbers here, as on your GST registration.'],
  ['export name', exportBuyer, ['legalName'],
    'Please use English letters and numbers in the organisation name on the invoice.'],
  ['export', exportBuyer, ['address1', 'address2', 'city', 'postalCode'],
    'Please use English letters and numbers in the address.']
]) {
  for (const field of fields) {
    test(`${mode} ${field} rejects characters outside printable Latin-1 with the inline message`, () => {
      const rejected = [...Array.from({length: 32}, (_, i) => String.fromCharCode(i)),
        ...Array.from({length: 33}, (_, i) => String.fromCharCode(0x7f + i)),
        '\u0100', '\u017f', '\u0301', '\u200b', '\u2028', '\u20ac', '\u2019', '\ud800', '\udfff', 'विद्यालय', '学校', '😀'];
      for (const char of rejected)
        assert.equal(validateDetails({...buyer, [field]: `Ab${char}12`}, invoiceOptions)[field], message,
          `${field}: ${JSON.stringify(char)}`);
    });
  }
  test(`${mode} invoice names and addresses accept every printable Latin-1 character`, () => {
    const codes = [...Array.from({length: 95}, (_, i) => 0x20 + i),
      ...Array.from({length: 96}, (_, i) => 0xa0 + i)];
    for (const field of fields.filter(field => field !== 'postalCode')) {
      for (const code of codes)
        assert.deepEqual(validateDetails({...buyer, [field]: `Ab${String.fromCharCode(code)}12`}, invoiceOptions), {},
          `${field}: U+${code.toString(16)}`);
    }
    // Postal codes retain the existing, narrower ASCII format in addition to the new character check.
    if (mode === 'export') for (const postalCode of ['AB12 3-CD', 'A0', 'A'.repeat(12)])
      assert.deepEqual(validateDetails({...buyer, postalCode}, invoiceOptions), {});
  });
}

test('school and buyer names still accept scripts beyond Latin-1 in every invoice type', () => {
  for (const buyer of [invoiceBuyer, {...invoiceBuyer, hasGstin: false}, exportBuyer])
    assert.deepEqual(validateDetails({...buyer, school: 'विद्यालय 学校', name: 'खरीदार 買い手'}, invoiceOptions), {});
});

test('export invoice name is required only for a school outside printable Latin-1', () => {
  const message = 'Your school name has letters we cannot print on the invoice. Please enter it in English letters here.';
  for (const school of ['विद्यालय', '学校', 'Synthetic 😀', 'Test\u001f', 'Test\u007f', 'Test\u009f',
    'Test\u0100', 'Test\u2019', 'Test\u0301', 'Test\ud800']) {
    for (const legalName of ['', '   '])
      assert.equal(validateDetails({...exportBuyer, school, legalName}, invoiceOptions).legalName, message);
    assert.equal(validateDetails({...exportBuyer, school, legalName: 'École Nº 2 à ÿ'}, invoiceOptions).legalName, undefined);
    assert.equal(validateDetails({...invoiceBuyer, school, hasGstin: false, legalName: ''}, invoiceOptions).legalName, undefined);
  }
  for (const code of [...Array.from({length: 95}, (_, i) => 0x20 + i),
    ...Array.from({length: 96}, (_, i) => 0xa0 + i)])
    assert.deepEqual(validateDetails({...exportBuyer, school: `School${String.fromCharCode(code)}`, legalName: ''},
      invoiceOptions), {}, `U+${code.toString(16)}`);
});

test('export invoice name has the organisation-specific length and character messages', () => {
  for (const legalName of ['X', 'X'.repeat(101)])
    assert.equal(validateDetails({...exportBuyer, legalName}, invoiceOptions).legalName,
      'Enter your organisation name on the invoice using 2 to 100 characters.');
  assert.equal(validateDetails({...exportBuyer, school: '学校', legalName: '学校'}, invoiceOptions).legalName,
    'Please use English letters and numbers in the organisation name on the invoice.');
  assert.equal(validateDetails({...invoiceBuyer, legalName: ''}, invoiceOptions).legalName,
    'Enter your legal name using 2 to 100 characters.');
  assert.deepEqual(billingDetails({...exportBuyer, legalName: ' École '}).legalName, 'École');
  assert.equal(Object.hasOwn(billingDetails({...exportBuyer, legalName: '  '}), 'legalName'), false);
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
      assert.match(page, /name="hasGstin" type="checkbox"/);
      assert.match(page, /My school or institution has a GSTIN/);
      assert.ok(page.includes("For a GST invoice in your organisation's name, so it can claim input tax credit."));
      assert.match(page, /id="gst-details" data-gstin hidden/);
      assert.match(page, /<fieldset class="shop-address stack" data-billing hidden aria-describedby="billing-help">/);
      assert.match(page, /<legend>Billing address<\/legend>/);
      assert.match(page, /Shown on your invoice\./);
      assert.match(page, /Exactly as on your GST registration/);
      assert.equal([...page.matchAll(/name="legalName"/g)].length, 1);
      assert.match(page, /id="region-error" aria-live="polite" hidden/);
      for (const [name, min, max, autocomplete] of [
        ['legalName', 2, 100, 'organization'], ['address1', 3, 100, 'address-line1'],
        ['address2', 0, 100, 'address-line2'], ['city', 2, 60, 'address-level2'],
        ['pin', 0, 6, 'postal-code'], ['postalCode', 2, 12, 'postal-code']
      ]) {
        const tag = page.match(new RegExp(`<input id="shop-${name}"[^>]+>`))?.[0] || '';
        assert.match(tag, / disabled /, name);
        assert.ok(tag.includes(`maxlength="${max}"`), name);
        if (min) assert.ok(tag.includes(`minlength="${min}"`), name);
        assert.ok(tag.includes(`autocomplete="${autocomplete}"`), name);
        assert.ok(tag.includes(`${name}-error`), name);
      }
      assert.match(page, /name="tradeName" disabled maxlength="100"/);
      assert.match(page, /name="gstin" disabled maxlength="15" autocapitalize="characters"/);
      assert.match(page, /name="pin"[^>]+inputmode="numeric"/);
      assert.match(page, /name="country" disabled autocomplete="country"/);
      assert.doesNotMatch(page, /billingName|billingAddress|GST invoice details \(optional\)/);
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
