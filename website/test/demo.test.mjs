import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFile, stat} from 'node:fs/promises';

const built = name => readFile(new URL(`../dist/${name}`, import.meta.url), 'utf8');

test('demo controls follow SALES_OPEN and the download instructions stay reachable', async () => {
  const config = JSON.parse(await readFile(new URL('../config.json', import.meta.url), 'utf8'));
  const home = await built('index.html');
  const download = await built('download/index.html');
  assert.match(home, /<nav[^>]*>[\s\S]*<a href="\/download\/"/);
  assert.match(home, /Download the free demo/);
  assert.doesNotMatch(home, /href="\/demo\/"|review requests|send approved keys/);
  assert.match(download, /<div id="free-demo"[^>]*>[\s\S]*<h2 id="demo-title">Start your free demo<\/h2>[\s\S]*<ol class="demo-steps">[\s\S]*<\/ol>/);
  assert.ok(download.indexOf('Start your free demo') < download.indexOf('System requirements'));
  assert.doesNotMatch(download, /id="free-demo" class="section"/);
  // One card per computer, and both install guides with the screens a user must get past.
  assert.match(download, /data-platform="windows"[\s\S]*data-platform="mac"/);
  assert.match(download, /id="install-windows"[\s\S]*Windows protected your PC[\s\S]*Run anyway[\s\S]*Install for me only \(recommended\)/);
  assert.match(download, /id="install-mac"[\s\S]*Plan a few minutes for the first start[\s\S]*Not Opened[\s\S]*Open Anyway/);
  // The visitor's computer is found in the browser by the Download page's own script, loaded there only.
  assert.match(download, /<script type="module" src="\/assets\/download-os\.[0-9a-f]{12}\.mjs"><\/script>/);
  assert.doesNotMatch(home, /download-os\./);
  const routes = ['', 'features/', 'how-it-works/', 'download/', 'pricing/', 'about/', 'contact/',
    'terms/', 'privacy/', 'refund/', 'activate/', 'open-source/'];
  if (config.SALES_OPEN) {
    // Downloads open: every demo control is a real link and the download button is the published installer.
    const {DOWNLOAD_URL: url, DOWNLOAD_SHA256: sha256, MAC_DOWNLOAD_URL: macUrl, MAC_DOWNLOAD_SHA256: macSha256} = config.placeholders;
    assert.match(url, /^https:\/\/github\.com\/SiddiumCore\/CRATOR-releases\/releases\/download\/v(\d+\.\d+\.\d+)\/CRATOR-Setup-\1-win-x64\.exe$/);
    assert.match(macUrl, /^https:\/\/github\.com\/SiddiumCore\/CRATOR-releases\/releases\/download\/v(\d+\.\d+\.\d+)\/CRATOR-\1-mac-arm64\.zip$/);
    assert.match(sha256, /^[a-f0-9]{64}$/);
    assert.match(macSha256, /^[a-f0-9]{64}$/);
    const target = label => [...download.matchAll(/<a data-sales-cta class="button" href="([^"]+)">([\s\S]*?)<\/a>/g)]
      .find(([, , text]) => text.includes(label))?.[1];
    assert.equal(target('Download CRATOR for Windows'), url);
    assert.equal(target('Download CRATOR for Mac'), macUrl);
    assert.ok(download.includes(`Installer SHA-256: <span class="download-code" id="sha-windows">${sha256}</span>`));
    assert.ok(download.includes(`Mac ZIP SHA-256: <span class="download-code" id="sha-mac">${macSha256}</span>`));
    assert.match(home, /<a data-sales-cta class="button" href="\/download\/#free-demo">Free demo<\/a>/);
    for (const route of routes) {
      const html = await built(`${route}index.html`);
      assert.doesNotMatch(html, /<button[^>]*data-sales-cta/, route);
      const links = [...html.matchAll(/<a([^>]*data-sales-cta[^>]*)>/g)];
      assert.ok(links.length >= 2, route);
      for (const [, attributes] of links) {
        const href = attributes.match(/href="([^"]+)"/)[1];
        assert.ok(['/download/', '/download/#free-demo', url, macUrl].includes(href), attributes);
      }
    }
  } else {
    assert.doesNotMatch(home, /href="\/download\/#free-demo"/);
    assert.match(home, /<button type="button" aria-disabled="true" title="Coming soon"[^>]*>Free demo<\/button>/);
    assert.match(download, /<div id="free-demo"[^>]*>[\s\S]*Installer link:/);
    assert.match(home, /<footer[\s\S]*<button[^>]*aria-disabled="true"[^>]*>Free demo<\/button>/);
    assert.match(download, /<button[^>]*aria-disabled="true"[^>]*>(?:<svg[\s\S]*?<\/svg>)?Download CRATOR for Windows<\/button>/);
    for (const route of routes) {
      const html = await built(`${route}index.html`);
      assert.doesNotMatch(html, /<a[^>]*data-sales-cta/);
      const controls = [...html.matchAll(/<button([^>]*data-sales-cta[^>]*)>/g)];
      assert.ok(controls.length >= 3,route);
      for (const [,attributes] of controls) {
        assert.match(attributes,/type="button"/);
        assert.match(attributes,/aria-disabled="true"/);
        assert.match(attributes,/title="Coming soon"/);
        assert.doesNotMatch(attributes,/href=|onclick=|data-(?:speed|analysis|toggle|detect)/);
      }
    }
  }
  assert.ok(home.includes('No cookies. No advertising.'));
  assert.doesNotMatch(home, /No advertising cookies/);
  for (const phrase of ['Download and install CRATOR', 'Start free demo', '10,000 scans or 7 days',
    'your name, mobile number and e-mail', 'No key needed', 'One free demo per PC', 'The demo needs the internet.']) {
    assert.ok(download.includes(phrase), phrase);
  }
  assert.doesNotMatch(download, /demo-form/);
  await assert.rejects(stat(new URL('../dist/demo/index.html', import.meta.url)), {code: 'ENOENT'});
  assert.equal(await built('_redirects'),
    '/demo/ /download/ 301\n/demo /download/ 301\n/request-demo /download/ 301\n');
  const formCode = await readFile(new URL('../src/forms.mjs', import.meta.url), 'utf8');
  assert.doesNotMatch(formCode, /demo-form|demo-request/);
  assert.match(formCode, /activation-form/);
});

