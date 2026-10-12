import {readFileSync} from 'node:fs';
import {icon} from './icons.mjs';
import {heroStage, klass, sheet} from './hero.mjs';

const json = file => JSON.parse(readFileSync(new URL(file, import.meta.url), 'utf8'));
// What the drawer's Auto-detect found on the hero sheet (make_autodetect.py) and the bubble test (measure_accuracy.py).
const detect = json('./autodetect.json');
const accuracy = json('../accuracy.json');
const videos = json('../assets/video/videos.json');

// The workflow video's chapters: where each starts, in seconds (checked against the recording).
export const chapters = [
  {at: 0, title: 'Choose the sheet', text: 'Pick a ready-made template, or one you designed.'},
  {at: 8, title: 'Read 300 scans', text: 'Point to the scans folder and start. 296 read clean, 4 flagged.'},
  {at: 26, title: 'Check what it flags', text: 'See the bubbles up close, keep the right answer, mark it checked.'},
  {at: 41, title: 'Grade the batch', text: 'The answer key goes in once. Marks, ranks and charts follow.'},
];

// The designer clips, in the order they build one sheet (record_videos.py designer).
export const parts = [
  {clip: 'designer-roll', title: 'Roll number', icon: 'IdentificationCard'},
  {clip: 'designer-sets', title: 'Set', icon: 'ListChecks'},
  {clip: 'designer-codes', title: 'Barcode and QR code', icon: 'QrCode'},
  {clip: 'designer-bubbles', title: 'Answer bubbles', icon: 'Exam'},
  {clip: 'designer-handwriting', title: 'Handwriting boxes', icon: 'PencilSimple'},
];

