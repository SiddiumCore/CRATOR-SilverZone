import {icon} from './icons.mjs';

// The five screens, taken from the same run as the Home page video (record_videos.py stills).
const steps = [
  {shot: 'choose', title: 'Pick your sheet',
    text: 'Choose the template for the sheet you printed, or design your own in the same app.',
    alt: 'CRATOR template picker with built-in and saved answer sheets'},
  {shot: 'folder', title: 'Point to your scans',
    text: 'Select the folder your scanner saved to. CRATOR finds every sheet inside it.',
    alt: 'CRATOR Process screen with a folder of 300 scanned sheets selected'},
  {shot: 'reading', title: 'Let it read',
    text: 'It reads bubbles and barcodes, and its AI reads handwritten numbers, on your computer. Here, 300 sheets in 7 seconds.',
    alt: 'CRATOR showing a finished run: 296 sheets read clean, 4 flagged for review'},
  {shot: 'review-done', title: 'Check what it flags',
    text: 'Erased, double or unclear marks are flagged. Look at the scan, keep the right answer, done.',
    alt: 'CRATOR review screen: a double mark on question 12 corrected to B beside the original bubbles'},
  {shot: 'results', title: 'Share the results',
    text: 'Add the answer key once. Marks, ranks and report cards follow in Excel and PDF.',
    alt: 'CRATOR results dashboard with score distribution and export buttons'},
];

const closing = (shot, title, text) => `<section class="section"><div class="closing reveal"><div>
  <h2>${title}</h2><p>${text}</p>
  <a class="button" href="/download/#free-demo">Download the free demo ${icon('ArrowRight', 'icon-go')}</a>
  <p class="fine">10,000 scans or 7 days, whichever comes first. Internet is needed at activation and each batch.</p>
</div><div class="closing-sheet" aria-hidden="true">${shot('hero-sheet', '', false, 'closing')}</div></div></section>`;

export function featuresPage({shot}) {
  const card = (image, title, text, alt, wide = false) => `<article class="feature${wide ? ' wide' : ''} reveal">
    <div class="feature-copy"><h2>${title}</h2><p>${text}</p></div>
    <div class="feature-shot">${shot(image, alt, false, wide ? 'wide' : 'half')}</div>
  </article>`;
  return `<div class="page-head">
    <h1>Everything between the exam and the results.</h1>
    <p class="lead">Design the sheet, read the scans, check what needs checking and share the results. One app, on
      your own PC.</p>
  </div>
  <div class="features">
    ${card('designer', 'Design or reuse a sheet', 'Start from a built-in template or lay out your own: answer bubbles, ' +
      'roll numbers, barcodes, QR codes and handwriting boxes. Print it on plain paper.',
      'The CRATOR sheet designer with a 50-question sheet', true)}
    ${card('codes', 'Reads more than bubbles', 'Roll numbers in bubbles, barcodes, QR codes and handwritten numbers ' +
      'in boxes, all read on your PC.', 'Roll number, barcode and QR code fields on a CRATOR sheet')}
    ${card('review-crop', 'Check only what it flags', 'Erased, double and unclear marks are flagged with the original ' +
      'scan beside the answer, so a correction takes a click.', 'A flagged double mark beside its original bubbles')}
    ${card('rules', 'Your marking scheme', 'Marks per question, negative marking, sections, sets and grades, set ' +
      'once for the exam.', 'The CRATOR marking rules screen', true)}
    ${card('reports', 'Results people can use', 'Excel results, a PDF class analysis, a report card for every roll ' +
      'number and checked-sheet images.', 'A CRATOR results summary with Excel and PDF export')}
    <article class="feature text-only reveal">
      <div class="feature-copy"><h2>Optional AI for free handwriting</h2>
        <p>Handwritten numbers in boxes are read on your PC. For names or free text you can switch on Google AI with
          your own key. Only the areas you select are sent, directly to Google. A billing-enabled paid key is
          recommended for student information.</p>
        <a class="text-link" href="/privacy/">How your data is handled ${icon('ArrowRight')}</a></div>
    </article>
  </div>
  ${closing(shot, 'See it with your own sheets.', 'Print a few sheets, scan a small batch and check the results yourself.')}`;
}

export function howPage({shot}) {
  const list = steps.map((step, i) => `<li class="how-step reveal">
    <div class="how-copy"><span class="how-number mono">${i + 1}</span><h2>${step.title}</h2><p>${step.text}</p></div>
    <div class="how-shot">${shot(step.shot, step.alt, false, 'wide')}</div>
  </li>`).join('');
  return `<div class="page-head">
    <h1>How CRATOR works.</h1>
    <p class="lead">Five steps from a folder of scans to results you can hand out. These are real screens from the
      app, with made-up demo data.</p>
  </div>
  <ol class="how-steps">${list}</ol>
  <section class="section needs">
    <h2>What you need</h2>
    <ul class="needs-list">
      <li>${icon('Desktop')}<strong>A Windows PC</strong><span>Windows 10 or 11, 64-bit.</span></li>
      <li>${icon('Scan')}<strong>A scanner</strong><span>Any scanner that saves clear JPG, PNG, TIFF, BMP or WebP
        images with the corner markers visible.</span></li>
      <li>${icon('Printer')}<strong>A printer</strong><span>Sheets print on plain paper at the correct scale.</span></li>
      <li>${icon('WifiSlash')}<strong>Internet, now and then</strong><span>For activation and licence renewal. The
        demo needs it for each batch.</span></li>
    </ul>
  </section>
  ${closing(shot, 'Try it on your next test.', 'Start with one class and a small batch. You will know within minutes.')}`;
}
