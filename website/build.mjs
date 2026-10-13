import {readFile, writeFile, mkdir, readdir, rm} from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';
import {Marked} from 'marked';
import {checkLinks} from './check-links.mjs';
import {pageLayout} from './src/layout.mjs';
import {featuresPage, howPage} from './src/pages.mjs';
import {homePage} from './src/home.mjs';
import {gateSales} from './src/sales.mjs';
import {gzipSync} from 'node:zlib';

const root = path.dirname(fileURLToPath(import.meta.url));
const args = process.argv.slice(2);
const production = args.includes('--production');
const staging = args.includes('--staging');
if (production && staging) throw new Error('Choose either --production or --staging.');
const configFlag = args.indexOf('--config');
const configPath = configFlag < 0 ? path.join(root, 'config.json') : path.resolve(args[configFlag + 1]);
const config = JSON.parse(await readFile(configPath, 'utf8'));
if (typeof config.FILM_READY !== 'boolean') throw new Error('FILM_READY must be a boolean.');
if (config.FILM_READY) {
  // Validate before replacing an existing successful build.
  for (const name of ['crator-film.mp4', 'crator-film-poster.webp']) await readFile(path.join(root, 'assets/video', name));
}
if (typeof config.SALES_OPEN !== 'boolean') throw new Error('SALES_OPEN must be a boolean.');
if (staging && (config.API_BASE !== 'https://crator-api.eleway.in'
    || config.placeholders.WEBSITE_DOMAIN !== 'https://crator.eleway.in'))
  throw new Error('Staging requires the configured crator-api.eleway.in and crator.eleway.in origins.');
const expected = ['BUSINESS_NAME','BUSINESS_GSTIN','PARENT_BUSINESS_NAME','OWNER_NAME','POSTAL_ADDRESS','SUPPORT_EMAIL','PHONE_WHATSAPP',
  'GRIEVANCE_OFFICER_NAME','GRIEVANCE_EMAIL','COURT_CITY','WEBSITE_DOMAIN',
  'SUPPORT_HOURS','DOWNLOAD_URL','DOWNLOAD_SHA256'];
