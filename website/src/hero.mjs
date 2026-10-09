import {readFileSync} from 'node:fs';
import {icon} from './icons.mjs';

// Every number the hero shows comes from one synthetic sheet (make_hero_sheet.py) and its class, read and
// graded by the real CRATOR engine (make_class.py).
export const sheet = JSON.parse(readFileSync(new URL('./hero-sheet.json', import.meta.url), 'utf8'));
export const klass = JSON.parse(readFileSync(new URL('./class.json', import.meta.url), 'utf8'));

const pct = (value, of) => `${(value / of * 100).toFixed(2)}%`;
const indian = number => number.toLocaleString('en-IN');
const VISIBLE = 6;

// The order the rest of the class is read in: fixed, so every visit shows the same run.
function arrivalOrder(rows) {
  const others = rows.filter(row => row.roll !== sheet.roll);
  let seed = 7;
  const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  return others.map(row => [random(), row]).sort((a, b) => a[0] - b[0]).map(([, row]) => row);
}

const rowHtml = (row, rank, current) => `<li${current ? ' class="current" data-current' : ''} data-roll="${row.roll}"
  data-total="${row.total}" data-grade="${row.grade}"><span class="rank mono">${rank}</span><span class="mono">${row.roll}</span>
  <span class="score mono">${row.total}/${row.max}</span><span class="grade">${row.grade}</span></li>`;

export function heroStage({image, rates}) {
  const {width: w, height: h} = sheet;
  const [bx, by, bw, bh] = sheet.barcode;
  const boxes = sheet.rollBoxes;
  const check = sheet.answers.find(a => a.check);
  const ring = ([x, y, r], extra = '') => `<circle class="ring${extra}" cx="${x}" cy="${y}" r="${(r * 1.32).toFixed(1)}"
    data-y="${y}"/>`;
  const rings = [
    ...sheet.rollMarks.map(m => ring(m)),
    ring(sheet.setMark),
    ...sheet.answers.map(a => ring(a.c, a.check ? ' check' : '')),
    ring(check.erased, ' check'),
  ].join('');
  const boxHits = boxes.map(([x, y, bw2, bh2]) => `<rect class="box-hit" x="${x}" y="${y}" width="${bw2}" height="${bh2}"
    rx="6" data-y="${y}"/>`).join('');
  const glow = Math.round(h * 0.16);
  const firstBox = boxes[0];
  const final = klass.rows.slice(0, VISIBLE);
  const order = arrivalOrder(klass.rows).map(row => `${row.roll}:${row.total}:${row.grade}`).join(' ');
  return `<div class="stage" data-hero data-height="${h}" data-rate="${rates.minute}" data-class="${klass.students}"
  data-max="${klass.maxMarks}" data-visible="${VISIBLE}" data-order="${order}">
  <div class="stage-bar">
    <p class="stage-title">${icon('Exam')}<span>${klass.exam}<small>${klass.group}</small></span></p>
    <p class="stage-caption" data-caption aria-live="off">All ${klass.students} sheets read</p>
    <div class="rates">
      <span class="meter-rate mono">${indian(rates.minute)}<small>sheets a minute</small></span>
      <span class="meter-rate mono">${indian(rates.hour)}<small>sheets an hour</small></span>
      <a class="measured" href="#speed">Measured on a 20-core PC</a>
    </div>
  </div>
  <div class="stage-body">
    <div class="sheet-pane">
      <div class="sheet" data-sheet>
        ${image}
        <svg class="overlay" viewBox="0 0 ${w} ${h}" aria-hidden="true">
          <defs><linearGradient id="beam-fade" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stop-color="#0d7480" stop-opacity="0"/>
            <stop offset="1" stop-color="#0d7480" stop-opacity="0.26"/>
          </linearGradient></defs>
          <rect class="box-hit" x="${bx}" y="${by}" width="${bw}" height="${bh}" rx="8" data-y="${by}"/>
          ${boxHits}${rings}
          <g class="beam" data-beam>
            <rect class="beam-glow" x="0" y="${-glow}" width="${w}" height="${glow}"/>
            <rect class="beam-line" x="0" y="-5" width="${w}" height="10"/>
          </g>
        </svg>
        <span class="read-chip from-right" data-y="${by}" data-left="${pct(bx + bw, w)}" data-top="${pct(by + bh + 14, h)}">
          ${icon('Barcode')}Barcode <span class="mono">${sheet.sheetNo}</span></span>
        <span class="read-chip" data-y="${firstBox[1]}" data-left="${pct(firstBox[0], w)}"
          data-top="${pct(firstBox[1] - 76, h)}">${icon('PencilSimple')}Roll number <span class="mono">${sheet.roll}</span></span>
        <span class="read-chip check" data-check data-y="${check.c[1]}" data-left="${pct(check.erased[0] - check.c[2] * 1.6, w)}"
          data-top="${pct(check.c[1] + check.c[2] * 1.7, h)}"><span class="chip-ask">${icon('Warning')}Two marks on
          Q${check.q}. Check it</span><span class="chip-done">${icon('CheckCircle')}Q${check.q} checked: ${check.option}
          kept</span></span>
      </div>
      <p class="pane-status" data-pane-status aria-hidden="true">${icon('CircleNotch', 'spin')}<span>Reading the other
        ${klass.students - 1} sheets</span></p>
    </div>
    <div class="results-pane">
      <div class="tally">
        <p><strong class="mono" data-count>${klass.students}</strong> of ${klass.students} sheets read</p>
        <span class="progress" aria-hidden="true"><i data-progress></i></span>
      </div>
      <p class="pane-title">Ranked<span>top ${VISIBLE} of ${klass.students}</span></p>
      <ol class="results-list" data-results>
        ${final.map(row => rowHtml(row, row.rank, row.roll === sheet.roll)).join('')}
      </ol>
      <p class="pane-note">Class average <span class="mono">${klass.mean}/${klass.maxMarks}</span></p>
    </div>
  </div>
</div>`;
}
