import {readFileSync} from 'node:fs';
import {icon} from './icons.mjs';
import {filmSlot} from './film.mjs';

const json = file => JSON.parse(readFileSync(new URL(file, import.meta.url), 'utf8'));
// What the drawer's Auto-detect found on the hero sheet (make_autodetect.py) and the bubble test (measure_accuracy.py).
const detect = json('./autodetect.json');
const sheet = json('./hero-sheet.json');
const klass = json('./class.json');
const videos = json('../assets/video/videos.json');

// The designer clips, in the order they build one sheet (record_videos.py designer).
export const parts = [
  {clip: 'designer-roll', title: 'Roll number', icon: 'IdentificationCard'},
  {clip: 'designer-sets', title: 'Set', icon: 'ListChecks'},
  {clip: 'designer-codes', title: 'Barcode and QR code', icon: 'QrCode'},
  {clip: 'designer-bubbles', title: 'Answer bubbles', icon: 'Exam'},
  {clip: 'designer-handwriting', title: 'Handwriting boxes', icon: 'PencilSimple'},
];

const faqs = prices => [
  ["What's in the free demo?", 'The full CRATOR: design sheets, read scans, check flags, grade and get reports. 10,000 scans or 7 days, whichever comes first. Everything it makes is yours to keep, with a small CRATOR DEMO mark.'],
  ['Do I need an OMR machine?', 'No. Any printer and scanner will do. Print the sheets on plain paper.'],
  ['What scanner do I need?', 'Any scanner that saves clear images (JPG, PNG, TIFF, BMP or WebP). Keep the four corner marks in the scan.'],
  ['Does it need the internet?', 'Only the demo does. Once you buy CRATOR, you activate it once and it never needs the internet again. Extras like Google AI and update downloads go online only when you choose them.'],
  ['Can it read handwriting?', "Yes. It reads handwritten numbers in boxes, right on your PC, and asks you about any box it isn't sure of. For tricky handwriting, you can switch on Google's AI with your own key."],
  ["Are my students' sheets uploaded?", 'No. Everything stays on your computer. Only if you switch on Google AI do the boxes you pick go to Google.'],
  ['What does it cost?', `₹${prices.PRICE_INR}, one time, including GST ($${prices.PRICE_USD} outside India). One licence for one PC, yours for life. No subscription. It includes 1 year of updates. After that, keep using your version forever, or renew updates if you like.`],
  ['Can I move it to a new PC?', 'Yes. On the old PC, choose Move this licence to another PC (it needs the internet for a minute). Then activate it on the new PC. You can move it twice a year. If the old PC has died, contact us.'],
  ["What if it's not right for us?", 'Ask for a refund within 48 hours of buying. Keep the PC connected to the internet so we can remove the licence from it.'],
  ['Does it run on Mac?', 'Yes. CRATOR runs on Windows 10 and 11 and on Macs with Apple silicon (M1 or newer) and macOS 14 Sonoma or newer. One licence is for one computer, Windows or Mac.'],
];

const indian = number => Number(number).toLocaleString('en-IN');
const fixed = (number, digits = 1) => Number(number).toFixed(digits).replace(/\.0+$/, '');

function windowBar(title, assets) {
  return `<div class="window-bar" aria-hidden="true"><img src="${assets['logo.webp']}" alt="" width="16" height="16">
    <span class="window-title">${title}</span><span class="window-controls">${icon('Minus')}${icon('Square')}${icon('X')}</span>
  </div>`;
}

// Phones get the smaller encode (record_videos.py, "-m"); everything else the full one.
const PHONE = '(max-width: 760px)';
const sources = (assets, name) => [
  ...(videos[`${name}-m`] ? [[`${name}-m`, PHONE]] : []), [name, ''],
].flatMap(([file, media]) => [['webm', 'video/webm'], ['mp4', 'video/mp4']].map(([ext, type]) =>
  `<source${media ? ` media="${media}"` : ''} src="${assets[`video/${file}.${ext}`]}" type="${type}">`)).join('');