test('privacy describes app starts and permitted analytics without request data', async () => {
  const privacy = await built('privacy/index.html');
  for (const phrase of ['School or institution name', 'PC fingerprint', 'install ID',
    'Terms and Privacy versions', 'one-way hash', 'within two days', 'daily cleanup',
    'Our pages set no cookies and show no advertising.', 'Our fonts are served from this site.',
    'The only outside script is Cloudflare Web Analytics', 'no cookies or local storage',
    'does not fingerprint visitors', 'strictly necessary security cookie', 'challenge page',
    'The offline activation page uses JavaScript.', 'does not save them in browser storage']) {
    assert.ok(privacy.includes(phrase), phrase);
  }
  assert.equal(await readFile(new URL('../../legal/privacy.md', import.meta.url), 'utf8'),
    await readFile(new URL('../../web/src/legal/privacy.md', import.meta.url), 'utf8'));
  assert.doesNotMatch(privacy, /Website demo request|demo-request form|approximate student count/);
  const headers = await built('_headers');
  assert.match(headers, /script-src 'self' https:\/\/static\.cloudflareinsights\.com;/);
  assert.match(headers, /connect-src 'self' https:\/\/cloudflareinsights\.com/);
  assert.doesNotMatch(headers, /unsafe-inline/);
  assert.doesNotMatch(await built('index.html'), /static\.cloudflareinsights\.com/);
});
