# Image audit

Opened and visually checked each source before use. Guide runbook states these screenshots were created from seeded synthetic demo data. Their actual image files are in `web/src/guide/shots/`; the requested `web/src/guide/content/` Markdown references them with `shot:` IDs.

| Source / Guide reference | What was checked | Published asset |
| --- | --- | --- |
| `designer-editor.webp`; content/07-designer.md, `shot:designer-editor` | Blank 50-question class-test designer. No filled names, contact details, roll numbers, faces, customer records or personal paths. Labels such as Candidate name are empty. | Complete view resized to 480/960/1440 px WebP. Home and How it works. |
| `results-review.webp`; content/03-results.md, `shot:results-review` | Full source has real-looking synthetic names (e.g. SAMEER KHAN) and a roll number. **These are excluded**, although the generator identifies them as made-up. | Crop `(675,120,1440,520)`: bubble magnification, multiple-mark reason and correction controls only. 480/765 px WebP. No name/roll cells. |
| `evaluate-results-dashboard.webp`; content/04-evaluate.md, `shot:evaluate-results-dashboard` | Full source has a Teacher example path and an exam label/date; no individual rows in the selected portion. | Crop `(255,310,1420,810)`: aggregate synthetic summary/histogram/grades only. 480/960/1165 px WebP; path and personal-looking labels excluded. |
| `web/public/logo.png` | Repository CRATOR crater logo, no personal information. | 96 px WebP logo; 16/32/64 px ICO; logo-based 1200×630 social WebP with system-font product text. |

Also inspected `process-running.webp` while choosing images, but it is **not used**. All published crop outputs were opened again after conversion. They contain no real-looking personal data. Never used Training data, real workbooks or owner scan folders. No AI image service, Google API or personal data was used.

`prepare_assets.py` uses Pillow's existing installation: quality 78, method 6, explicit dimensions, no copied EXIF, no upscaling. The responsive source/width/height lists are in `assets/manifest.json`. HTML uses `srcset`, `sizes` and intrinsic dimensions; the Home hero is prioritised and other images lazy-loaded. The social image is not loaded as a page image.

| Image variant | Bytes |
| --- | ---: |
| designer 480 / 960 / 1440 | 13,382 / 46,646 / 89,282 |
| review 480 / 765 | 10,850 / 19,382 |
| evaluation 480 / 960 / 1165 | 5,130 / 13,582 / 17,620 |
| logo / favicon / social | 806 / 6,280 / 18,900 |

Total bitmap/icon source assets: **241,860 bytes** (all responsive variants and social preview combined). A page downloads the chosen variant, not every variant; see `REPORT.md` and generated `dist/page-weights.json` for page weights.
