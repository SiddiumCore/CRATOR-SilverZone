import {readFile, writeFile, mkdir, readdir, rm} from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';
import {Marked} from 'marked';
import {checkLinks} from './check-links.mjs';

const root = path.dirname(fileURLToPath(import.meta.url));
const args = process.argv.slice(2);
const production = args.includes('--production');
const configFlag = args.indexOf('--config');
const configPath = configFlag < 0 ? path.join(root, 'config.json') : path.resolve(args[configFlag + 1]);
const config = JSON.parse(await readFile(configPath, 'utf8'));
const expected = ['BUSINESS_NAME','OWNER_NAME','POSTAL_ADDRESS','SUPPORT_EMAIL','PHONE_WHATSAPP',
  'GRIEVANCE_OFFICER_NAME','GRIEVANCE_EMAIL','COURT_CITY','REFUND_DAYS','WEBSITE_DOMAIN',
  'SUPPORT_HOURS','DOWNLOAD_URL','DOWNLOAD_SHA256'];
const values = {...config.placeholders, API_BASE: config.API_BASE};
const unfilled = expected.concat('API_BASE').filter(key => typeof values[key] !== 'string' || !values[key].trim() || /\{\{/.test(values[key]));
if (!config.SITE_NAME || /\{\{/.test(config.SITE_NAME)) unfilled.push('SITE_NAME');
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
  if (!['https:', 'http:'].includes(url.protocol) || url.username || url.password || url.pathname !== '/' || url.search || url.hash || config.API_BASE.endsWith('/'))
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
  if (!/^[1-9]\d*$/.test(values.REFUND_DAYS)) throw new Error('REFUND_DAYS must be a positive integer.');
  for (const key of ['SUPPORT_EMAIL', 'GRIEVANCE_EMAIL']) if (!/^[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+$/.test(values[key])) throw new Error(`${key} must be an email address.`);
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
for (const name of await readdir(path.join(root, 'assets'))) if (name !== 'manifest.json') await asset(name, await readFile(path.join(root, 'assets', name)));
await asset('site.css', await readFile(path.join(root, 'src/site.css')));
await asset('forms.mjs', await readFile(path.join(root, 'src/forms.mjs')));
const manifest = JSON.parse(await readFile(path.join(root, 'assets/manifest.json'), 'utf8'));
function shot(name, alt, eager = false) {
  const variants = manifest[name].variants, largest = variants.at(-1);
  return `<img src="${assets[largest.file]}" srcset="${variants.map(v => `${assets[v.file]} ${v.width}w`).join(', ')}" sizes="(max-width: 699px) calc(100vw - 64px), (max-width: 999px) 600px, 560px" width="${largest.width}" height="${largest.height}" alt="${escape(alt)}" ${eager ? 'fetchpriority="high"' : 'loading="lazy"'} decoding="async">`;
}
const routes = [
  ['', 'Home'], ['features','Features'], ['how-it-works','How it works'], ['download','Download'],
  ['demo','Request a demo'], ['activate','Activate offline'], ['privacy','Privacy policy'],
  ['open-source','Open-source licences'], ['terms','Terms'], ['refund','Refund policy'], ['contact','Contact'], ['about','About'], ['pricing','Pricing'], ['404','Page not found']
];
const href = route => route ? `/${route}/` : '/';
function layout(route, title, body, script = false, description = 'Read OMR sheets on your own PC. Design, scan, review and evaluate with CRATOR.') {
  const canonical = !unfilled.includes('WEBSITE_DOMAIN') ? `<link rel="canonical" href="${escape(values.WEBSITE_DOMAIN.replace(/\/$/, '') + href(route))}">` : '';
  const social = !unfilled.includes('WEBSITE_DOMAIN') ? values.WEBSITE_DOMAIN.replace(/\/$/, '') + assets['social.webp'] : assets['social.webp'];
  const nav = [['features','Features'],['how-it-works','How it works'],['download','Download'],['pricing','Pricing'],['demo','Request a demo']];
  return `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>${escape(title)} · ${escape(config.SITE_NAME)}</title><meta name="description" content="${escape(description)}">${canonical}<meta property="og:title" content="${escape(title)} · ${escape(config.SITE_NAME)}"><meta property="og:description" content="${escape(description)}"><meta property="og:type" content="website"><meta property="og:image" content="${escape(social)}"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630"><meta property="og:image:alt" content="CRATOR: Read OMR sheets on your own PC"><meta name="crator-api" content="${escape(config.API_BASE)}"><link rel="icon" href="${assets['favicon.ico']}"><link rel="stylesheet" href="${assets['site.css']}">${script ? `<script type="module" src="${assets['forms.mjs']}"></script>` : ''}</head>
<body><a class="skip" href="#main">Skip to content</a>${!production ? `<div class="draft">Launch preview · highlighted details await the owner · legal review pending${unfilled.includes('API_BASE') ? ` · Service address: ${ph('API_BASE')}` : ''}</div>` : ''}
<header class="site-header"><div class="wrap header-row"><a class="brand" href="/" aria-label="CRATOR home"><img src="${assets['logo.webp']}" width="34" height="34" alt="">${escape(config.SITE_NAME)}</a><nav class="nav" aria-label="Main">${nav.map(([r,t]) => `<a ${r === 'demo' ? 'class="button"' : ''} href="${href(r)}" ${r === route ? 'aria-current="page"' : ''}>${t}</a>`).join('')}</nav></div></header>
<main id="main" class="wrap" tabindex="-1">${body}</main>
<footer class="footer"><div class="wrap footer-row"><div><strong>${escape(config.SITE_NAME)} · OMR on your PC</strong><p>School staff stay in control of the results.</p><p>${ph('BUSINESS_NAME')}</p></div><div><nav class="footer-links" aria-label="Footer">${[['about','About'],['contact','Contact'],['privacy','Privacy'],['terms','Terms'],['refund','Refund policy'],['open-source','Open-source licences'],['activate','Activate offline']].map(([r,t])=>`<a href="${href(r)}">${t}</a>`).join('')}</nav><p>No cookies. No trackers. <a href="/privacy/">Read our privacy policy.</a></p></div></div></footer></body></html>`;
}
const head = (eyebrow, title, lead = '') => `<div class="page-head"><p class="eyebrow">${eyebrow}</p><h1>${title}</h1>${lead ? `<p class="lead">${lead}</p>` : ''}</div>`;
const journey = `<ol class="journey">${[
  ['Design or pick a sheet','Use a library template, draw an existing layout or design your own.'],
  ['Print','Print blank sheets at the correct scale. Students fill them in.'],
  ['Scan','Turn the completed sheets into a folder of clear scans.'],
  ['Review','Open flagged sheets, check doubtful marks and correct them.'],
  ['Evaluate','Apply your answer key, marking rules and grades.'],
  ['Share results','Approve the results, then export reports and checked sheets.']
].map(([t,p],i)=>`<li><span class="step-number">0${i+1}</span><strong>${t}</strong><span class="muted">${p}</span></li>`).join('')}</ol>`;
const features = [
  ['Templates and a sheet designer','Pick a template or build a printable sheet with bubble groups, codes and handwriting fields.'],
  ['Work with your sheet layout','Draw fields on an existing sheet and test alignment on samples. Layouts still need a suitable template and clear scans.'],
  ['Codes and roll numbers','Read bubble IDs, barcodes, QR codes and boxed digits alongside answers.'],
  ['Handwriting, with a choice','Read handwriting offline. Optional Google AI reads selected image areas using your own Google key. A billing-enabled paid key is recommended for student information.'],
  ['Review with the sheet beside you','See why a sheet was flagged, inspect the original and make corrections before evaluation.'],
  ['Evaluation and useful reports','Apply answer keys and marking rules. Export Excel, PDF analysis and checked-sheet images.']
];
const featureCards = (heading = 'h3') => `<div class="grid features-grid">${features.map(([t,p])=>`<article class="card"><${heading}>${t}</${heading}><p class="muted">${p}</p></article>`).join('')}</div>`;
const speed = JSON.parse(await readFile(path.join(root, 'speed.json'), 'utf8'));
const speedClaim = `About ${speed.published.toLocaleString('en-IN')} sheets a minute on an Intel Core i7-14700K (${speed.cpu.NumberOfCores} cores).`;
const speedSection = `<section class="section" aria-labelledby="speed"><div class="section-intro"><p class="eyebrow">Measured, not estimated</p><h2 id="speed">A folder of scans. A few minutes.</h2></div><div class="metric"><div><div class="metric-number">${speed.published.toLocaleString('en-IN')}</div><span>sheets / minute</span></div><div class="metric-copy"><p><strong>${speedClaim}</strong></p><p>Reading a one-page, 160-question bubble sheet. Median of three 300-sheet runs, including startup and Excel/CSV export.</p></div></div><p><strong>On a typical 4-core school PC: about ${speed.fourWorkers.published.toLocaleString('en-IN')} sheets a minute</strong> (measured with 4 workers on the same PC).</p><p class="hint">The 4-core figure is a comparison using reduced parallel processing, not a separate school-PC test. Repeated copies of a sample sheet were used. Scanning, human review, handwriting and evaluation are outside this timing; actual speed depends on your PC and sheet. <a href="/speed-notes.txt">Measurement notes and command</a>.</p></section>`;
const demoStatistics = `<p>Daily usage statistics are <strong>compulsory for the demo</strong>. The activation screen will state this before activation. They contain no student data and use only a random installation ID. If your school does not want them, <a href="/contact/">ask us for a short trial without the demo</a>.</p>`;
const localNote = `<div class="notice"><h2>Your data stays on your PC</h2><p>Normal sheet processing keeps scans, names, answers, marks, results and templates on your PC without uploading their contents to CRATOR's servers. Licence checks send hashed PC details; planned daily usage statistics contain counts and technical information. Paid users will be able to switch statistics off.</p>${demoStatistics}<p>Optional AI sends selected handwriting images, field names and reading instructions directly to Google under your own key. Check the saved reader choice before starting. <a href="/privacy/">See every connection in the privacy policy.</a></p></div>`;
const bodies = {};
bodies[''] = `<section class="hero"><div><p class="eyebrow">An OMR studio for your school</p><h1>Read OMR sheets on your own PC.</h1><p class="lead">Results in minutes; sheet reading and results stay on your PC.</p><p class="muted">From a blank sheet to reviewed results, in one place. Optional AI is a separate choice that sends selected handwriting crops to Google.</p><div class="actions"><a class="button" href="/demo/">Request a demo</a><a class="button secondary" href="/how-it-works/">See how it works</a></div><p class="hint">Paid licences work offline between renewals. One-year offline licence files are available.</p></div><figure class="hero-visual"><div class="bubble-row" aria-hidden="true"><i></i><i></i><i></i><i></i></div>${shot('designer','CRATOR sheet designer with a blank 50-question class-test sheet',true)}<figcaption class="visual-label">Your sheet. Your computer. Your review.</figcaption></figure></section><section class="section" aria-labelledby="journey"><div class="section-intro"><p class="eyebrow">From paper to results</p><h2 id="journey">A familiar school workflow</h2><p class="muted">Keep the paper process you know. Let CRATOR handle the reading and help you check the doubtful sheets.</p></div>${journey}</section>${speedSection}<section class="section" aria-labelledby="features"><h2 id="features">Built for the whole job</h2>${featureCards()}<p><a href="/features/">Explore the features</a></p></section><section class="section">${localNote}</section><section class="section"><h2>Try it with your own sheet layout</h2><p class="lead">The demo gives you 10,000 scans or seven days, whichever comes first. It needs internet at activation and each batch; a demo on a virtual machine has 1,000 scans.</p><a class="button" href="/demo/">Request a demo</a></section>`;
bodies.features = `${head('Tools for school staff','A sheet-to-results workspace','Design a sheet, read it, review the flags and evaluate with your marking rules.')}${featureCards('h2')}<section class="section"><h2>Offline is the normal reading path</h2><p>Bubble reading, local handwriting, review and evaluation run on your PC. Paid online licences renew within 30 days; an approved offline licence file covers up to one year. Demos require internet for each batch.</p>${localNote}</section><section class="section"><h2>Review remains part of the job</h2><p>Any sheet layout needs a suitable template. Test your paper and scans first. OMR and handwriting can be wrong, including on sheets with no flag; approve results before publishing.</p><a class="button" href="/demo/">Request a demo</a></section>`;
bodies['how-it-works'] = `${head('Six steps, one workspace','How CRATOR works','See the steps below, illustrated with demo sheets and example results.')}${journey}<div class="workflow"><article><div class="workflow-text"><p class="eyebrow">01 · Design and print</p><h2>Start with a sheet that fits</h2><p>Pick a library template, draw fields on your existing layout, or build a blank sheet in the designer. Print a sample at the correct scale and test it before a full batch.</p></div><figure>${shot('designer','Blank class-test sheet in CRATOR’s designer')}<figcaption>Designer: a blank 50-question template, with no student details.</figcaption></figure></article><article><div class="workflow-text"><p class="eyebrow">02 · Scan and review</p><h2>Look at the doubtful marks</h2><p>Scan completed sheets into a folder. CRATOR reads them and flags issues. Review flagged sheets and check important results; poor scans may need much more review. The original and correction controls appear together.</p></div><figure>${shot('review','A multiple-mark warning beside a zoomed bubble field and correction controls')}<figcaption>Review: a doubtful bubble mark beside the correction controls.</figcaption></figure></article><article><div class="workflow-text"><p class="eyebrow">03 · Evaluate and share</p><h2>Apply your answer key</h2><p>Set the answer key, marks and grades. Check the resulting scores before sharing PDF reports, Excel files or checked sheets with the people authorised to receive them.</p></div><figure>${shot('evaluation','Example score summaries, a histogram and grade distribution')}<figcaption>Evaluation: example score and grade summaries.</figcaption></figure></article></div>`;
const downloadLink = unfilled.includes('DOWNLOAD_URL') ? `<p>Installer link: ${ph('DOWNLOAD_URL')}</p>` : `<p><a class="button" href="${escape(values.DOWNLOAD_URL)}">Download CRATOR for Windows</a></p>`;
bodies.download = `${head('Windows release','Download CRATOR','Install on the PC that will read the sheets.')}
<div class="prose">${downloadLink}<p>Installer SHA-256: <span class="download-code">${ph('DOWNLOAD_SHA256')}</span></p><p>Compare the downloaded file’s SHA-256 with the value above before opening it.</p><h2>System requirements</h2><table><thead><tr><th>Item</th><th>Requirement / current scope</th></tr></thead><tbody><tr><td>Platform</td><td>Windows PC, x64 release. Windows is the first planned release; Mac testing is pending.</td></tr><tr><td>Memory and disk</td><td>Minimum memory and free-disk requirements have not yet been verified. Keep space for your scans, results and backups; test the demo on the intended PC before buying.</td></tr><tr><td>Input</td><td>Clear scanned sheet images and a matching template. Test print scale and alignment on a small batch.</td></tr><tr><td>Internet</td><td>Demo: activation and every batch. Paid: activation and renewal within 30 days, or a one-year offline file. Google AI and update downloads also need internet.</td></tr></tbody></table><h2>Updates your licence covers</h2><p>CRATOR never downloads or installs an uncovered paid version by itself; it first explains what the update needs. Covered versions stay available to download. Only a manually installed uncovered version stops reading new sheets and tells you how to return to a covered version. Your licence stays valid.</p><h2>Browser download warning</h2><p>A new unsigned program may be “not commonly downloaded”. Only continue for the CRATOR file you requested from the official download link. Dialog wording varies with browser and Windows version. These are simplified illustrations.</p></div>
<ol class="windows-steps"><li class="card"><div class="dialog" aria-label="Illustration: browser download warning"><p class="dialog-label">Downloads</p><p>CRATOR installer is not commonly downloaded.</p><span class="dialog-choice">⋯</span></div><p>Open the browser’s Downloads panel and choose the file’s <strong>three-dot menu</strong>.</p></li><li class="card"><div class="dialog" aria-label="Illustration: browser file menu"><p class="dialog-label">CRATOR installer</p><span class="dialog-choice">Keep</span><span class="dialog-choice">Delete</span></div><p>Select <strong>Keep</strong>. Some browsers ask you to expand <strong>Show more</strong>.</p></li><li class="card"><div class="dialog" aria-label="Illustration: keep confirmation"><p class="dialog-label">Keep this file?</p><p>Only keep it if you trust its source.</p><span class="dialog-choice">Keep anyway</span></div><p>If a confirmation appears, check the source and choose <strong>Keep anyway</strong>.</p></li></ol>
<h2>Windows SmartScreen</h2><ol class="windows-steps"><li class="card"><div class="dialog blue" aria-label="Illustration: SmartScreen warning"><p class="dialog-label">Windows protected your PC</p><p>Microsoft Defender SmartScreen prevented an unrecognised app from starting.</p><span class="dialog-more">More info</span></div><p>On this warning, choose <strong>More info</strong>.</p></li><li class="card"><div class="dialog blue" aria-label="Illustration: expanded SmartScreen"><p class="dialog-label">Windows protected your PC</p><p>App: CRATOR installer<br>Publisher: Unknown publisher</p><span class="dialog-choice">Run anyway</span></div><p>Check the filename matches your download, then choose <strong>Run anyway</strong>.</p></li><li class="card"><div class="dialog" aria-label="Illustration: installer"><p class="dialog-label">CRATOR setup</p><p>Choose where to install CRATOR.</p><span class="dialog-choice">Install</span></div><p>Follow the installer, open CRATOR and enter your demo or paid key.</p></li></ol><section class="section"><div class="notice"><h2>Smart App Control is different</h2><p>Until CRATOR is code-signed, Windows 11 <strong>Smart App Control</strong> may block it with no “Run anyway” option. The fix is on our side: signing and testing the program and its components. Keep your security settings on and contact us for a signed release. Signing makes Smart App Control and SmartScreen far more likely to let CRATOR run, but does not guarantee it. Smart App Control can still block signed apps, and SmartScreen reputation warnings may remain.</p></div></section>`;
bodies.demo = `${head('A trial for your school','Request a demo','Tell us who to contact. We review requests and send approved demo keys ourselves.')}
${demoStatistics}
<div class="form-shell"><form id="demo-form" autocomplete="off"><div class="form-grid"><div><label for="name">Your name</label><input id="name" name="name" autocomplete="off" maxlength="80" required></div><div><label for="school">School / institution</label><input id="school" name="school" autocomplete="off" maxlength="120" required></div><div><label for="email">Email</label><input id="email" name="email" type="email" autocomplete="off" maxlength="254" required></div><div><label for="phone">Phone</label><input id="phone" name="phone" type="tel" autocomplete="off" maxlength="40" required></div><div class="full"><label for="students">Number of students (optional)</label><input id="students" name="students" type="number" min="0" max="10000000" step="1" inputmode="numeric"></div><div class="full"><label for="message">Message (optional)</label><textarea id="message" name="message" maxlength="1000" aria-describedby="message-hint"></textarea><p id="message-hint" class="hint">Tell us about your sheet layout. Do not include student details or licence keys.</p></div><div class="trap" aria-hidden="true"><label for="website">Leave this empty</label><input id="website" name="website" tabindex="-1" autocomplete="off"></div></div><p>We use these details to answer this request. <a href="/privacy/">Read the privacy policy.</a></p><button type="submit">Send demo request</button></form><div class="status" data-status role="status" aria-live="polite" aria-atomic="true"></div><noscript><p>This form needs JavaScript. Use <a href="/contact/">our contact details</a> to request a demo.</p></noscript></div>`;
bodies.activate = `${head('For a PC without internet','Activate offline','Open this page from the QR code shown on the PC you want to activate.')}
<div class="form-shell"><p>We send your paid key, hashed PC identifiers, installation ID, app version and activation request code to the licensing service. It prepares a signed file for the original PC, normally valid for one year. No student data is sent. <a href="/privacy/">Read the privacy policy.</a></p><form id="activation-form" autocomplete="off" hidden><div class="notice"><p>Key ending in <strong data-key-ending></strong>. This counts as one PC on your paid licence. Only press the button if this is the PC you intend to activate.</p></div><div class="actions"><button type="submit">Create my licence file</button></div></form><div class="status" data-status role="status" aria-live="polite" aria-atomic="true"></div><p data-download></p><div data-load-steps hidden><h2>Load the file in CRATOR</h2><ol class="checklist"><li>Save <strong>CRATOR.licence</strong> on this device. On a phone, use your Downloads folder.</li><li>Copy the file to a pen drive and transfer it to the original PC.</li><li>Open <strong>CRATOR → Settings → Licence → Load a licence file</strong>.</li><li>Select the file. CRATOR checks its signature and whether it belongs to this PC.</li><li>Keep the expiry date and arrange a new file before it ends.</li></ol></div><noscript><p>Offline activation needs JavaScript. Contact <a href="/contact/">support</a> for help.</p></noscript></div>`;
bodies.about = `${head('Made for the school office','About CRATOR','CRATOR helps staff turn paper answer sheets into reviewed results.')}<div class="prose"><p>Design a sheet or use an existing layout, scan it, review doubtful readings and evaluate with your answer key. Reading and results live on your PC. Optional Google AI is a separate handwriting choice.</p><h2>The supplier</h2><p>Business / trade name: ${ph('BUSINESS_NAME')}<br>Owner: ${ph('OWNER_NAME')}<br>Postal address: ${ph('POSTAL_ADDRESS')}<br>Website: ${ph('WEBSITE_DOMAIN')}</p><p>Support: ${ph('SUPPORT_EMAIL')}<br>Phone / WhatsApp: ${ph('PHONE_WHATSAPP')}</p><p><a href="/contact/">Support and grievance contacts</a> · <a href="/demo/">Request a demo</a></p></div>`;
bodies.pricing = `${head('A licence for your institution','Contact us for prices','Tell us how many PCs you use and what kinds of sheets you read.')}<div class="prose"><div class="card"><h2>Ask for a quote</h2><p>Email: ${ph('SUPPORT_EMAIL')}<br>Phone / WhatsApp: ${ph('PHONE_WHATSAPP')}<br>Hours: ${ph('SUPPORT_HOURS')}</p><a class="button" href="/contact/">Contact details</a></div><h2>Try before you buy</h2><p>Request the 10,000-scan / seven-day demo. A paid licence normally covers one PC; offline licence files and multiple-PC orders can be discussed in your quote. The order states the licence term and update coverage.</p><p><a href="/demo/">Request a demo</a> · <a href="/terms/">Licence terms</a> · <a href="/refund/">Refund policy</a></p></div>`;
bodies['404'] = `${head('A missing page','That page has moved or is missing.','Your sheets and results are still on your PC. Let’s get you back to the website.')}<div class="actions"><a class="button" href="/">Go to Home</a><a class="button secondary" href="/contact/">Contact us</a></div>`;
const markdown = new Marked({gfm: true, renderer: {html({text}) {return escape(text);}}});
for (const [route, filename] of [['privacy','privacy'],['terms','terms'],['refund','refund'],['contact','contact']]) {
  const source = await readFile(path.join(root, '../legal', `${filename}.md`), 'utf8');
  const match = source.match(/^---\n([\s\S]*?)\n---\n([\s\S]*)$/);
  if (!match) throw new Error(`Missing front matter: ${filename}`);
  const metadata = Object.fromEntries(match[1].split('\n').map(line => {const at = line.indexOf(':'); return [line.slice(0,at), line.slice(at+1).trim()];}));
  for (const key of ['title','version','effective','review']) if (!metadata[key]) throw new Error(`Missing ${key}: ${filename}`);
  bodies[route] = `${head('Your agreement and information',escape(metadata.title))}<article class="prose"><p class="metadata">Version ${escape(metadata.version)} · Effective ${escape(metadata.effective)}${!production ? ' · Draft: lawyer review pending' : ''}</p>${substitute(markdown.parse(match[2]))}</article>`;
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
      files.push(`<p><a href="/${escape(relative)}" download>Download ${escape(filename)}</a></p>`);
    } else {
      let text;
      try {
        text = new TextDecoder('utf-8', {fatal: true}).decode(bytes);
      } catch {
        text = new TextDecoder('windows-1252').decode(bytes);
      }
      files.push(`<details><summary>${escape(filename)}</summary><pre class="notice-text">${escape(text)}</pre></details>`);
    }
  }
  noticeSections.push(`<section id="${escape(component.id)}"><h2>${escape(component.name)} ${escape(component.version)}</h2>
    <p>${escape(component.licence)}</p>${files.join('\n')}</section>`);
}
bodies['open-source'] = `${head('The components we distribute', 'Open-source licences')}
  <p>These terms apply to the named components. CRATOR's own code has separate terms.</p>
  <ul>${noticeIndex.components.map(component => `<li><a href="#${escape(component.id)}">${escape(component.name)} ${escape(component.version)}</a></li>`).join('')}</ul>
  ${noticeSections.join('\n')}`;
for (const [route, title] of routes) {
  const target = route === '404' ? path.join(dist, '404.html') : path.join(dist, route, 'index.html');
  await mkdir(path.dirname(target), {recursive:true});
  await writeFile(target, layout(route,title,bodies[route],['demo','activate'].includes(route)));
}
// Keep repository sample filenames out of the public notes as well as the page.
const speedNotes = (await readFile(path.join(root, 'SPEED.md'), 'utf8'))
  .replaceAll(speed.sample, '<repository bubble-sheet image>')
  .replaceAll(speed.template, '<matching repository template>');
await writeFile(path.join(dist, 'speed-notes.txt'), speedNotes);
const csp = `default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; font-src 'self'; connect-src 'self'${apiOrigin ? ` ${apiOrigin}` : ''}; base-uri 'none'; form-action 'none'; frame-ancestors 'none'; object-src 'none'; worker-src 'none'`;
await writeFile(path.join(dist, '_headers'), `/*\n  Content-Security-Policy: ${csp}\n  Strict-Transport-Security: max-age=31536000; includeSubDomains\n  X-Content-Type-Options: nosniff\n  Referrer-Policy: no-referrer\n  Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), usb=()\n  X-Frame-Options: DENY\n/assets/*\n  Cache-Control: public, max-age=31536000, immutable\n`);
await writeFile(path.join(dist, '_redirects'), '/request-demo /demo/ 301\n');
const weights = [];
for (const [route] of routes) {
  const file = route === '404' ? '404.html' : path.join(route,'index.html');
  const html = await readFile(path.join(dist,file), 'utf8');
  const resources = new Set([...html.matchAll(/(?:src|href)="(\/assets\/[^" ]+)"/g)].map(m=>m[1]));
  const responsive = [...html.matchAll(/srcset="([^"]+)"/g)].map(m=>m[1].split(',').map(x=>x.trim().split(' ')[0]));
  const sizeOf = async uri => (await readFile(path.join(dist,uri.slice(1)))).length;
  let max = Buffer.byteLength(html), mobile = max;
  for (const uri of resources) {const n = await sizeOf(uri); max += n; mobile += n;}
  for (const variants of responsive) {const high=await sizeOf(variants.at(-1)), low=await sizeOf(variants[0]); mobile += low-high;}
  weights.push({page: route || 'home', htmlBytes:Buffer.byteLength(html), maxInitialBytes:max, mobileInitialBytes:mobile});
}
await writeFile(path.join(dist, 'page-weights.json'), JSON.stringify(weights,null,2)+'\n');
await checkLinks(dist);
console.log(`Built ${routes.length} pages. ${production ? 'Production configuration validated.' : `Preview: ${unfilled.length} unfilled settings highlighted.`}`);
