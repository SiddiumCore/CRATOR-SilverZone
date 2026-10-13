# Website v3: the owner's 17-point review (Claude)

9 October 2026, on `launch-web`. Every point of the owner's review and how it was met:

| Owner's point | Done |
| --- | --- |
| Fast animation shows the same sheet and is hard on the eyes; results overlap the animation | The hero reads one sheet slowly (a scan window follows the light bar), the teacher's check of Q23 is shown, then the other 31 students of the same class arrive calmly into a ranked list beside the sheet. No flicker, no overlap. The class is real CRATOR output (`make_class.py`). |
| Remove the cursor journey; show a video of it working | A 56-second recording of the real app (choose, read 300, check, grade) with four chapter buttons and a pause button. Phones get a 1200 px encode. |
| No mention of AI and high accuracy | "AI that knows when to ask": 99.4% of 1,420 real handwritten digits; 0 of 126 real mobile numbers wrong without a flag; 30,000 test answers with none wrong (`accuracy.json`). Wording says computer vision for bubbles and AI for handwriting. |
| Dislikes "Built for whole exams, not a few sheets." | Now "Measured, not promised." |
| Make the designer buttons clickable, each showing something different | Five tabs (roll number, set, barcode and QR, answer bubbles, handwriting boxes), each a clip from one designer session that builds a sheet; the next plays when one ends. |
| Let visitors press Auto-detect on a sheet | "Auto-detect this sheet" draws the eight fields the real drawer found on the hero page, lists them, and can play the app clip. |
| The software's experience on the website | App windows, the app's own Evaluate table and student dialog, real screens and clips throughout. |
| "Read on this PC": how would users feel? | Gone from the hero; the privacy heading is "Your students' sheets stay with you", points say "your own computer". |
| An Analysis button that opens a student's analysis with animations and buttons | Eight students, each with Analysis: totals counting up, section bars against the class average, all 40 answers, the checked sheet and the report card page (real CRATOR outputs). |
| Not high definition, functions collapsing; make it premium | Videos at 2400 px, Features crops up to 1600 px, a tighter hero, consistent windows and spacing, dark mode checked. |
| Take inspiration from better webpages, simple enough to try | Large product-first hero, video with chapters, interactive demos, one call to action repeated. |

A truth fix found on the way: the old hero said "Light mark on Q23. Check it", but the engine reads that faint mark
without a flag. Q23 is now an erased B with C marked, which the engine flags as "Multiple marks: BC" (W07).
The How it works "reading" screen showed the old run of 300 copies of one sheet ("0 OK, 300 need review"); all five How
it works screens are new captures of the same run as the video.

Verification: `node --test website/test/*.test.mjs` 20 of 20; `review_artifacts.py` 69 of 69 (light and dark, desktop
and 360 / 390 / 430 px); Lighthouse 12.8.2 through the Pages-like preview: Home 99 / 100 / 100 / 100, Features
100 / 100 / 100 / 100, How it works 99 / 100 / 100 / 100 (performance / accessibility / best practices / SEO);
internal links 0 broken. Home weighs 34 KB of compressed code and about 0.97 MB of images on a full desktop scroll
(0.87 MB on a phone); videos stream only when played.

# Phase 7c-2 visual-review fixes

9 October 2026. Built only on `launch-web`, with all earlier phase 7c work retained and all changes
uncommitted. `website/dist` is rebuilt with the stock preview settings. The pre-existing port **18788**
preview remains running with its original PID **82612**. All browsers were headless; this task's
agent/Vite/TEST Worker process trees were stopped. No repository template, app source or release was changed.

## Fixes and evidence