// A handwritten "click me!" with an arrow drawn towards the control it points at (decorative; the controls have
// their own labels). `left`: the arrow points left at a button; `down`: it curves down to the right.
const ARROWS = {
  left: {box: '0 0 96 56', line: 'M90 40 C 70 54, 36 50, 12 24', head: 'M12 24 L 25 22 M12 24 L 16 37'},
  down: {box: '0 0 72 72', line: 'M6 10 C 38 6, 62 24, 60 62', head: 'M60 62 L 51 52 M60 62 L 67 51'},
};
const clickMe = (direction, attributes = '') => {
  const arrow = ARROWS[direction];
  return `<span class="click-me click-me-${direction}" aria-hidden="true" ${attributes}>
    <svg class="click-me-arrow" viewBox="${arrow.box}" focusable="false"><path class="click-me-line" d="${arrow.line}"
      pathLength="1"/><path class="click-me-head" d="${arrow.head}" pathLength="1"/></svg>
    <span class="click-me-text">click me!</span></span>`;
};

const playButton = () => `<button class="play-toggle" type="button" data-toggle aria-label="Play the video" hidden>${icon('Pause', 'when-playing')}${icon('Play', 'when-paused')}</button>`;

function clip(assets, name, label, extra = '') {
  const {width, height} = videos[name];
  const poster = assets[`video/${name}-poster.webp`];
  return `<video class="clip" ${extra} muted playsinline preload="none" width="${width}" height="${height}"
    poster="${poster}" data-poster="${poster}" aria-label="${label}" data-clip="${name}">
    ${sources(assets, name)}
  </video><img class="clip-poster" data-clip-poster src="${poster}" width="${width}" height="${height}" alt="" aria-hidden="true">${playButton()}`;
}

function readTile(shot, name, title, text, alt) {
  return `<article class="read-tile reveal">
    <figure>${shot('read-' + name, alt, false, 'tile')}</figure>
    <div><h3>${title}</h3><p>${text}</p></div>
  </article>`;
}

// ---------- Auto-detect: the fields the app found, drawn over the same sheet ----------

const DETECT_ORDER = ['barcode', 'icr', 'id', 'choice', 'mcq'];
function detectItems() {
  const label = item => ({
    barcode: () => ['Barcode', `reads ${item.value}`, 'Barcode'],
    icr: () => ['Handwriting boxes', `${item.boxes} digit boxes`, 'PencilSimple'],
    id: () => ['Roll number grid', `${item.cols} digits, 0 to 9`, 'IdentificationCard'],
    choice: () => ['Set', `${item.values[0]} to ${item.values.at(-1)}`, 'ListChecks'],
    mcq: () => [`Questions ${item.start} to ${item.start + item.rows - 1}`, `${item.cols} options each`, 'Exam'],
  })[item.kind]();
  return detect.items.slice().sort((a, b) => DETECT_ORDER.indexOf(a.kind) - DETECT_ORDER.indexOf(b.kind)
    || a.rect[0] - b.rect[0]).map(item => ({...item, label: label(item)}));
}

