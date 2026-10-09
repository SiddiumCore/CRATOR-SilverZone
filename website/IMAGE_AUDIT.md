# Website image and video audit

Inspected on **9 October 2026** (website v3). Every published image family, every video and the class images were
looked at frame by frame or in full before publishing. No Training data, real workbook, owner scans, real student
data or live AI settings were read; no Google request was made.

## What is published

Only the files listed here reach `dist/`: the build copies the manifest's variants, the videos named in
`assets/video/videos.json`, the class images named in `src/class.json`, the logo, favicon, social image and the Geist
fonts. Older files that are still in `assets/` are not build inputs. No stock photographs are published any more.

## Real product screens and videos

All screens and videos are headless Chromium (Playwright) recordings of the **real app** from this branch: the guide
dev agent and Vite on test ports **18831 / 18832** (never 5757), `CRATOR_USER_DATA` pointing at the isolated
synthetic demo in `.test-runtime/visual-demo/demo/userdata`, updates off. Absolute paths on screen are rewritten to
`D:\Exam\...` while recording (`record_videos.py`, every 60 ms). Roll numbers are made up; no names, schools or contact
details appear. Template names are generic (JEE pattern, Olympiad, Quick test, Standard exam, Survey).

| Video | What it shows | Size (MP4 / WebM) |
| --- | --- | --- |
| `workflow` (2400 x 1500, 56.0 s) and `workflow-m` (1200 x 750) | Choose the "Final Exam 2026" template, read the 300 distinct synthetic sheets of `make_batch.py` (296 clean, 4 double marks flagged), correct Sheet_007 Q12 to B and mark it verified, then grade the same batch (299 students, one blank set noted). Recorded at the app's own speed; the drawn cursor and click rings are an overlay. | 4,311,154 / 3,548,691; phone 1,750,260 / 1,605,333 |
| `designer-roll`, `-sets`, `-codes`, `-bubbles`, `-handwriting` (2400 x 1612) and `-m` (1200 x 806) | One designer session building a test sheet on the blank preset: roll number grid, a set choice (A to D), barcode and QR code, a 60-question block dragged clear of the header and set to 3 blocks, ICR boxes headed MOBILE NUMBER. Ends with "No issues". The first second of the roll clip shows the empty sheet's "1 warning" (nothing to read yet), as the app does. | 289,833 to 1,164,444; phone 128,882 to 498,262 |
| `autodetect` (2400 x 1612) and `autodetect-m` | The template drawer on the hero sheet's full page: one click on Auto-detect finds the barcode (decoded 40817236), the 8 roll boxes, the roll grid, the set and four 10-question blocks. | 787,522 / 739,731; phone 319,161 / 351,045 |

Posters are frames of the same recordings (WebP, 1600 px): the workflow's first moment, the designer clips' finished
step, the drawer before detection.

The How it works screens come from a second, cursor-free replay of exactly the workflow above
(`record_videos.py stills`), so the screens and the video tell the same story.

| Published screen | Real state and source | Crop (viewport px) / WebP variants |
| --- | --- | --- |
| `choose` | Template picker over the Process screen; `choose.png` | full frame; 480 x 300: 12,568 bytes; 960 x 600: 56,258 bytes; 1440 x 900: 117,492 bytes |
| `folder` | Process, scans-300 selected, results to "Final Exam 2026 - Hall B"; `folder.png` | full frame; 480 x 300: 7,218 bytes; 960 x 600: 27,538 bytes; 1440 x 900: 54,358 bytes |
| `reading` | Finished: 296 OK, 4 need review, 0 errors, 300 sheets in 7 s (2 x 2 workers); `reading.png` | full frame; 480 x 300: 8,198 bytes; 960 x 600: 30,958 bytes; 1440 x 900: 59,406 bytes |
| `review-done` | Results, Sheet_007, Q12 corrected from AB to B; `review-done.png` | full frame; 480 x 300: 12,056 bytes; 960 x 600: 33,860 bytes; 1440 x 900: 58,412 bytes |
| `results` | Evaluate, Results tab of the graded batch; `results.png` | full frame; 480 x 300: 9,238 bytes; 960 x 600: 27,616 bytes; 1440 x 900: 48,870 bytes |
| `review-crop` | The enlarged Q12 bubbles and the answer buttons; `review.png` | (700, 110, 1430, 510); 480 x 263: 11,416 bytes; 800 x 438: 22,728 bytes; 1200 x 658: 38,948 bytes |
| `reports` | The results summary and export buttons; `results.png` | (255, 115, 1420, 800); 480 x 282: 8,584 bytes; 800 x 470: 19,332 bytes; 1200 x 706: 33,404 bytes; 1600 x 941: 48,512 bytes |
| `designer` | Designer, built-in quick test (50 questions); `designer.png` | (490, 105, 1420, 865); 480 x 392: 19,394 bytes; 800 x 654: 46,666 bytes; 1200 x 981: 83,678 bytes; 1600 x 1308: 121,272 bytes |
| `rules` | Evaluate, marking tab; `rules.png` | (250, 120, 1080, 370); 480 x 145: 3,386 bytes; 800 x 241: 7,014 bytes; 1200 x 361: 11,794 bytes; 1600 x 482: 16,082 bytes |
| `codes` | Designer, synthetic showcase with roll, barcode and QR fields; `codes.png` | (520, 210, 1100, 580); 480 x 306: 21,758 bytes; 800 x 510: 45,696 bytes |

Screens are 1440 x 900 at device scale 2; WebP quality 76, method 6; variants never upscale. Raw captures stay in
the git-ignored `.review/product/`.

## The hero sheet, its class and the try-it data

- `hero-sheet` (720 / 1080 / 1560 px) and the `read-*` close-ups: `make_hero_sheet.py` lays the sheet out with
  CRATOR's own designer (`render_page_png`) and fills it like a student: roll 24115307, set B, sheet barcode 40817236,
  40 answers, 3 wrong, and on Q23 an erased B (65% ink) with C marked. The roll digits are drawn with Kalam (Indian
  Type Foundry, SIL OFL 1.1) into the image at build time; the font file is not published.
- `class/checked-*.webp` and `class/report-*.webp` (16 files, 1,297,146 bytes, loaded only when a visitor opens a
  student): `make_class.py` reads and grades 32 made-up students on that design with the real engine, then exports the
  top eight students' checked sheets (CRATOR's own checked-sheet painter) and report card pages (CRATOR's student
  report PDF, rendered with pypdfium2). Headers show the class, the roll number and marks only.
- `src/autodetect.json`: the drawer's real Auto-detect result for the hero page, drawn over the hero image as SVG.
- The hero animation, overlay rings and chips are inline SVG and HTML positioned by the script; no screenshot is
  altered.

## Logo and type

- `web/public/logo.png` gives the logo and favicon (unchanged). No registration symbol is used.
- The social image is a headless capture of the built hero (`make_social.py`), self-hosted fonts only.
- Geist and Geist Mono variable WOFF2 come from the app's pinned `geist` package (SIL OFL 1.1, linked from the
  Open-source licences page).

## Brand check

Every family above was checked at its largest size: only CRATOR's own name and logo appear. The former third-party
olympiad template is shown only under its generic name "Olympiad, 50 questions". Videos were checked on frame grids (the workflow at one frame a
second and at every chapter start, each clip at several frames, every clip's last frame in full); no real
organisation, personal path, filled name or contact detail appears.