| Fix | Result | Evidence in `website/.review/` |
| --- | --- | --- |
| 1. Wrong photo | Replaced the printer with an Unsplash bubble-answer-sheet close-up. Old original/variants/audit row removed; pencil branding cropped out. | `new-photo.png`, `new-photo-desktop.png`, `new-photo-phone.png`; licence row in `IMAGE_AUDIT.md:12`; original `.photo-review/forms.jpg`. |
| 2. Other organisation | Recaptured all live product screens; the former organiser template is shadowed with a generic name and unbranded fallback thumbnail only in seeded user data. Checked every published image family. | `product/choose.png`, `product/choose-text.txt`, `journey-desktop-step-1.png`, `journey-phone-step-1.png`, `image-audit-1.png` through `image-audit-4.png`; full inventory in `IMAGE_AUDIT.md`. |
| 3. Honest reading run | Real completed **300 sheets in 7s** on screen; runner **7.48 s**, **2,406.4/min**, four workers. No count/time overlay. Repeated IDs produce the real UI's 300 review flags; no errors. | `product/reading.png`, `product/reading-text.txt`, `product/reading-run.json`, `journey-desktop-step-3.png`, `journey-phone-step-3.png`. |
| 4. Whole report card | Fits the entire report in its frame; labels are separately placed. Desktop/phone geometry checks prove no clipping or overlap. | `journey-desktop-step-5.png`, `journey-phone-step-5.png`, `review_artifacts-7c2.log`. |
| 5. Speed band | Exact final number width is reserved; trimmed notes keep scanning/checking and notes link. Added the separately measured installed TEST release claim. | `speed-desktop.png`, `speed-phone.png`, `release-gate-e79c9e7.md`; `LEGAL_CLAIMS.md` C84; `motion-results.json`. |
| 6. Hero | Larger sheet, tighter scene and one-line caption; full explanation remains accessible. Results card stays readable. | `hero-desktop-final.png`, `hero-phone-final.png`, all 12 `hero-*-*s.png` frames. |
| 7. Brand dots | Removed in both header and footer. | `viewport-home-390-light.png`, `viewport-home-1440-light.png`, `footer-desktop.png`, `footer-phone.png`; Node assertion. |
| 8. Readability | All website code sources pass the existing 140-column/Python-semicolon checker. Older long lines found by the broader scan were split without changing their text or behavior. | `readability-7c2.log` (17 changed files), `readability-all-7c2.log` (**21** complete website sources). |

Step 1's main evidence shows the chooser; `journey-*-step-1-key.png` shows its later answer-key state.
Final stock-preview Home is captured at **390** and **1440**, in `home-390-light.png` and `home-1440-light.png`.
Every journey scene and phone card was refreshed, including desktop context captures and reduced-motion Home.

## New photo licence row