function detectWidget(shot, assets) {
  const items = detectItems();
  const [w, h] = detect.image;
  const font = 82;
  const shapes = items.map((item, i) => {
    const [x, y, rw, rh] = item.rect;
    const text = item.kind === 'mcq' ? `Q${item.start}-${item.start + item.rows - 1}` : item.kind === 'icr' ? 'Handwriting' : item.kind === 'id' ? 'Roll number' : item.label[0];
    const tagW = Math.round(text.length * font * 0.56 + 40);
    // The roll grid's label sits beside it in the blank space, clear of the handwriting and answer labels.
    // The barcode label sits to its left, clear of the printed number.
    const tall = font + 16;
    const [tagX, tagY] = item.kind === 'barcode' ? [x - tagW - 14, y + (rh - tall) / 2]
      : item.kind === 'id' ? [x + rw + 18, y + rh * 0.72] : [Math.min(x, w - tagW - 4), Math.max(4, y - tall - 2)];
    return `<g class="found ${item.kind}" data-found="${i}" data-found-y="${y}">
      <rect class="found-box" x="${x}" y="${y}" width="${rw}" height="${rh}" rx="10" pathLength="100"/>
      <g class="found-tag"><rect x="${tagX}" y="${tagY}" width="${tagW}" height="${font + 16}" rx="${(font + 16) / 2}"/>
      <text x="${tagX + 20}" y="${tagY + font * 0.92}" font-size="${font}">${text}</text></g></g>`;
  }).join('');
  const list = items.map((item, i) => `<li><button type="button" data-found-item="${i}" aria-pressed="false" disabled>${icon(item.label[2])}<span><strong>${item.label[0]}</strong>
    <small>${item.label[1]}</small></span>${icon('Check', 'tick')}</button></li>`).join('');
  const bubbles = items.filter(i => !['barcode', 'icr'].includes(i.kind)).length;
  const zones = items.length - bubbles;
  return `<div class="detect" data-detect>
    <div class="detect-copy">
      <h2>Already have a sheet? CRATOR finds the fields.</h2>
      <p class="section-lead">Scan one copy, even a filled one. Press Find the fields. Check them, name them, save. Done.</p>
      <div class="detect-actions">
        <button class="button" type="button" data-detect-run>${icon('MagicWand')}<span>Find the fields</span></button>
        <button class="button secondary" type="button" data-detect-reset hidden>${icon('ArrowCounterClockwise')}Reset</button>
        ${clickMe('left', 'data-click-me hidden')}
      </div>
      <ol class="detect-list" data-detect-list aria-live="polite">${list}</ol>
      <p class="detect-meta" data-detect-meta role="status">Found ${bubbles} bubble blocks and ${zones} boxes in ${fixed(detect.stats.ms / 1000)} seconds.</p>
      <p class="detect-hint" data-detect-hint hidden>Tap a field to see it on the sheet.</p>
    </div>
    <div class="detect-stage">
      <div class="window">
        ${windowBar('CRATOR · Draw on a scanned template', assets)}
        <div class="detect-view" data-detect-view>
          <div class="detect-sheet">
            ${shot('hero-sheet', 'The unit test sheet, ready for Auto-detect', false, 'half')}
            <svg class="detect-overlay" viewBox="0 0 ${w} ${h}" aria-hidden="true" data-detect-height="${h}">${shapes}
              <defs><linearGradient id="detect-fade" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0" stop-color="#0d7480" stop-opacity="0"/><stop offset="1" stop-color="#0d7480" stop-opacity="0.28"/>
              </linearGradient></defs>
              <g class="detect-scan" data-detect-scan>
                <rect x="0" y="${-Math.round(h * 0.18)}" width="${w}" height="${Math.round(h * 0.18)}" fill="url(#detect-fade)"/>
                <line x1="0" x2="${w}" y1="0" y2="0"/>
              </g></svg>
          </div>
        </div>
      </div>
    </div>
  </div>`;
}

// ---------- Student analysis: the class table and one dialog per student, from CRATOR's evaluation ----------

const VERDICT = {correct: 'Correct', wrong: 'Wrong', blank: 'Blank', multi: 'Multiple marks', partial: 'Partly right'};