const faqs = [
  ['Do I need an OMR machine?',
    'No dedicated OMR machine is needed. Use a matching CRATOR template, plain paper and clear scanned images. ' +
    'Test a small batch first.'],
  ['What scanner do I need?',
    'Use a scanner that produces clear JPG, PNG, TIFF, BMP or WebP images. Keep every corner marker visible. No ' +
    'particular scanner model is required; test your scanner and paper with the demo.'],
  ['Does it need internet?',
    'The demo needs internet at activation and each batch. Paid licences need activation and renewal within 30 ' +
    'days, or an approved offline file, normally valid for one year. Optional Google AI and update downloads ' +
    'need internet too.'],
  ['Can it read handwriting?',
    'Yes. Its own AI models read handwritten numbers in boxes on your computer, and flag any box they are unsure ' +
    'of. Check important readings. Optional Google AI can read selected handwriting areas with your own key; ' +
    'those areas and reading instructions go to Google.'],
  ['Are my students’ sheets uploaded?',
    'Normal sheet processing keeps scans and results on your computer. Optional Google AI sends selected image ' +
    'areas directly to Google. Demo usage statistics are compulsory and contain no student data. The privacy ' +
    'policy lists every connection.'],
  ['Does it run on Mac?', 'Windows is the first release. A Mac version is planned.'],
  ['What does it cost?', 'Contact us for a quote. Tell us how many PCs you use and what kinds of sheets you read. ' +
    'There is no checkout or recurring charge on this website.'],
  ['What does the demo include?',
    '10,000 scans or seven days from activation, whichever comes first. A demo on a virtual machine has 1,000 ' +
    'scans. Internet is needed at activation and each batch. Usage statistics are compulsory, with no student ' +
    'data. Start it in the app with your school name and agreement to the terms. No form and no key. One free ' +
    'demo per PC. Demo outputs carry the marks and ' +
    'restrictions described in the Terms.'],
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

function clip(assets, name, label, extra = '') {
  const {width, height} = videos[name];
  return `<video class="clip" ${extra} muted playsinline preload="none" controls width="${width}" height="${height}"
    data-poster="${assets[`video/${name}-poster.webp`]}" aria-label="${label}" data-clip="${name}">
    ${sources(assets, name)}
  </video>`;
}

function readTile(shot, name, title, text, chip, extra = '') {
  const crop = sheet.crops[name];
  const rings = crop.rings.map(([x, y, r, check]) => `<circle cx="${x}" cy="${y}" r="${(r * 1.34).toFixed(1)}"
    class="${check ? 'ring check' : 'ring'}"/>`).join('');
  const rects = crop.rects.map(([x, y, w, h]) => `<rect class="box-hit" x="${x}" y="${y}" width="${w}" height="${h}"
    rx="6"/>`).join('');
  return `<article class="read-tile ${extra} reveal">
    <figure>${shot('read-' + name, '', false, 'tile')}
      <svg viewBox="0 0 ${crop.width} ${crop.height}" aria-hidden="true">${rects}${rings}</svg>
    </figure>
    <div><h3>${title}</h3><p>${text}</p>${chip}</div>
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
  const font = 44;
  const shapes = items.map((item, i) => {
    const [x, y, rw, rh] = item.rect;
    const text = item.label[0];
    const tagW = Math.round(text.length * font * 0.56 + 40);
    // Labels sit above each field; the roll grid's goes below it (its write-in boxes are a field of their own)
    // and the barcode's to its left, clear of the printed number.
    const tall = font + 16;
    const [tagX, tagY] = item.kind === 'barcode' ? [x - tagW - 14, y + (rh - tall) / 2]
      : item.kind === 'id' ? [x, y + rh + 10] : [Math.min(x, w - tagW - 4), Math.max(4, y - tall - 2)];
    return `<g class="found ${item.kind}" data-found="${i}">
      <rect class="found-box" x="${x}" y="${y}" width="${rw}" height="${rh}" rx="10" pathLength="100"/>
      <g class="found-tag"><rect x="${tagX}" y="${tagY}" width="${tagW}" height="${font + 16}" rx="${(font + 16) / 2}"/>
      <text x="${tagX + 20}" y="${tagY + font * 0.92}" font-size="${font}">${text}</text></g></g>`;
  }).join('');
  const list = items.map((item, i) => `<li data-found-item="${i}">${icon(item.label[2])}<span><strong>${item.label[0]}</strong>
    <small>${item.label[1]}</small></span>${icon('Check', 'tick')}</li>`).join('');
  const bubbles = items.filter(i => !['barcode', 'icr'].includes(i.kind)).length;
  const zones = items.length - bubbles;
  return `<div class="detect" data-detect>
    <div class="detect-copy">
      <h2>Have an old sheet? Let it find the fields.</h2>
      <p class="section-lead">Scan any answer sheet, even a filled one, and press Auto-detect. CRATOR finds the bubble
        blocks, roll number, barcode and handwriting boxes. Check them, name them, save the template.</p>
      <div class="detect-actions">
        <button class="button" type="button" data-detect-run>${icon('MagicWand')}<span>Auto-detect this sheet</span></button>
        <button class="button secondary" type="button" data-detect-reset hidden>${icon('ArrowCounterClockwise')}Reset</button>
      </div>
      <ol class="detect-list" data-detect-list aria-live="polite">${list}</ol>
      <p class="detect-meta" data-detect-meta>${bubbles} bubble blocks and ${zones} zones, found by the real app in
        ${fixed(detect.stats.ms / 1000)} seconds on this sheet.</p>
      <button class="text-link" type="button" data-detect-watch>${icon('Play')}Watch it happen in the app</button>
    </div>
    <div class="detect-stage">
      <div class="window">
        ${windowBar('CRATOR · Draw on a scanned template', assets)}
        <div class="detect-view" data-detect-view>
          <div class="detect-sheet">
            ${shot('hero-sheet', 'The unit test sheet, ready for Auto-detect', false, 'half')}
            <svg class="detect-overlay" viewBox="0 0 ${w} ${h}" aria-hidden="true">${shapes}
              <rect class="detect-scan" x="0" y="0" width="${w}" height="${Math.round(h * 0.22)}"/></svg>
          </div>
          <div class="detect-video" hidden>${clip(assets, 'autodetect', 'Auto-detect in the CRATOR template drawer', 'loop')}</div>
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
  const rows = shown.map(row => `<tr${row.roll === sheet.roll ? ' class="current"' : ''}>
    <td class="num strong">${row.rank}</td><td class="mono">${row.roll}</td><td class="wide-only">${row.set}</td>
    <td class="num strong">${fixed(row.total)}<span class="muted"> / ${row.max}</span></td>
    <td class="num wide-only">${fixed(row.percent)}</td><td class="num wide-only">${fixed(row.percentile, 2)}</td><td class="wide-only">${row.grade}</td>
    <td class="act"><button class="analysis-button" type="button" data-open="${row.roll}">${icon('ChartBar')}Analysis</button></td>
  </tr>`).join('');
  const kpi = (label, value, note) => `<div class="kpi"><span>${label}</span><strong class="mono">${value}</strong><small>${note}</small></div>`;
  return `<section class="section analysis" id="results">
  <div class="wrap">
    <div class="section-head reveal">
      <h2>Every student gets their own analysis.</h2>
      <p>The whole class, marked, ranked and graded. Press <strong>Analysis</strong> on any student to see what the
        app shows a teacher.</p>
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
        <div class="table-wrap">
          <table class="class-table">
            <caption class="sr-only">${klass.group}: top ${shown.length} of ${klass.students} students</caption>
            <thead><tr><th class="num">Rank</th><th>Roll</th><th class="wide-only">Set</th><th class="num">Total</th>
              <th class="num wide-only">%</th><th class="num wide-only">Percentile</th><th class="wide-only">Grade</th><th><span class="sr-only">Analysis</span></th></tr></thead>
            <tbody>${rows}</tbody>
          </table>
        </div>
        <p class="table-foot">Top ${shown.length} of ${klass.students}. Made-up roll numbers; the sheets were read and graded
          by CRATOR.</p>
      </div>
    </div>
    <ul class="output-list reveal">
      <li><span class="icon-tile">${icon('FileXls')}</span><div><strong>Marks and ranks in Excel</strong>
        <span>Every answer, score and rank, ready to sort and share.</span></div></li>
      <li><span class="icon-tile">${icon('FilePdf')}</span><div><strong>Class analysis in PDF</strong>
        <span>Score bands, averages and the hardest questions at a glance.</span></div></li>
      <li><span class="icon-tile">${icon('Student')}</span><div><strong>A report card for every student</strong>
        <span>One page each, with sections, marks, rank and every answer.</span></div></li>
      <li><span class="icon-tile">${icon('Images')}</span><div><strong>Checked sheets</strong>
        <span>Each scan marked right and wrong, so students can see their own sheet.</span></div></li>
    </ul>
    ${shown.map(row => analysisTemplate(row, shot, assets)).join('')}
    <dialog class="analysis-dialog" data-analysis aria-label="Student analysis"><div class="dialog-card" data-dialog-card></div>
    </dialog>
  </div>
</section>`;
}

export function homePage({shot, assets, rates}) {
  const tiles = [
    readTile(shot, 'marks', 'Every bubble, including the doubtful ones',
      `An erased answer, a double mark or a faint mark is flagged for you to check. Here, Q${sheet.crops.checkQ}: B
      rubbed out, C kept.`, '', 'big'),
    readTile(shot, 'barcode', 'Barcodes and QR codes', 'Keep every sheet matched to the right student, exam and set.',
      `<p class="read-value">${icon('Barcode')}<span class="mono">${sheet.sheetNo}</span></p>`),
    readTile(shot, 'roll', 'Handwritten numbers in boxes', 'Roll numbers, mobile numbers and dates, read by AI on your computer.',
      `<p class="read-value">${icon('PencilSimple')}<span class="mono">${sheet.roll}</span></p>`),
  ].join('');
  const image = shot('hero-sheet', `A filled answer sheet made with CRATOR: roll number ${sheet.roll}, set ${sheet.set},
    barcode ${sheet.sheetNo} and 40 answered questions; on Q${sheet.crops.checkQ} the student rubbed out B and marked C`,
    true, 'hero');
  const chapterList = chapters.map((c, i) => `<li><button type="button" class="chapter" data-seek="${c.at}"
      data-until="${chapters[i + 1]?.at ?? videos.workflow.duration}">
      <span class="chapter-num mono">${i + 1}</span><span class="chapter-text"><strong>${c.title}</strong>
      <span>${c.text}</span></span><span class="chapter-bar" aria-hidden="true"><i></i></span></button></li>`).join('');
  const tabs = parts.map((p, i) => `<button type="button" role="tab" class="part" id="part-${p.clip}"
      aria-selected="${i === 0}" tabindex="${i === 0 ? 0 : -1}" aria-controls="designer-player" data-clip-name="${p.clip}"
      data-webm="${assets[`video/${p.clip}.webm`]}" data-mp4="${assets[`video/${p.clip}.mp4`]}"
      data-phone-webm="${assets[`video/${p.clip}-m.webm`]}" data-phone-mp4="${assets[`video/${p.clip}-m.mp4`]}"
      data-poster="${assets[`video/${p.clip}-poster.webp`]}">${icon(p.icon)}
      <span>${p.title}</span><i class="part-bar" aria-hidden="true"></i></button>`).join('');
  const exact = accuracy.answersExact + accuracy.answersFlagged;

  return `
<section class="hero">
  <div class="wrap hero-head">
    <h1>Thousands of OMR sheets, checked in minutes.</h1>
    <div class="hero-side">
      <p class="lead">Print on plain paper and scan into a folder. CRATOR reads every bubble and barcode, its AI reads
        the handwritten numbers, all on your own computer, and it asks you about anything it is unsure of.</p>
      <div class="actions">
        <a class="button" href="/download/#free-demo">Download the free demo ${icon('ArrowRight', 'icon-go')}</a>
        <a class="button secondary" href="#see-it">${icon('Play')}Watch it work</a>
      </div>
    </div>
  </div>
  <div class="wrap">${heroStage({image, rates})}</div>
</section>

<section class="section" id="see-it">
  <div class="wrap">
    <div class="section-head reveal">
      <h2>Watch a whole exam go through.</h2>
      <p>The real app at normal speed, with made-up demo data: 300 scans read, a flagged sheet checked, the batch
        graded.</p>
    </div>
    <div class="player reveal" data-player>
      <div class="window">
        ${windowBar('CRATOR', assets)}
        <div class="screen">${clip(assets, 'workflow', 'CRATOR reading and grading a batch of 300 answer sheets')}
          <button class="play-toggle" type="button" data-toggle aria-label="Pause the video" hidden>${icon('Pause', 'when-playing')}${icon('Play', 'when-paused')}</button>
        </div>
      </div>
      <ol class="chapters">${chapterList}</ol>
    </div>
  </div>
</section>

<section class="section ai" id="accuracy">
  <div class="wrap">
    <div class="section-head reveal">
      <h2>AI that knows when to ask.</h2>
      <p>Bubbles and barcodes are read with computer vision, handwriting with CRATOR’s own AI models, all on your
        computer. Anything it is not sure of is flagged for you to check instead of guessed.</p>
    </div>
    <div class="ai-figures">
      <div class="ai-figure reveal"><strong class="mono">99.4%</strong>
        <span>of 1,420 real handwritten digits read correctly.</span></div>
      <div class="ai-figure reveal"><strong class="mono">0 of 126</strong>
        <span>real handwritten mobile numbers came out wrong without a flag. 94.4% were read exactly; the rest went
          to a quick check.</span></div>
      <div class="ai-figure reveal"><strong class="mono">${indian(exact)}</strong>
        <span>answers on ${accuracy.sheets} test scans: ${indian(accuracy.answersExact)} read exactly as marked, the
          ${accuracy.answersFlagged} double marks flagged, ${accuracy.answersWrongUnflagged === 0 ? 'none' :
          indian(accuracy.answersWrongUnflagged)} wrong.</span></div>
    </div>
    <div class="reads">${tiles}</div>
    <p class="ai-note">Handwriting figures: CRATOR’s shipped digit models on hand-labelled values from real answer sheets.
      Bubble figures: ${accuracy.sheets} synthetic scans, rotated up to 1.2 degrees, blurred and noised, with roll numbers,
      sets and barcodes ${accuracy.rollsExact === accuracy.sheets && accuracy.barcodesExact === accuracy.sheets
        ? 'all read correctly' : 'checked too'}. Your results depend on your scans: check flagged sheets before you
      publish marks. For difficult handwriting you can also turn on Google’s AI with your own key.</p>
  </div>
</section>

<section class="section">
  <div class="wrap">${detectWidget(shot, assets)}</div>
</section>

<section class="section design" id="design">
  <div class="wrap">
    <div class="section-head center reveal">
      <h2>Or design your own sheet.</h2>
      <p>Pick a part to see it added in the sheet designer. Print on plain paper, and CRATOR already knows how to read
        it.</p>
    </div>
    <div class="parts reveal" role="tablist" aria-label="Parts of a sheet">${tabs}</div>
    <div class="window design-window reveal" id="designer-player" role="tabpanel" aria-labelledby="part-${parts[0].clip}"
      data-designer>
      ${windowBar('CRATOR · Sheet designer', assets)}
      <div class="screen">${clip(assets, parts[0].clip, 'Adding a part to a sheet in the CRATOR sheet designer')}</div>
    </div>
    <p class="design-note">${icon('Printer')}Every sheet prints on plain A4 paper from an ordinary printer.</p>
  </div>
</section>

${analysisSection(shot, assets)}

<section class="section band" id="speed">
  <div class="wrap speed">
    <div class="section-head">
      <h2>Measured, not promised.</h2>
      <p>Speed from a timed run on a desktop PC, start-up and Excel export included.</p>
    </div>
    <div class="speed-figures">
      <div class="figure primary reveal"><strong data-count-to="${rates.minute}">${indian(rates.minute)}</strong>
        <span>sheets a minute</span></div>
      <div class="figure reveal"><strong data-count-to="${rates.hour}">${indian(rates.hour)}</strong>
        <span>sheets an hour</span></div>
      <div class="figure reveal"><strong data-count-to="${rates.fourWorkers}">${indian(rates.fourWorkers)}</strong>
        <span>sheets a minute with 4 workers</span></div>
    </div>
    <p class="speed-note">Measured on a desktop PC with an Intel Core i7-14700K (20 cores): the median of three
      300-sheet runs of a 160-question bubble sheet, including start-up and Excel export. The installed release was
      checked to be as fast (3.5% faster on a separate 300-sheet test). Scanning and your own checking take extra
      time, and speed depends on your PC and sheet. <a href="/speed-notes.txt">How it was measured</a>.</p>
  </div>
</section>

<section class="section">
  <div class="wrap privacy">
    <h2 class="reveal">Your students’ sheets stay with you.</h2>
    <ul class="privacy-points">
      <li class="reveal">${icon('Desktop')}<strong>Read on your own computer</strong>
        <span>Scans, answers, marks and results are not uploaded to CRATOR’s servers during normal processing.</span></li>
      <li class="reveal">${icon('ShieldCheck')}<strong>No student data in licence checks</strong>
        <span>Licence checks send hashed PC details. Paid licences work offline between renewals.</span></li>
      <li class="reveal">${icon('Lock')}<strong>Google AI only if you choose it</strong>
        <span>Optional Google AI reading uses your own key and sends only the areas you select.</span></li>
    </ul>
    <div class="disclosures">
      <p><strong>Demo usage statistics are compulsory.</strong> They contain no student data and use a random
        installation ID. Paid users will be able to turn statistics off. If your school declines statistics,
        <a href="/contact/">ask us for a short trial without the demo</a>.</p>
      <p><strong>Optional Google AI:</strong> selected handwriting images, field names and reading instructions go
        directly to Google with your own key. A billing-enabled paid key is recommended for student information.
        <a href="/privacy/">Read the full privacy policy</a>.</p>
    </div>
  </div>
</section>

<section class="section">
  <div class="wrap faq">
    <div class="section-head">
      <h2>Questions before your first exam.</h2>
      <p>Something else? <a href="/contact/">Talk to us</a>.</p>
    </div>
    <div class="faq-list">${faqs.map(([q, a]) => `<details class="faq-item"><summary>${q}${icon('Plus')}</summary>
      <p>${a}</p></details>`).join('')}</div>
  </div>
</section>

<section class="section">
  <div class="wrap">
    <div class="closing reveal">
      <div>
        <h2>Try it on your own answer sheets.</h2>
        <p>Print a few sheets, scan a small batch, and see your results in minutes.</p>
        <a class="button" href="/download/#free-demo">Download the free demo ${icon('ArrowRight', 'icon-go')}</a>
        <p class="fine">10,000 scans or 7 days, whichever comes first. A demo on a virtual machine has 1,000 scans.
          Internet is needed at activation and each batch. Start it in the app. No form and no key. One free demo per PC.</p>
      </div>
      <div class="closing-sheet" aria-hidden="true">${shot('hero-sheet', '', false, 'closing')}</div>
    </div>
  </div>
</section>`;
}
