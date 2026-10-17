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
| `workflow` (2400 x 1500, 108.23 s) and `workflow-m` (1200 x 750) | Claude's supplied recording: choose Final Exam 2026, read 5,000 distinct synthetic scans (4,996 clean, 4 flagged), check Sheet_007 Q12, then grade the batch (4,999 graded, one blank set noted). Actual app timing; cursor and click rings are overlays. | 5,281,985 / 5,242,462; phone 2,170,485 / 2,442,842 |
| `designer-roll`, `-sets`, `-codes`, `-bubbles`, `-handwriting` and phone copies | Re-recorded 13 October in the real app designer: aligned header band, equal-height roll/set/code panels, and three evenly spaced answer columns. EXAM CODE boxes are in the code panel. Captured actual document has no lint issues. | Dimensions/durations are in videos.json; all MP4/WebM encodes use tv/yuv420p and BT.709. |

Posters are frames of the same recordings (WebP, 1600 px): the workflow's selected template at 8 seconds, the designer clips' finished
step, no auto-detect poster remains.

The How it works screens come from the earlier 300-scan, cursor-free replay (`record_videos.py stills`).
They show the same sequence of app actions; they do not claim the new video's batch count or timing.

| Published screen | Real state and source | Crop (viewport px) / WebP variants |
| --- | --- | --- |
| `choose` | Template picker over the Process screen; `choose.png` | full frame; 480 x 300: 12,568 bytes; 960 x 600: 56,258 bytes; 1440 x 900: 117,492 bytes |
| `folder` | Process, scans-300 selected, results to "Final Exam 2026 - Hall B"; `folder.png` | full frame; 480 x 300: 7,218 bytes; 960 x 600: 27,538 bytes; 1440 x 900: 54,358 bytes |
| `reading` | Finished: 296 OK, 4 need review, 0 errors, 300 sheets in 7 s (2 x 2 workers); `reading.png` | full frame; 480 x 300: 8,198 bytes; 960 x 600: 30,958 bytes; 1440 x 900: 59,406 bytes |
| `review-done` | Results, Sheet_007, Q12 corrected from AB to B; `review-done.png` | full frame; 480 x 300: 12,056 bytes; 960 x 600: 33,860 bytes; 1440 x 900: 58,412 bytes |
| `results` | Evaluate, Results tab of the graded batch; `results.png` | full frame; 480 x 300: 9,238 bytes; 960 x 600: 27,616 bytes; 1440 x 900: 48,870 bytes |
| `review-crop` | The enlarged Q12 bubbles and the answer buttons; `review.png` | (700, 110, 1430, 510); 480 x 263: 11,416 bytes; 800 x 438: 22,728 bytes; 1200 x 658: 38,948 bytes |
| `reports` | The results summary and export buttons; `results.png` | (255, 115, 1420, 800); 480 x 282: 8,584 bytes; 800 x 470: 19,332 bytes; 1200 x 706: 33,404 bytes; 1600 x 941: 48,512 bytes |
| `designer` | Native print render of the exact Science - Class 10 document built in the app designer; record_videos.py designer | Whole paper; 480, 800, 1200 and 1600 px variants, no upscaling. |
| `rules` | Evaluate, marking tab; `rules.png` | (250, 120, 1080, 370); 480 x 145: 3,386 bytes; 800 x 241: 7,014 bytes; 1200 x 361: 11,794 bytes; 1600 x 482: 16,082 bytes |
| `codes` | Identity row from that same redesigned sheet | 480, 800, 1200 and 1600 px variants. |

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

13 October round-1 review: workflow retained at its existing timing and re-encoded from the shipped full-range MP4;
all designer clips and posters were captured again. Every shipped MP4/WebM was checked with ffprobe for
limited-range yuv420p and BT.709 matrix, primaries and transfer. Headless Edge checks exercise every encode in
both themes and sizes. The social preview was refreshed from the new dark hero. Raw recording frames and
the actual designer document are in .test-runtime/frames; no real student data was used.

Round 2: Claude's 108.23-second, 5,000-scan workflow replaces the old 300-scan clip. Kept frames
were inspected at template selection, Start, review and grading (chapters 0 / 12.5 / 73.5 / 90.5 seconds).
Its refreshed poster uses the selected Final Exam template at 8 seconds. Both video players have
an immediate poster and a separate image overlay until a decoded frame is presented, with manual controls
in either motion mode. No new recording or video re-encode was run in round 2.

The mathematics sheet now uses a 186 mm answer/header grid and a compact instructions box. All three
hero variants and all three reading close-ups were regenerated from the same filled master. The real
32-student run was refreshed at four workers, with checked sheets and reports, and Auto-detect was rerun
against the isolated app so its rectangles follow the new geometry. The hero student stays 37/40,
roll 24115307, set B, barcode 40817236, Q23 flagged. The single handwriting crop is shared by every
viewport and contains all eight digits; phone/desktop tile screenshots verify it. The social preview
uses the new measured headline and finished ranks. Evidence: `.review/round2/`.

## Round 4 assets

`read-qr.webp` is cropped at (1160,330,1510,620) from the existing native designer's
`codes-1600.webp`. `read-handwriting.webp` is cropped at (412,212,1000,322) from the existing
synthetic `CT_001.jpg` demo scan, showing “Student 001”; no real student information.
The crop rectangles and source descriptions are recorded in `assets/manifest.json`.
The filled-bubble, barcode and boxed-digit tiles reuse the existing `read-marks`, `read-barcode`, `read-roll` images.
These five tiles show inputs, without claiming a Google recognition result from the local handwriting scan.
The walkthrough's five shipped assets and its video-manifest records are removed. Recording scripts are kept.
The supplied CRATOR film and poster are pending; no substitute film ships while `FILM_READY` is false.

## Download page (17 October 2026)

`download-start-dark` and `download-start-light` are real captures of the app's first-run "Start using CRATOR"
dialog (`make_download_shots.py`: the real agent from source on test port 18841, never 5757, throw-away user data
deleted afterwards, no window shown). The form carries plainly generic example details only: "Your School", "Your
Name", `+91 12345 67890` (no Indian mobile number starts with 1) and `you@example.com` (a reserved example domain).
The picture is cropped to the demo part of the dialog; the page shows the variant matching its theme.
The install steps' Windows and macOS screens are drawn in HTML and CSS (`src/download-page.mjs`), not captured:
they show what to look for, and the page says the screen may look slightly different. Their wording comes from the
installer's own texts (Inno Setup 7 `Default.isl`, `build/installer/crator.iss`) and the Mac side's first-open tests
(`macos/README.md`, `macos/PACKAGING.md`). They use no Apple or Microsoft logo; the app icon is CRATOR's own logo.
Inspected at 360, 390, 768, 1024, 1280 and 1440 px, light and dark, as a Windows, Mac, phone, iPad and Linux visitor.


## SHOP-B checkout (17 October 2026)

The Buy and payment-result pages add no raster images, fonts, trackers or external media. Summary/retry/result controls
use the existing self-hosted design tokens and Phosphor icons; result symbols and the small progress bar are HTML/CSS.
The shared logo, social card and self-hosted fonts remain as before. Cashfree's SDK is loaded only after an order succeeds.
Review screenshots use only Synthetic School, Example Buyer, example.com and synthetic orders/tokens/keys. They are
written outside the repository to the supplied scratchpad/codex/shop_site folder, including 360, 390, 768 and 1280 px
light/dark examples and each payment-result state. See SHOP-B-report.md there for the manifest and test counts.