function analysisTemplate(row, shot, assets) {
  const counts = row.answers.reduce((acc, [, , , v]) => ({...acc, [v]: (acc[v] || 0) + 1}), {});
  const sections = Object.entries(row.sections).map(([name, body]) => {
    const average = klass.sections.find(s => s.name === name);
    return `<li><span class="sec-name">${name}</span>
      <span class="sec-bar"><i data-to="${body.marks / body.max}"></i><b data-at="${average.mean / average.max}"></b></span>
      <span class="sec-marks mono">${fixed(body.marks)}/${body.max}</span>
      <small>${body.correct} right · ${body.wrong} wrong · ${body.blank} blank</small></li>`;
  }).join('');
  const cells = row.answers.map(([q, r, k, v]) => `<li class="verdict ${v}" title="Question ${q}: marked ${r || 'nothing'},
    key ${k}. ${VERDICT[v] || v}"><span class="verdict-q mono">${q}</span><span class="verdict-r">${r || '·'}</span></li>`)
    .join('');
  const image = (record, alt) => `<img src="${assets[record.file]}" width="${record.width}" height="${record.height}"
    alt="${alt}" loading="lazy" decoding="async">`;
  return `<template data-student="${row.roll}">
    <header class="dialog-head">
      <div><h3 class="mono">${row.roll}</h3><p>Set ${row.set} · rank ${row.rank} of ${klass.students} · ${klass.exam},
        ${klass.group}</p></div>
      <button class="icon-button" type="button" data-close aria-label="Close">${icon('X')}</button>
    </header>
    <div class="tab-hints" aria-hidden="true"><span class="tab-hint tab-hint-sheet" data-tab-hint="sheet">click me!</span>
      <span class="tab-hint tab-hint-report" data-tab-hint="report">click me!</span></div>
    <div class="segmented" role="tablist" aria-label="Show">
      <button type="button" role="tab" aria-selected="true" data-view="answers">${icon('ListChecks')}Answers</button>
      <button type="button" role="tab" aria-selected="false" data-view="sheet">${icon('Exam')}Checked sheet</button>
      <button type="button" role="tab" aria-selected="false" data-view="report">${icon('FilePdf')}Report card</button>
      <span class="segmented-thumb" aria-hidden="true"></span>
    </div>
    <div class="dialog-body">
      <section class="view" data-panel="answers">
        <div class="kpis">
          <div class="kpi accent"><span>Total</span><strong class="mono" data-count-to="${row.total}">${fixed(row.total)}</strong>
            <small>of ${row.max} · ${fixed(row.percent)}%</small></div>
          <div class="kpi"><span>Grade</span><strong>${row.grade}</strong><small>class average ${klass.meanPercent}%</small></div>
          <div class="kpi"><span>Percentile</span><strong class="mono" data-count-to="${row.percentile}"
            data-decimals="2">${fixed(row.percentile, 2)}</strong><small>share at or below</small></div>
          <div class="kpi"><span>Answers</span><strong class="mono">${counts.correct || 0} ${icon('Check')}</strong>
            <small>${counts.wrong || 0} wrong · ${counts.blank || 0} blank</small></div>
        </div>
        <h4>Sections <small><i class="key-you"></i>This student <i class="key-class"></i>Class average</small></h4>
        <ul class="sections">${sections}</ul>
        <h4>Every answer</h4>
        <ol class="verdict-grid">${cells}</ol>
      </section>
      <section class="view" data-panel="sheet" hidden>
        <p class="view-note">${icon('Info')}The student’s own scan, marked by CRATOR: green for the right answer, red for a
          wrong mark.</p>
        <div class="paper">${image(row.checked, `Checked sheet of ${row.roll}`)}</div>
      </section>
      <section class="view" data-panel="report" hidden>
        <p class="view-note">${icon('Info')}One page per student in the report cards PDF.</p>
        <div class="paper">${image(row.report, `Report card of ${row.roll}`)}</div>
      </section>
    </div>
  </template>`;
}