**Problem: special printed forms** — [Nguyen Dang Hoang Nhu's photo](https://unsplash.com/photos/person-writing-on-white-paper-qDgTQOYk6B8),
verified **2026-10-09** under the [Unsplash License](https://unsplash.com/license), free collection;
no Unsplash+ or iStock. Original: `.photo-review/forms.jpg`, **5184 × 3456**, **1,281,160 bytes**.
Crop: **(570, 1037, 3649, 2903)**. WebP: **480 × 291 / 11,156 bytes** and **800 × 485 / 21,720 bytes**.
No printer, recognisable face, filled personal information or third-party name/logo in the published crop.
The full original has lettering on the pencil shaft, excluded from the crop and recorded in the audit.

## Release and run evidence

Read `git show e79c9e7:Knowledge/CRATOR/04_Runbooks/Test and Release Gates.md`.
The separate paid TEST release gate uses a warmup and median of three alternating 300-copy UPSC runs,
`--skipExport`, 2 processes × 2 threads: **4.210158 s built / 4.363047 s source**, **3.504186% faster**.
This supports the rounded **3.5%** comparison; it does not remeasure the original **8,942/min** and
**6,002/min** measurements or approve publishing a TEST release. C84 and `SPEED.md` preserve that distinction.

The capture run used 300 copies of anonymous seeded `EXAM_001.jpg`, unchanged recognition settings,
CSV/Excel enabled, no handwriting or AI. Start-to-Finished wall time was **8.906 s** with
four workers; reading itself was 7.48 s. The runner marks all 300 readings OK; the app then flags all repeated
IDs for review. The actual UI is retained. This capture is separate from the speed claims; see C85.

## Validation

- `npm test` / `node --test test/build.test.mjs test/forms.test.mjs test/redesign.test.mjs`: **17 passed, 0 failed**.
- `node website/build.mjs`; `node website/check-links.mjs`: **14 pages, 1,005 internal references, 0 broken**.
- `tools/check_readability.py`: **17 changed files** pass. The same checker invoked with every website
  code file: **21 sources** pass. `git -c core.whitespace=cr-at-eol diff --check`: pass; manifest CRLF retained.
- `website/check_browser.py --site http://localhost:18788 --api http://localhost:18790 --out website/.review`:
  **84 layouts/screenshots**, **14 at 360px**, **14 without JavaScript**, **30 contrast pairs**, **8 interaction/form groups**;
  all **20 public error codes**, real local TEST persistence/rate limits and signature/tamper checks;
  **6 CSP attack categories blocked**, no unexpected console or JavaScript errors.
- `website/review_artifacts.py --site http://localhost:18788`: **8 verification groups**, all pass;
  delayed-JavaScript phone CLS **0.0000**, desktop/phone exact-width speed counter, whole report/no overlap,
  real 300-sheet proof, curved cursors and visible/off-screen/reduced-motion behavior.
- Full Python suite: **1994 passed, 8 skipped, 2 xfailed**, **2004 collected**, **0 failed**;
  **408.63 seconds**. Log: `.review/pytest-7c2.log`, JUnit `pytest-7c2.xml`.
  Uses conda `omr` Python, `-q -o addopts=--capture=fd`, repository-local cache and a fresh short standard TEMP
  fixture directory. An initial in-tree attempt was stopped after native launchers resolved the short drive
  alias back to the long path; its log is `pytest-7c2-in-tree-attempt.log`. No app/tests were changed to mask it.

Full-suite command (the fresh TEMP path is recorded in `.review/pytest-7c2-temp.txt`):

```powershell
& 'C:\Users\Siddh\.conda\envs\omr\python.exe' -B -m pytest -q -o addopts=--capture=fd -o cache_dir=website/.test-runtime/pytest-cache-7c2 --basetemp=<fresh-short-TEMP> --junitxml=website/.review/pytest-7c2.xml
```

Lighthouse **12.8.2**, mobile simulated throttling, headless Chromium, final stock preview:

| Page | Performance | Accessibility | LCP | CLS | Transfer bytes |
| --- | ---: | ---: | ---: | ---: | ---: |
| home | 99 | 100 | 2.084 s | 0.0000 | 272,038 |
| features | 98 | 100 | 2.256 s | 0.0000 | 369,424 |
| how-it-works | 100 | 100 | 1.731 s | 0.0000 | 334,043 |

Best Practices and SEO are **100** for each page. Budgets: Performance ≥90, Accessibility 100, CLS <0.05,
gzip code ≤120,000 bytes, hero images/font ≤150,000 bytes, maximum full-scroll ≤1,600,000 bytes.
Home is **23,681 bytes gzip code**, **30,206 hero/font bytes**,
**971,357 maximum full-scroll bytes**, **387,621 mobile full-scroll bytes**.
All pass. Full JSON: `home-lighthouse.json`, `features-lighthouse.json`, `how-it-works-lighthouse.json`,
`metrics-summary-7c2.json` and final `page-weights.json`. Browser/form checks used the local TEST API settings;
dist was then rebuilt with stock settings. Lighthouse and final requested captures use that stock build.

## Changed files in this fix phase

- `website/src/pages.mjs`: completed journey copy, no count overlay, forms photo, exact-width speed markup, release copy and line splits.
- `website/src/hero.mjs`: enlarged paper/scene, brief visible caption and full accessible explanation.
- `website/src/layout.mjs`: removed both decorative brand dots.
- `website/src/site.css`: whole fitted report, disjoint labels, exact number width and static report under reduced motion.
- `website/src/journey.json`: removed step-3 counter coordinates.
- `website/src/motion.mjs`: removed synthetic journey counter; existing cursor motion remains.
- `website/capture_screens.py`: seeded template override, repeatable warning/correction pair, completed real run and proof.
- `website/prepare_assets.py`: forms photo family and crop excluding pencil lettering.
- `website/assets/manifest.json`: updated sources/crops/dimensions, preserving CRLF.
- `website/assets/choose-*.webp`, `folder-*.webp`, `reading-*.webp`, `review-*.webp`, `review-done-*.webp`,
  `key-*.webp`, `results-*.webp`, `designer-*.webp`, `review-crop-*.webp`, `rules-*.webp`, `codes-*.webp`,
  `handwriting-*.webp`, `reports-*.webp`: regenerated from inspected real captures.
- `website/assets/photo-forms-480.webp`, `photo-forms-800.webp`: new licensed photo; old `photo-machine-*` removed.
- `website/IMAGE_AUDIT.md`: complete replacement-photo row, updated screenshot checks/bytes and every-image brand review.
- `website/LEGAL_CLAIMS.md`: C83 updated, C84 release comparison and C85 real completed-run evidence.
- `website/SPEED.md`: original measured data retained; separate packaged comparison replaces obsolete pending-speed note.
- `website/README.md`: reproduction notes for completed run, template anonymisation and release comparison.
- `website/review_artifacts.py`: truthful-run/whole-report/exact-counter checks, chooser plus key evidence and readability splits.
- `website/test/redesign.test.mjs`: regression check for completed run, release claim and removed dot/counter markup.
- `website/build.mjs`, `check-links.mjs`, `check_browser.py`, `src/forms.mjs`, `test/forms.test.mjs`:
  formatting-only splits found by checking all sources, preserving behavior and user text.
- `website/REPORT.md`: this report. Earlier phase 7c changes remain in the same uncommitted worktree.

## Scope and deviations

The brief overrides the launch-rules worktree and photo-network restrictions. Source edits, downloads,
captures, builds and review evidence stayed in the requested worktree. The full app suite's native fixtures
and TEST-key policy require short standard TEMP data, as in phase 7c; browsers also use normal disposable
profiles. All are TEST/synthetic data, with no real student data, Google request or owner's running app used.
The 14 stock preview placeholders and existing publication gates remain. Nothing needs a new owner decision
for these fixes. No commit, deployment, foreground browser, dialog or console window was opened.

## Website round 4 — 13 October 2026

Completed the owner's nine requests on branch `site`, without committing or deploying.
Changes are confined to `website/`; app/legal copies and `web/dist` are unchanged.
The recording scripts are preserved. No Cloudflare, production, Google AI, mail or WhatsApp request was made.
Browsers used headless Microsoft Edge, Python used the conda `omr` environment, and encodes used two threads.

The example-run component, its deterministic results data and its tests are removed. The hero now has the
owner's plain lead and a static sheet inside a 16:9 film frame. `FILM_READY` remains false. The ready branch
expects `assets/video/crator-film.mp4` and `assets/video/crator-film-poster.webp`, uses `preload="none"`,
starts with sound only on the site's play button, and supplies keyboard-accessible play/pause and status.
The ready branch was exercised with a short local audio/video fixture; no substitute film ships.

Five read tiles show existing synthetic bubble, barcode, boxed-number, designer QR and demo-name crops.
Names and words explicitly use optional Google AI. Find the fields now sweeps visibly, progressively reveals
eight labelled outlines at the actual app-detected coordinates, and supports selecting each field from its
button or the sheet. The analysis pill and first-button ring disappear on first use; the three dialog tabs
have a wider, brighter slow glow, with visible static rings under reduced motion.

Home section/index/footer spacing is tighter. The walkthrough section, index link, chapters, five shipped
video/poster files and manifest records are removed. Staging allows crawling, has a twelve-URL canonical
sitemap (all public pages, excluding the error document), page titles/descriptions and the short preview
banner. Search-engine submission and hosting changes were not performed. The buy button opens the supplied
email and WhatsApp links even while `SALES_OPEN` is false; demo and download controls remain inert.

Validation:

- Staging build: 13 documents; `npm test`: **30/30 passed**.
- `node check-links.mjs`: **798 references across 13 pages, zero broken**.
- Headless Edge at **1366×900 and 390×844**, both dark and light: **52 page layouts**, **32 field highlights**,
  **96 student-analysis views**, **4 sweep runs**, **4 purchase panels**, **4 reduced-motion layouts** and
  **4 manual film-fixture playback checks** passed.
- **180 inert clicks and 180 keyboard activations** stayed inert. **710 browser responses** had no indexing
  restriction. Robots, sitemap, all canonicals/titles/descriptions and contact-link destinations checked.
- **Zero JavaScript errors, console errors, horizontal page overflow or outside requests**.
- A final four-layout capture checked the corrected footer gap and refreshed every Home section screenshot.

I opened and inspected the screenshots of every changed section in all four combinations, including the
five crops, sweep, all field highlights, report cue, all three dialog views, static reduced-motion tabs and
contact panel, plus every Home section boundary and the footer. This caught and corrected overflowing
bubble/QR images, small phone field labels and excess space before the footer.
Evidence: `.review/round4/results.json`, **100 browser screenshots** and **18 inspection comparison sheets**.
Filename families: `hero-*`, `reads-*`, `detect-sweep-*`, `detect-found-*`, `detect-field-0-*` through
`detect-field-7-*`, `analysis-cue-*`, `analysis-answers-*`, `analysis-sheet-*`, `analysis-report-*`,
`buy-panel-*`, `section-*`, `home-full-*`, `reduced-tabs-*` and `film-ready-poster-fixture-*`.
Each family includes `1366-dark`, `1366-light`, `390-dark` and `390-light`. `inspect-boundaries-*` includes
every boundary from the film/index through the closing section/footer.

The reproducible current browser pass is `check_round4.py`; `check_owner_staging.py` forwards to it.
The older detailed designer/accessibility checks remain in `check_owner_review.py` and `review_artifacts.py`,
with the retired example-run/walkthrough tests removed. Final diff whitespace checks passed using the
repository's existing CRLF asset-manifest convention. Nothing is staged or committed.