const values = {...config.placeholders, API_BASE: config.API_BASE, PRICE_INR: config.PRICE_INR, PRICE_USD: config.PRICE_USD};
const unfilled = expected.concat('API_BASE').filter(key =>
  typeof values[key] !== 'string' || !values[key].trim() || /\{\{/.test(values[key]));
if (!config.SITE_NAME || /\{\{/.test(config.SITE_NAME)) unfilled.push('SITE_NAME');
for (const key of ['PRICE_INR', 'PRICE_USD']) {
  if (typeof values[key] !== 'string' || !/^[0-9][0-9,]*$/.test(values[key])) throw new Error(`${key} must be a filled price.`);
}
if (production && unfilled.length) throw new Error(`Production build blocked: fill ${unfilled.join(', ')} in ${configPath}`);
const escape = value => String(value).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const ph = name => !values[name] || /\{\{/.test(values[name])
  ? `<mark class="placeholder">${escape(values[name] || `{{${name}}}`)}</mark>` : escape(values[name]);
const substitute = html => html.replace(/\{\{([A-Z0-9_]+)\}\}/g, (_, name) => {
  if (!Object.hasOwn(values, name)) throw new Error(`Unknown placeholder: ${name}`);
  return ph(name);
});
let apiOrigin = '';
if (!unfilled.includes('API_BASE')) {
  const url = new URL(config.API_BASE);
  if (!['https:', 'http:'].includes(url.protocol) || url.username || url.password || url.pathname !== '/'
      || url.search || url.hash || config.API_BASE.endsWith('/'))
    throw new Error('API_BASE must be an HTTP(S) origin without a trailing slash.');
  if (production && url.protocol !== 'https:') throw new Error('Production API_BASE must use HTTPS.');
  apiOrigin = url.origin;
}
if (production) {
  for (const key of ['DOWNLOAD_URL', 'WEBSITE_DOMAIN']) {
    const url = new URL(values[key]);
    if (url.protocol !== 'https:' || url.username || url.password) throw new Error(`${key} must be an HTTPS URL.`);
  }
  if (!/^[a-f0-9]{64}$/i.test(values.DOWNLOAD_SHA256)) throw new Error('DOWNLOAD_SHA256 must have 64 hexadecimal characters.');
  for (const key of ['SUPPORT_EMAIL', 'GRIEVANCE_EMAIL']) {
    if (!/^[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+$/.test(values[key])) throw new Error(`${key} must be an email address.`);
  }
  if (Object.values(values).some(v => /\{\{/.test(v))) throw new Error('Unfilled configuration placeholder.');
}
const dist = path.join(root, 'dist');
// This constant target is verified before recursive deletion.
if (path.dirname(dist) !== root || path.basename(dist) !== 'dist') throw new Error('Unsafe build path.');
await rm(dist, {recursive: true, force: true});
await mkdir(path.join(dist, 'assets'), {recursive: true});
const assets = {};
async function asset(name, bytes) {
  const ext = path.extname(name), stem = path.basename(name, ext);
  const hashed = `${stem}.${createHash('sha256').update(bytes).digest('hex').slice(0,12)}${ext}`;
  await writeFile(path.join(dist, 'assets', hashed), bytes);
  assets[name] = `/assets/${hashed}`;
}
const manifest = JSON.parse(await readFile(path.join(root, 'assets/manifest.json'), 'utf8'));
// Videos (record_videos.py) and the class's checked sheets and report cards (make_class.py) ship as files too.
const videos = JSON.parse(await readFile(path.join(root, 'assets/video/videos.json'), 'utf8'));
const classData = JSON.parse(await readFile(path.join(root, 'src/class.json'), 'utf8'));
const requiredAssets = new Set([
  'logo.webp', 'favicon.ico', 'social.webp', 'geist-latin.woff2', 'geist-mono-latin.woff2', 'geist-OFL.txt',
  'caveat-latin-600.woff2', 'caveat-OFL.txt',
  ...Object.values(manifest).flatMap(record => record.variants.map(variant => variant.file)),
  ...Object.keys(videos).flatMap(name => [`video/${name}.mp4`, `video/${name}.webm`,
    ...(name.endsWith('-m') ? [] : [`video/${name}-poster.webp`])]),
  ...(config.FILM_READY ? ['video/crator-film.mp4', 'video/crator-film-poster.webp'] : []),
  ...classData.rows.flatMap(row => row.checked ? [row.checked.file, row.report.file] : []),
]);
for (const name of requiredAssets) {
  await asset(name, await readFile(path.join(root, 'assets', name)));
}
const css = (await readFile(path.join(root, 'src/site.css'), 'utf8'))
  .replaceAll('GEIST_FONT_URL', assets['geist-latin.woff2'])
  .replaceAll('GEIST_MONO_URL', assets['geist-mono-latin.woff2'])
  .replaceAll('CAVEAT_FONT_URL', assets['caveat-latin-600.woff2']);
await asset('site.css', Buffer.from(css));
await asset('no-script.css', await readFile(path.join(root, 'src/no-script.css')));
await asset('theme.js', await readFile(path.join(root, 'src/theme.js')));
await asset('motion.mjs', await readFile(path.join(root, 'src/motion.mjs')));
await asset('forms.mjs', await readFile(path.join(root, 'src/forms.mjs')));
function shot(name, alt, eager = false, kind = 'card') {
  const variants = manifest[name].variants;
  const largest = variants.at(-1);
  const sizes = {
    film: '(max-width: 860px) 358px, 800px',
    wide: '(max-width: 860px) calc(100vw - 32px), 1180px',
    half: '(max-width: 860px) calc(100vw - 32px), 580px',
    tile: '(max-width: 860px) calc(100vw - 80px), 560px',
    report: '(max-width: 860px) 70vw, 300px',
    closing: '(max-width: 860px) calc(100vw - 64px), 460px',
  }[kind] || '(max-width: 699px) calc(100vw - 48px), 440px';
  const srcset = variants.map(v => `${assets[v.file]} ${v.width}w`).join(', ');
  return `<img src="${assets[largest.file]}" srcset="${srcset}" sizes="${sizes}"
    width="${largest.width}" height="${largest.height}" alt="${escape(alt)}"
    ${eager ? 'fetchpriority="high"' : 'loading="lazy"'} decoding="async">`;
}
const routes = [
  ['', 'Home'], ['features','Features'], ['how-it-works','How it works'], ['download','Download'],
  ['activate','Activate offline'], ['privacy','Privacy policy'],
  ['open-source','Open-source licences'], ['terms','Terms'], ['refund','Refund policy'], ['contact','Contact'],
  ['about','About'], ['pricing','Pricing'], ['404','Page not found']
];
const href = route => route ? `/${route}/` : '/';
const descriptions = {
  features: 'Read bubbles, barcodes, QR codes and handwritten numbers on your PC. Design sheets, check flagged answers and export marks and student reports with CRATOR.',
  'how-it-works': 'Choose or design an answer sheet, scan it, check any flags and grade your exam. See how CRATOR takes paper sheets to results on your PC.',
  download: 'CRATOR for Windows: free demo details, installation steps, system requirements and update information. The installer is being prepared.',
  activate: 'Activate your paid CRATOR licence on an offline PC using the request code and signed licence file.',
  privacy: 'How CRATOR handles your information, local answer sheets, optional Google AI, licensing and website privacy.',
  terms: 'CRATOR licence terms, activation, free demo, updates, licence moves and purchase conditions.',
  refund: 'CRATOR refund policy: request a refund within 48 hours of purchase, with the PC online to remove the licence.',
  contact: 'Contact CRATOR for product questions, licence help, support and purchase enquiries.',
  about: 'Who makes CRATOR: read and grade answer sheets on your own computer, for anyone who checks OMR sheets.',
  pricing: 'Buy CRATOR with a one-time payment: one PC licence for life, every feature and one year of updates. Contact us by email or WhatsApp.',
  'open-source': 'Read the licences and notices for the open-source components and self-hosted fonts distributed with CRATOR.',
  '404': 'This CRATOR page could not be found. Visit Home or contact us for help.',
};
function layout(route, title, body, script = false,
  description = descriptions[route] ?? 'Check thousands of OMR sheets in minutes on your own PC. Print on plain paper, scan, and CRATOR ' +
    'reads bubbles, barcodes and handwritten numbers.') {
  if (route) body = `<div class="wrap${route === 'open-source' ? ' open-source-notices' : ''}">${body}</div>`;
  return gateSales(pageLayout({route, title, body, forms: script, description, config, values,
    unfilled, production, assets, ph, escape}), config.SALES_OPEN);
}
// Page headings carry no kicker label: the heading speaks for itself.
const head = (_label, title, lead = '') => `<div class="page-head">
<h1>${title}</h1>${lead ? `<p class="lead">${lead}</p>` : ''}</div>`;
const bodies = {};
// The published, measured figures (SPEED.md) supply the headline and speed band.
const measured = JSON.parse(await readFile(path.join(root, 'speed.json'), 'utf8'));
const rates = {minute: measured.published, hour: measured.published * 60};
bodies[''] = homePage({shot, assets, rates, measured, prices: values, filmReady: config.FILM_READY});
bodies.features = featuresPage({shot});
bodies['how-it-works'] = howPage({shot});
const downloadLink = unfilled.includes('DOWNLOAD_URL') ? `<p>Installer link: ${ph('DOWNLOAD_URL')}</p>${!config.SALES_OPEN
  ? '<p><a data-sales-cta class="button" href="/download/">Download CRATOR for Windows</a></p>' : ''}` : `<p>
<a data-sales-cta class="button" href="${escape(values.DOWNLOAD_URL)}">Download CRATOR for Windows</a>
</p>`;
bodies.download = `${head('', 'Download CRATOR', 'Try it on the PC you will use for your sheets.')}
<div class="prose"><div id="free-demo">${downloadLink}
<h2>Start your free demo</h2>
<ol><li>Download and install CRATOR.</li>
<li>Open it. Enter your school name, your name, mobile number and e-mail, agree to the Terms and Privacy policy, and press <strong>Start free demo</strong>.</li>
<li>10,000 scans or 7 days, whichever comes first.</li></ol>
<p>No key needed. GST and billing details are optional. One free demo per PC. The demo needs the internet.</p>
<p>Outputs carry a small CRATOR DEMO mark. Saving templates to share needs a licence.</p></div>
<p>Installer SHA-256: <span class="download-code">${ph('DOWNLOAD_SHA256')}</span></p>
<p>Check that your downloaded file's SHA-256 matches before opening it.</p>
<h2>System requirements</h2>
<ul><li>A 64-bit Windows PC. Windows first. A Mac version is on the way.</li>
<li>Clear JPG, PNG, TIFF, BMP or WebP scans. Keep the four corner marks visible.</li>
<li>Space for your scans, results and backups. Try the demo on your PC before buying.</li></ul>
<p>The demo needs the internet. After purchase, activate once. CRATOR then works offline forever.</p>
<p>Google AI and update downloads use the internet only when you choose them.</p>
<h2>Updates</h2><p>Your purchase includes 1 year of updates. Renew updates later if you want. Your version keeps working forever.</p>
<h2>Windows download warnings</h2><p>A new app may show a warning. Check that you used our installer link above. These pictures show the steps; Windows may use different words.</p></div>
<ol class="windows-steps">
<li class="card"><div class="dialog" aria-label="Illustration: browser download warning"><p class="dialog-label">Downloads</p>
<p>CRATOR installer is not commonly downloaded.</p><span class="dialog-choice">⋯</span></div>
<p>Open Downloads. Choose the file's <strong>three dots</strong>, then <strong>Keep</strong> and <strong>Keep anyway</strong>.</p></li>
<li class="card"><h2 class="prose-heading">Windows SmartScreen</h2><div class="dialog" aria-label="Illustration: Windows SmartScreen">
<p class="dialog-label">Windows protected your PC</p><span class="dialog-choice">More info</span><span class="dialog-choice">Run anyway</span></div>
<p>Check the app is CRATOR. Choose <strong>More info</strong>, then <strong>Run anyway</strong>.</p></li>
<li class="card"><div class="dialog" aria-label="Illustration: installer"><p class="dialog-label">CRATOR setup</p>
<p>Choose where to install CRATOR.</p><span class="dialog-choice">Install</span></div><p>Finish setup. Open CRATOR and press <strong>Start free demo</strong>, or enter your paid key.</p></li>
</ol><section class="section"><div class="notice"><h2>If Windows blocks the app</h2>
<p>Windows 11 Smart App Control may block a new app without a Run anyway button. Keep your security settings on. <a href="/contact/">Contact us for help.</a></p></div></section>`;
bodies.activate = `${head('For a PC without internet', 'Activate offline',
  'Open this page from the QR code shown on the PC you want to activate.')}
<div class="form-shell">
<p>We send your paid key, hashed PC identifiers, installation ID, app version and activation request code to the licensing
  service. It prepares a signed file for the original PC, valid for the lifetime of this licence on that PC. No student data is sent. <a
  href="/privacy/">Read the privacy policy.</a>
</p>
<form id="activation-form" autocomplete="off" hidden>
<div class="notice">
<p>Key ending in <strong data-key-ending>
</strong>. This counts as one PC on your paid licence. Only press the button if this is the PC you intend to activate.</p>
</div>
<div class="actions">
<button class="button" type="submit">Create my licence file</button>
</div>
</form>
<div class="status" data-status role="status" aria-live="polite" aria-atomic="true">
</div>
<p data-download>
</p>
<div data-load-steps hidden>
<h2>Load the file in CRATOR</h2>
<ol class="checklist">
<li>Save <strong>CRATOR.licence</strong> on this device. On a phone, use your Downloads folder.</li>
<li>Copy the file to a pen drive and transfer it to the original PC.</li>
<li>Open <strong>CRATOR → Settings → Licence → Load a licence file</strong>.</li>
<li>Select the file. CRATOR checks its signature and whether it belongs to this PC.</li>
<li>Activate once. Your paid version then keeps working without internet or licence renewal.</li>
</ol>
</div>
<noscript>
<p>Offline activation needs JavaScript. Contact <a href="/contact/">support</a> for help.</p>
</noscript>
</div>`;
bodies.about = `${head('', 'Made for your school office.', 'From paper sheets to results you can share.')}<div class="prose">
<p>Make a sheet or use one you already have. Scan it, check any flags, and add your answer key.</p>
<p>CRATOR reads and grades on your PC. Google AI is there if you want it, with your own key.</p>
<h2>Who we are</h2><p>${ph('BUSINESS_NAME')}, a venture of ${ph('PARENT_BUSINESS_NAME')}<br>Owner: ${ph('OWNER_NAME')}<br>GSTIN: ${ph('BUSINESS_GSTIN')}</p>
<p>Address: ${ph('POSTAL_ADDRESS')}<br>Website: ${ph('WEBSITE_DOMAIN')}</p>
<p>Support: ${ph('SUPPORT_EMAIL')}<br>Phone / WhatsApp: ${ph('PHONE_WHATSAPP')}</p>
<a href="/contact/">Talk to us</a></div>`;
bodies.pricing = `${head('', 'One price. Yours for life.')}
<div class="price-card card"><p class="price">₹${ph('PRICE_INR')}</p><p>one time, including GST</p><p class="international">$${ph('PRICE_USD')} outside India</p>
<ul class="checklist"><li>One licence for one PC, for life</li><li>Every feature</li>
<li>Works offline after a one-time activation</li><li>1 year of updates included, renew later if you want</li>
<li>Move it to a new PC twice a year</li><li>48-hour refund</li><li>No subscription, ever</li></ul>
<div class="actions"><button class="button" type="button" data-buy-open aria-haspopup="dialog" aria-controls="buy-contact">Talk to us to buy</button><a data-sales-cta class="button secondary" href="/download/#free-demo">Try the free demo first</a></div>
<p class="fine">Google AI is optional and billed by Google to your own key.</p></div>
<div class="prose"><p>After the first year, keep using your version forever. Renew updates if you want new versions.</p>
<p>To move, release the licence on your old PC while it is online. Then activate your new PC. If the old PC has died, contact us.</p>
<p>Ask for a refund within 48 hours of purchase. Keep the PC online so we can remove the licence.</p>
<p><a href="/terms/">Terms</a> · <a href="/refund/">Refund policy</a></p></div>`;
bodies['404'] = `${head('A missing page', "We can't find that page.",
  'Head home or talk to us. We will help you find it.')}
<div class="actions">
<a class="button" href="/">Go to Home</a>
<a class="button secondary" href="/contact/">Contact us</a>
</div>`;
function legalContent(html) {
  // Keep the plain-language summary above the long section index on legal pages.
  const first = html.match(/^(\s*<h2>In short<\/h2>[\s\S]*?<\/ul>)\s*/);
  const summary = first ? `<div class="legal-summary">${first[1]}</div>` : '';
  if (first) html = html.slice(first[0].length);
  const entries = [];
  const content = html.replace(/<table>[\s\S]*?<\/table>/g,
    table => `<div class="legal-table" role="region" aria-label="Policy details" tabindex="0">${table}</div>`)
    .replace(/<h([23])>(.*?)<\/h\1>/g, (_, level, text) => {
    const id = `section-${entries.length + 1}`;
    entries.push({id, text});
    return `<h${level} id="${id}">${text}</h${level}>`;
  });
  return `${summary}<nav class="contents" aria-label="On this page">
<strong>On this page</strong>
<ol>
    ${entries.map(({id, text}) => `<li>
<a href="#${id}">${text}</a>
</li>`).join('\n')}
    </ol>
</nav>${content}`;
}
const markdown = new Marked({gfm: true, renderer: {html({text}) {return escape(text);}}});
for (const [route, filename] of [['privacy','privacy'],['terms','terms'],['refund','refund'],['contact','contact']]) {
  const source = await readFile(path.join(root, '../legal', `${filename}.md`), 'utf8');
  const match = source.match(/^---\n([\s\S]*?)\n---\n([\s\S]*)$/);
  if (!match) throw new Error(`Missing front matter: ${filename}`);
  const metadata = Object.fromEntries(match[1].split('\n').map(line => {
    const at = line.indexOf(':');
    return [line.slice(0, at), line.slice(at + 1).trim()];
  }));
  for (const key of ['title','version','effective','review']) if (!metadata[key]) throw new Error(`Missing ${key}: ${filename}`);
  bodies[route] = `${head('Your agreement and information',escape(metadata.title))}<article class="prose">
<p class="metadata">Version ${escape(metadata.version)} · Effective ${escape(metadata.effective)}
  ${!production ? ' · Draft: lawyer review pending' : ''}</p>
${legalContent(substitute(markdown.parse(match[2])))}</article>`;
}
// Signing is not unconditional approval: primary Microsoft sources read 2026-10-09.
// https://support.microsoft.com/en-us/windows/security/threat-malware-protection/smart-app-control-frequently-asked-questions
// https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/smartscreen-reputation
const noticeRoot = path.join(root, '../legal/third_party');
const noticeIndex = JSON.parse(await readFile(path.join(noticeRoot, 'index.json'), 'utf8'));
const noticeSections = [];
for (const component of noticeIndex.components) {
  const files = [];
  for (const filename of component.files) {
    const source = path.resolve(noticeRoot, component.id, filename);
    if (!source.startsWith(path.resolve(noticeRoot) + path.sep)) throw new Error('Unsafe notice path');
    const bytes = await readFile(source);
    if (/\.(docx|rtf)$/i.test(filename)) {
      const relative = `open-source/files/${component.id}/${filename}`;
      const target = path.join(dist, relative);
      await mkdir(path.dirname(target), {recursive: true});
      await writeFile(target, bytes);
      files.push(`<p>
<a href="/${escape(relative)}" download>Download ${escape(filename)}</a>
</p>`);
    } else {
      let text;
      try {
        text = new TextDecoder('utf-8', {fatal: true}).decode(bytes);
      } catch {
        text = new TextDecoder('windows-1252').decode(bytes);
      }
      const relative = `open-source/files/${component.id}/${filename}.txt`;
      const target = path.join(dist, relative);
      await mkdir(path.dirname(target), {recursive: true});
      await writeFile(target, text, 'utf8');
      files.push(`<details class="licence-section" data-licence="/${escape(relative)}">
        <summary>${escape(filename)}</summary>
        <p>
<a href="/${escape(relative)}">Read the full ${escape(filename)} text</a>
</p>
        <pre class="notice-text" data-licence-text>
</pre>
        <p class="hint" data-licence-status role="status">
</p>
      </details>`);
    }
  }
  noticeSections.push(`<section id="${escape(component.id)}">
<h2>${escape(component.name)} ${escape(component.version)}</h2>
    <p>${escape(component.licence)}</p>${files.join('\n')}</section>`);
}
bodies['open-source'] = `${head('The components we distribute', 'Open-source licences')}
  <p>These terms apply to the named components. CRATOR's own code has separate terms.</p>
  <ul class="licence-index">${noticeIndex.components.map(component => `<li>
<a href="#${escape(component.id)}">${escape(component.name)} ${escape(component.version)}</a>
</li>`).join('')}</ul>
  <section id="geist-font">
<h2>Geist Variable website font</h2>
<p>SIL Open Font License 1.1</p>
    <details class="licence-section" data-licence="${assets['geist-OFL.txt']}">
<summary>Geist OFL licence</summary>
      <p>
<a href="${assets['geist-OFL.txt']}">Read the full Geist licence</a>
</p>
      <pre class="notice-text" data-licence-text>
</pre>
<p data-licence-status role="status">
</p>
</details>
</section>
  <section id="caveat-font">
<h2>Caveat 5.3.0 website font (the handwritten "click me" hints)</h2>
<p>SIL Open Font License 1.1. Copyright 2014 The Caveat Project Authors.</p>
    <details class="licence-section" data-licence="${assets['caveat-OFL.txt']}">
<summary>Caveat OFL licence</summary>
      <p>
<a href="${assets['caveat-OFL.txt']}">Read the full Caveat licence</a>
</p>
      <pre class="notice-text" data-licence-text>
</pre>
<p data-licence-status role="status">
</p>
</details>
</section>
  ${noticeSections.join('\n')}`;
for (const [route, title] of routes) {
  const target = route === '404' ? path.join(dist, '404.html') : path.join(dist, route, 'index.html');
  await mkdir(path.dirname(target), {recursive:true});
  await writeFile(target, layout(route,title,bodies[route],route === 'activate'));
}
// The extra no-barcode measurement stays in the repository, outside the public notes.
const speedNotes = (await readFile(path.join(root, 'SPEED.md'), 'utf8'))
  .split('\n## Extra measurement:')[0];
await writeFile(path.join(dist, 'speed-notes.txt'), speedNotes);
const csp = [
  "default-src 'none'", "script-src 'self' https://static.cloudflareinsights.com", "style-src 'self'", "img-src 'self'", "media-src 'self'", "font-src 'self'",
  `connect-src 'self' https://cloudflareinsights.com${apiOrigin ? ` ${apiOrigin}` : ''}`, "base-uri 'none'", "form-action 'none'",
  "frame-ancestors 'none'", "object-src 'none'", "worker-src 'none'"
].join('; ');
await writeFile(path.join(dist, '_headers'), `/*
  Content-Security-Policy: ${csp}
  Strict-Transport-Security: max-age=31536000; includeSubDomains
  X-Content-Type-Options: nosniff
  Referrer-Policy: no-referrer
  Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), usb=()
  X-Frame-Options: DENY
/assets/*
  Cache-Control: public, max-age=31536000, immutable
`);
const canonicalOrigin = values.WEBSITE_DOMAIN.replace(/\/$/, '');
await writeFile(path.join(dist, 'robots.txt'), `User-agent: *\nAllow: /\nSitemap: ${canonicalOrigin}/sitemap.xml\n`);
await writeFile(path.join(dist, 'sitemap.xml'), `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${routes.filter(([route]) => route !== '404').map(([route]) => `  <url><loc>${escape(canonicalOrigin + href(route))}</loc></url>`).join('\n')}\n</urlset>\n`);
await writeFile(path.join(dist, '_redirects'), '/demo/ /download/ 301\n/demo /download/ 301\n/request-demo /download/ 301\n');
const weights = [];
for (const [route] of routes) {
  const file = route === '404' ? '404.html' : path.join(route, 'index.html');
  const fullHtml = await readFile(path.join(dist, file), 'utf8');
  // Images inside <template> load only when a visitor opens them; videos stream when played. Both are counted apart.
  const html = fullHtml.replace(/<template[\s\S]*?<\/template>/g, '');
  const onDemand = new Set([...fullHtml.matchAll(/<template[\s\S]*?<\/template>/g)]
    .flatMap(match => [...match[0].matchAll(/src="(\/assets\/[^"]+)"/g)].map(m => m[1])));
  const media = new Set([...html.matchAll(/<source\b[^>]*\bsrc="(\/assets\/[^"]+)"/g)].map(m => m[1]));
  const responsive = new Map();
  for (const match of html.matchAll(/srcset="([^"]+)"/g)) {
    const variants = match[1].split(',').map(value => value.trim().split(' ')[0]);
    responsive.set(variants.at(-1), variants[0]);
  }
  const resources = new Set([assets['site.css'], assets['no-script.css'], assets['motion.mjs'], assets['theme.js'],
    assets['geist-latin.woff2'],
    assets['logo.webp'], assets['favicon.ico']]);
  for (const match of html.matchAll(/(?:src|data-timeline|data-poster)="(\/assets\/[^" ]+)"/g)) {
    if (!media.has(match[1])) resources.add(match[1]);
  }
  const sizeOf = async uris => {
    let total = 0;
    for (const uri of uris) total += (await readFile(path.join(dist, uri.slice(1)))).length;
    return total;
  };
  let max = Buffer.byteLength(fullHtml);
  let mobile = max;
  let codeGzip = gzipSync(Buffer.from(fullHtml)).length;
  for (const uri of resources) {
    const bytes = await readFile(path.join(dist, uri.slice(1)));
    max += bytes.length;
    const small = responsive.get(uri);
    mobile += small ? (await readFile(path.join(dist, small.slice(1)))).length : bytes.length;
    if (/\.(css|mjs)$/.test(uri)) codeGzip += gzipSync(bytes).length;
  }
  const heroAssets = (await readFile(path.join(dist, assets['geist-latin.woff2'].slice(1)))).length
    + (await readFile(path.join(dist, assets['logo.webp'].slice(1)))).length
    + (route === '' ? (await readFile(path.join(dist, assets[manifest['hero-sheet'].variants[1].file].slice(1)))).length : 0);
  weights.push({page: route || 'home', htmlBytes: Buffer.byteLength(html), htmlCssJsGzipBytes: codeGzip,
    heroImagesAndFontsBytes: heroAssets, maxFullScrollBytes: max, mobileFullScrollBytes: mobile,
    maxInitialBytes: max, mobileInitialBytes: mobile, videoBytes: await sizeOf(media),
    onDemandImageBytes: await sizeOf(onDemand),
    note: 'Cold full-scroll estimates use uncompressed code and unique images (video posters included); mobile selects 480px, '
      + 'max the largest variant. The gzip code budget is reported separately. Videos (all formats, streamed when played) '
      + 'and images opened on demand are reported apart.'});
}
await writeFile(path.join(dist, 'page-weights.json'), JSON.stringify(weights,null,2)+'\n');
await checkLinks(dist);
const buildStatus = production ? 'Production configuration validated.' : `${staging ? 'Staging (indexable)' : 'Preview'}: ${unfilled.length} unfilled settings highlighted.`;
console.log(`Built ${routes.length} pages. ${buildStatus}`);