function analysisSection(shot, assets) {
  const shown = klass.rows.filter(row => row.answers);
  const rows = shown.map((row, index) => `<tr${row.roll === sheet.roll ? ' class="current"' : ''}>
    <td class="num strong">${row.rank}</td><td class="mono">${row.roll}</td><td class="wide-only">${row.set}</td>
    <td class="num strong">${fixed(row.total)}<span class="muted"> / ${row.max}</span></td>
    <td class="num wide-only">${fixed(row.percent)}</td><td class="num wide-only">${fixed(row.percentile, 2)}</td><td class="wide-only">${row.grade}</td>
    <td class="act"><button class="analysis-button${index === 0 ? ' analysis-invite' : ''}" type="button" data-open="${row.roll}">${icon('ChartBar')}Analysis</button></td>
  </tr>`).join('');
  const kpi = (label, value, note) => `<div class="kpi"><span>${label}</span><strong class="mono">${value}</strong><small>${note}</small></div>`;
  return `<section class="section analysis" id="results">
  <div class="wrap">
    <div class="section-head reveal">
      <h2>Every student gets a report.</h2>
      <p>Marks, ranks and grades for the whole class. Tap Analysis next to any student.</p>
    </div>
    <div class="window reveal">
      ${windowBar(`CRATOR · Evaluate · ${klass.group}`, assets)}
      <div class="results-app">
        <div class="kpis">
          ${kpi('Students graded', klass.students, `${klass.exam}`)}
          ${kpi('Average', `${klass.mean}`, `${klass.meanPercent}% of ${klass.maxMarks}`)}
          ${kpi('Median', fixed(klass.median), `of ${klass.maxMarks}`)}
          ${kpi('Highest', fixed(klass.highest), `of ${klass.maxMarks}`)}
          ${kpi('Reliability', klass.reliability.toFixed(2), 'consistent test')}
        </div>
        <p class="analysis-hint" data-analysis-hint><span class="sr-only">Press Analysis to see a student’s report.</span>${clickMe('down')}</p>
        <div class="table-wrap">
          <table class="class-table">
            <caption class="sr-only">${klass.group}: top ${shown.length} of ${klass.students} students</caption>
            <thead><tr><th class="num">Rank</th><th>Roll</th><th class="wide-only">Set</th><th class="num">Total</th>
              <th class="num wide-only">%</th><th class="num wide-only">Percentile</th><th class="wide-only">Grade</th><th><span class="sr-only">Analysis</span></th></tr></thead>
            <tbody>${rows}</tbody>
          </table>
        </div>
        <p class="table-foot">Top ${shown.length} of ${klass.students}. Made-up roll numbers.</p>
      </div>
    </div>
    <ul class="output-list reveal">
      <li><span class="icon-tile">${icon('FileXls')}</span><div><strong>Marks in Excel</strong>
        <span>Every answer, score and rank. Sort it, share it.</span></div></li>
      <li><span class="icon-tile">${icon('FilePdf')}</span><div><strong>Class report in PDF</strong>
        <span>Averages, score bands and the hardest questions.</span></div></li>
      <li><span class="icon-tile">${icon('Student')}</span><div><strong>A report card for each student</strong>
        <span>One page each, with marks, rank and every answer.</span></div></li>
      <li><span class="icon-tile">${icon('Images')}</span><div><strong>Checked sheets</strong>
        <span>Each student's own scan, marked right and wrong.</span></div></li>
    </ul>
    ${shown.map(row => analysisTemplate(row, shot, assets)).join('')}
    <dialog class="analysis-dialog" data-analysis aria-label="Student analysis"><div class="dialog-card" data-dialog-card></div>
    </dialog>
  </div>
</section>`;
}

export function homePage({shot, assets, rates, measured, prices, filmReady, checkoutOpen}) {
  const tiles = [
    readTile(shot, 'marks', 'Filled bubbles', 'Answers, roll numbers and sets.', 'Filled and erased answer bubbles on a synthetic sheet'),
    readTile(shot, 'barcode', 'Barcodes', 'Matches every sheet to the right student.', 'The barcode and sheet number on a synthetic sheet'),
    readTile(shot, 'qr', 'QR codes', 'Exam and student details, read in a blink.', 'The QR code on CRATOR’s synthetic Science exam sheet'),
    readTile(shot, 'roll', 'Handwritten numbers', 'Roll numbers, phone numbers and dates, written in boxes.', 'Eight handwritten roll-number digits in boxes'),
    readTile(shot, 'handwriting', 'Handwriting', "Names and words, with Google's AI if you turn it on.", 'Student 001 written in the name field of a synthetic demo sheet'),
  ].join('');
  const image = shot('hero-sheet', 'A synthetic answer sheet with filled bubbles, a barcode, roll number and set', true, 'film');
  const tabs = parts.map((p, i) => `<button type="button" role="tab" class="part" id="part-${p.clip}"
      aria-selected="${i === 0}" tabindex="${i === 0 ? 0 : -1}" aria-controls="designer-player" data-clip-name="${p.clip}"
      data-webm="${assets[`video/${p.clip}.webm`]}" data-mp4="${assets[`video/${p.clip}.mp4`]}"
      data-phone-webm="${assets[`video/${p.clip}-m.webm`]}" data-phone-mp4="${assets[`video/${p.clip}-m.mp4`]}"
      data-poster="${assets[`video/${p.clip}-poster.webp`]}">${icon(p.icon)}
      <span>${p.title}</span><i class="part-bar" aria-hidden="true"></i></button>`).join('');

  return `
<section class="hero">
  <div class="wrap hero-head">
    <h1>Scan over ${indian(rates.minute)} sheets in just a minute. <span class="hero-kicker">Your work 11X faster.</span></h1>
    <div class="hero-side">
      <p class="lead">Scan your answer sheets. CRATOR checks them on your own computer and shows you anything that needs a second look.</p>
      <div class="actions">
        <a data-sales-cta class="button" href="/download/#free-demo">Download the free demo ${icon('ArrowRight', 'icon-go')}</a>
      </div>
    </div>
  </div>
  <div class="wrap">${filmSlot({ready: filmReady, assets, image})}</div>
</section>

<div class="home-index-slot"><nav class="home-index" aria-label="Home sections"><div class="wrap">
  ${[['accuracy','What it reads'],['your-sheet','Your own sheet'],['design','Design a sheet'],['results','Results'],['speed','Speed'],['your-data','Your data'],['faq','FAQ']].map(([id,label]) => `<a href="#${id}"><i aria-hidden="true"></i><span>${label}</span></a>`).join('<b aria-hidden="true">·</b>')}
</div></nav></div>

<section class="section ai" id="accuracy">
  <div class="wrap">
    <div class="section-head reveal">
      <h2>Reads everything on the sheet.</h2>
      <p>Bubbles, barcodes, QR codes and handwritten numbers, all on your PC.</p>
    </div>
    <div class="reads">${tiles}</div>
  </div>
</section>

<section class="section" id="your-sheet">
  <div class="wrap">${detectWidget(shot, assets)}</div>
</section>

<section class="section design" id="design">
  <div class="wrap">
    <div class="section-head center reveal">
      <h2>Or make your own sheet in minutes.</h2>
      <p>Pick what you need. Print it on plain paper. CRATOR already knows how to read it.</p>
    </div>
    <div class="parts reveal" role="tablist" aria-label="Parts of a sheet">${tabs}</div>
    <div class="window design-window reveal" id="designer-player" role="tabpanel" aria-labelledby="part-${parts[0].clip}"
      data-designer>
      ${windowBar('CRATOR · Sheet designer', assets)}
      <div class="screen">${clip(assets, parts[0].clip, 'Adding a part to a sheet in the CRATOR sheet designer')}</div>
    </div>
    <p class="design-note">${icon('Printer')}Prints on plain A4 from any printer.</p>
  </div>
</section>

${analysisSection(shot, assets)}

<section class="section band" id="speed">
  <div class="wrap speed">
    <div class="section-head">
      <h2>Fast. Really fast.</h2>
    </div>
    <div class="speed-figures">
      <div class="figure primary reveal"><strong data-count-to="${rates.minute}">${indian(rates.minute)}</strong>
        <span>sheets a minute</span></div>
      <div class="figure reveal"><strong data-count-to="${rates.hour}">${indian(rates.hour)}</strong>
        <span>sheets an hour</span></div>
    </div>
    <p class="speed-note">A faster PC can go even faster. <a href="/speed-notes.txt" data-speed-open aria-haspopup="dialog" aria-controls="timed-pc">See the PC we timed it on</a></p>
  </div>
</section>

<section class="section" id="your-data"><div class="wrap privacy">
  <h2 class="reveal">Your data is completely yours.</h2>
  <ul class="privacy-points"><li class="reveal">${icon('Desktop')}<strong>Stays on your computer</strong>
    <span>Scans, answers, marks and results never leave your PC.</span></li>
  <li class="reveal">${icon('Lock')}<strong>Google AI only if you want it</strong>
    <span>Turn it on with your own key. Only the boxes you pick go to Google.</span></li></ul>
  <a class="text-link" href="/privacy/">Read the privacy policy</a>
</div></section>

<section class="section" id="faq">
  <div class="wrap faq">
    <div class="section-head">
      <h2>FAQ</h2>
      <p>Something else? <a href="/contact/">Talk to us</a>.</p>
    </div>
    <div class="faq-list">${faqs(prices).map(([q, a]) => `<details class="faq-item"><summary>${q}${icon('Plus')}</summary>
      <p>${a}</p></details>`).join('')}</div>
  </div>
</section>

<section class="section">
  <div class="wrap">
    <div class="closing reveal">
      <div>
        <h2>Try it on your own sheets.</h2>
        <p>Print a few, scan them, and see your results in minutes.</p>${checkoutOpen ? '\n        <div class="actions"><a data-sales-cta class="button secondary" href="/buy/">Buy CRATOR</a></div>' : ''}
        <a data-sales-cta class="button" href="/download/#free-demo">Download the free demo ${icon('ArrowRight', 'icon-go')}</a>
        <p class="fine">10,000 scans or 7 days, whichever comes first. One free demo per PC. The demo needs the internet.</p>
      </div>
      <div class="closing-sheet" aria-hidden="true">${shot('hero-sheet', '', false, 'closing')}</div>
    </div>
  </div>
</section>
<dialog class="speed-dialog" id="timed-pc" aria-labelledby="timed-pc-title">
  <header class="dialog-head"><h2 id="timed-pc-title">The PC we timed it on</h2>
    <button class="icon-button" type="button" data-speed-close aria-label="Close PC details">${icon('X')}</button></header>
  <div class="speed-dialog-body">
    <dl>
      <div><dt>CPU</dt><dd>${measured.cpu.Name} (${measured.cpu.NumberOfCores} cores / ${measured.cpu.NumberOfLogicalProcessors} threads)</dd></div>
      <div><dt>RAM</dt><dd>${measured.memoryGB} GB</dd></div>
      <div><dt>Windows</dt><dd>${measured.os.Caption}, build ${measured.os.BuildNumber}</dd></div>
      <div><dt>Sheet</dt><dd>${measured.sheetLine}</dd></div>
      <div><dt>Batch</dt><dd>${indian(measured.sheets)} synthetic sheets</dd></div>
      <div><dt>Workers</dt><dd>${measured.workers} (Maximum); ${measured.rounds[0].workers.processes} processes × ${measured.rounds[0].workers.threadsPerProcess} threads</dd></div>
      <div><dt>Timing</dt><dd>${measured.timingLine}</dd></div>
      <div><dt>Date</dt><dd>${new Date(measured.date + 'T00:00:00Z').toLocaleDateString('en-GB', {day:'numeric', month:'long', year:'numeric', timeZone:'UTC'})}</dd></div>
    </dl>
    <a class="text-link" href="/speed-notes.txt">Read the full timing notes ${icon('ArrowRight')}</a>
  </div>
</dialog>`;
}
