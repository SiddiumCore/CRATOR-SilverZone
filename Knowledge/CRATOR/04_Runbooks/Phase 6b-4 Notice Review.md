---
type: runbook
status: source implementation complete; rebuilt artifact review belongs to Claude
last_verified: 2026-10-09
tags: [crator, release, licences, notices]
---

# Phase 6b-4 notice review

All changes are uncommitted in `OMR_launch_web`, branch `launch-web`, starting HEAD
`b708f9f2dfc5303f4c74ee87cc13ebdd9862427b`. The rules file was read in full; this brief's
worktree and primary-source research permissions override its different worktree/network rules.
No release build, release-gate rerun, deployment, production signing, commit, or write to the other
worktrees was performed. No training/student data or live settings were opened.

The implementation delivers a reviewed upstream notice bundle, an offline origin/completeness gate,
font and proprietary-code gates, an app licence viewer, a website licence page, and the requested
fact corrections. The existing ZIP remains unchanged and is not a compliant replacement artifact.

## Read-only build evidence

- ZIP: `D:\AI_Models\OMR_CRATOR_GENERIC_MODE\OMR_launch\dist\nuitka\CRATOR-2.0.1-win-x64.zip`.
- Report: `D:\AI_Models\OMR_CRATOR_GENERIC_MODE\OMR_launch\dist\nuitka\rerun-381d2c0\build-201\compilation-report.xml`.
- Environment: `C:\Users\Siddh\.conda\envs\crator_build`; conda package-cache files were read only.
- **1,701 shipped files map; zero unmapped files.** There is no unexplained shipped file to list.
  Unknown staged files and unknown ZIP outer files are tested as failures.
- The notice-generation projection omits all 32 old `reportlab/fonts/` assets, so it maps 1,669
  existing files. This is a projection of the old payload, not evidence of a new compiled build.
- **123 own modules pass** using the exact XML attribute **`module/@kind`**, with
  `CompiledPythonModule`, `CompiledPythonPackage`, `CompiledPythonNamespacePackage`, or
  `PythonMainModule`. Every own reported module passes, all four roots exist, the report is complete,
  and no `agent`/`src`/`main`/`__main__` `.py` or `.pyc` exists anywhere in the old ZIP.
- The same report has 498 uncompiled standard-library/third-party module/package entries.
  **Our own code is compiled to machine code and checked at every build; Nuitka does not promise
  that no Python bytecode exists anywhere in the program.**
  Primary source: https://nuitka.net/user-documentation/user-manual.html.
- The old ZIP has no delivered notice bundle. Its 25 ReportLab font files are forbidden by the new
  allow-list. It has 98 Matplotlib font files and 11 UI font files; no other font-file paths exist.
  After excluding ReportLab, all font-file paths are within the explicit allowed families.

Local machine-readable evidence is retained under ignored `.test-runtime/`:
`existing-build-inspection.json`, `notices-inventory.json`, `official-model-hash.json`, and JUnit XML.
Future builds write fresh staged-file coverage to `notice-mapping.json` before signing.

## Font proof and removals

CRATOR's inspected `agent/` and `src/` code has no `renderPM`, `drawToPIL`, ReportLab-font-folder
reader, or raster barcode/QR renderer requiring those files. `src/utils/self_test.py` uses
`renderPDF.drawToFile`; design QR/barcodes use vector drawing. Report/design PDFs use built-in
Helvetica or fonts found on the PC. `src/design/fonts.py::_FONT_DIRS` contains operating-system
font directories, not ReportLab's folder.

The fresh-interpreter source test makes the ReportLab font folder invisible without moving files
in the shared environment. It blocks and records attempted reads, clears ReportLab's font search
paths, renders analysis and student reports, two design-print PDFs, and the graphics check, then
opens all four output PDFs with PDFium. There are **zero ReportLab font-folder reads**.

`--noinclude-data-files=reportlab/fonts/*` excludes every asset there. No font is retained.
The extension gate covers `.ttf .ttc .otf .pfb .afm .woff .woff2`, permitting only Matplotlib's
`mpl-data/fonts`, exact Geist/Geist Mono paths proved by locked npm font bytes, and an empty
ReportLab keep-list. The 76 training fonts have no delivery exception.

These 25 font files are configured for removal from the next build (the old ZIP is unchanged):

```text
_a______.pfb
_ab_____.pfb
_abi____.pfb
_ai_____.pfb
_eb_____.pfb
_ebi____.pfb
_ei_____.pfb
_er_____.pfb
callig15.afm
callig15.pfb
cob_____.pfb
cobo____.pfb
com_____.pfb
coo_____.pfb
DarkGardenMK.afm
DarkGardenMK.pfb
hb-test.ttf
sy______.pfb
Vera.ttf
VeraBd.ttf
VeraBI.ttf
VeraIt.ttf
zd______.pfb
zx______.pfb
zy______.pfb
```

Seven associated README/licence/source assets are excluded with the same folder.

## Bundle and gates

`legal/third_party/index.json` records names, exact versions, licence names, homepages, file names,
original source locations/URLs, SHA-256 hashes, and mapped shipped paths. No licence was paraphrased.
The index coverage is a snapshot of the inspected old payload without ReportLab fonts; new frontend
file names are mapped afresh using the emitted bundle manifest at the next build.

Pip ownership uses RECORD/top-level metadata and the real compilation report; conda ownership uses
package file lists and cache licences. Python, Nuitka runtime, own resources/models, compiled-in
packages, frontend production code/fonts, and the official Paddle model are covered. A shared
compiled executable can have several origins. Bundled native dependencies retain their publisher
notices within the owning distribution's component folder.

Notices include ONNX Runtime's third-party notices, OpenCV's native notices, NumPy's
OpenBLAS/LAPACK/runtime texts, PDFium Windows build licences, Pillow native notices, cryptography's
native OpenSSL/Rust texts, Matplotlib's font/native texts, conda runtime licences, Python's PSF text,
Nuitka's underlying AGPL text plus Runtime Library Exception and NOTICE, npm licences, and Geist OFL.
Microsoft's original DOCX/RTF/TXT licence files are preserved; the readable bundle displays the TXT
equivalent and points to the original documents.

The builder copies the reviewed folder and generates the readable TXT before signing. The source
test proves both formats enter the integrity inventory. The build rejects unmapped files, uncompiled
own modules, own source/bytecode, unapproved fonts, absent notice folders/files, version/conda-build
drift, changed environment notice bytes, and changed/missing pinned fetched texts. It checks both
the committed source copy and the delivered copy. Refreshing is a separate explicit action;
release builds make no notice network requests. Git attributes prevent upstream line-ending changes.

## Deviations and limits

- Production npm packages are matched to delivered chunk modules/font bytes. **Vite alone is also
  recorded**, because its preload/polyfill helper code actually ships. Its development dependency
  tree, and unused production packages, are not included as delivered components.
- Some native grants are present only in publisher source-file headers. Exact full files are kept
  rather than extracting or recreating the notice; this accounts for much of the bundle size.
  ZXing's tagged tree pins libzint commit `55541e139e62b9209b71cd9b0ba9010cec28b1d9` (2.16.0);
  that upstream's BSD header grants and embedded Arimo/OCR-B notices are carried intact.
  Sources: https://github.com/zxing-cpp/zxing-cpp/tree/v3.1.1/core/src/libzint,
  https://github.com/zint/zint/tree/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend.
- libzueci's publisher/tag has no standalone full licence file; its tagged vendored source supplies
  copyright/SPDX and embedded MIT notices. Those exact bytes are preserved alongside its original
  upstream libzint's complete BSD grants; no standalone grant was invented.
  Sources: https://sourceforge.net/p/libzueci/code/ci/1.0.1/tree/,
  https://github.com/zxing-cpp/zxing-cpp/blob/v3.1.1/core/src/libzueci/zueci.c.
- Notice presence is an automated distribution check. It does not establish unresolved MNIST,
  EMNIST or per-training-font rights for trained models. A lawyer must review before sale.
  The MNIST creator page could not be reached: https://yann.lecun.com/exdb/mnist/.
- The official PP-OCRv6 pinned repository has no upstream NOTICE file. The publisher model card
  and exact Apache text are included. The local model SHA-256 equals the official LFS SHA-256,
  `5435fd747c9e0efe15a96d0b378d5bd157e9492ed8fd80edf08f30d02fa24634`.
  Source: https://huggingface.co/api/models/PaddlePaddle/PP-OCRv6_small_rec_onnx/revision/b8f84f0b80c529de40b4fbb3544b84fa7233a513?blobs=true.
- Actual rebuilt-payload/signature/gate review belongs to Claude after merging. Phase 6c must verify
  that installer/uninstaller install and remove every payload version and both notice formats.
- No `docs/` copy was made. Rebuilt tracked `web/dist/` assets remain for review. No servers remain
  running from this work; tests use isolated fixtures and no production endpoints.

## File-by-file changes

| File | Change |
| --- | --- |
| `.gitattributes` | Preserve exact upstream notice bytes through commits/checkouts; index stays LF. |
| `.gitignore` | Ignore local test evidence and notice-discovery scratch files. |
| `tools/notices/__init__.py` | Notice tooling package. |
| `tools/notices/build_notices.py` | ZIP/folder origins, exact notice refresh, readable bundle and offline completeness checks. |
| `tools/notices/gates.py` | Exact own-module compilation and font allow-list checks. |
| `tools/notices/sources.json` | Pinned publisher notice URLs/hashes, legacy frontend hashes/versions and licence/homepage corrections. |
| `tools/notices/collect_native_sources.py` | Explicit maintenance helper for pinned cryptography Rust publisher files; never part of a release build. |
| `legal/third_party/index.json` | Generated component inventory and exact upstream-file provenance. |
| `legal/third_party/<component>/` | Exact upstream licence/notice files; component-by-component list below. |
| `tools/nuitka/release_build.py` | Exclude ReportLab fonts, stage both notice formats, run all three gates before integrity signing. |
| `THIRD_PARTY_NOTICES.md` | Short bundle pointer; retain CRATOR-specific/template/sample/model/Mac notes. |
| `src/generic/models/MODELS.md` | Official pinned ONNX attribution/hash and real changes; training provenance and unresolved terms. |
| `agent/notices.py` | Read-only indexed API; rejects traversal, alternate streams and resolved-path escapes. |
| `agent/app.py` | Three-line router registration; CRLF preserved. |
| `web/src/components/OpenSourceLicences.tsx` | Searchable components and licence text loaded only on demand. |
| `web/src/components/LegalPage.tsx` | Add viewer and an open-source link to every existing legal dialog, available before activation. |
| `web/src/components/Privacy.tsx` | Licence-view button in settings, including source mode. |
| `web/src/legal/content.ts` | Keep markdown legal metadata types separate from the generated licence view. |
| `web/src/styles/licence.css` | Readable, scrollable licence text. |
| `web/bundle-origins.mjs` | Delivered Rollup module/package versions and chunk hashes. |
| `web/vite.config.ts` | Enable bundle-origin manifest generation. |
| `web/package.json` | Offline Node test command; CRLF preserved, no dependency update. |
| `web/test/notices.test.mjs` | Real component render/hooks, search, lazy loading, encoding, errors, abort and legal integration. |
| `web/dist/index.html` | Rebuilt asset references. |
| `web/dist/bundle-origins.json` | Generated delivered-package/chunk evidence. |
| `web/dist/assets/GuidePage-CyA7Mfm0.js` | Rebuilt guide chunk replacing its old hash. |
| `web/dist/assets/index-BWC7Losi.js` | Rebuilt application with notice viewer, replacing its old hash. |
| `web/dist/assets/index-Ceqqbd9p.css` | Rebuilt styles replacing their old hash. |
| `website/build.mjs` | Generated licence page/full texts/footer link; qualified signing text with primary-source comments. |
| `website/src/site.css` | Licence-text wrapping and scrolling. |
| `website/test/build.test.mjs` | Component coverage, full qrcode text, and footer/page integration. |
| `licensing/worker/src/index.ts` | Refuse every route before data/assets if any required secret is missing/blank. |
| `licensing/worker/test/missing-secrets.test.ts` | 96 route/secret combinations, proving no data or asset access. |
| `licensing/worker/README.md` | Access-first deployment, single bulk publication step and verification ordering. |
| `tests/test_notices.py` | Mapper drift/unknown/tamper failures, font/compiled gates and font-hidden PDF proof. |
| `tests/test_notices_endpoint.py` | Exact read-only bytes, source/packaged roots, traversal and resolved escapes. |
| `tests/test_nuitka_build.py` | Font-exclusion option and delivery of both formats in the signed inventory. |
| `Knowledge/CRATOR/02_Product/Launch Plan.md` | Requested fact corrections, primary sources and phase-8/9 checks. |
| `Knowledge/CRATOR/03_Architecture/Release Build.md` | Notice/font/compiled gates, existing-build evidence and phase-6c removal requirements. |
| `Knowledge/CRATOR/05_Decisions/ADR-026 - Release Build and Tamper Check.md` | Record the same release decision and qualified compiled-code claim. |
| `Knowledge/CRATOR/04_Runbooks/Phase 6b-4 Notice Review.md` | This complete review, measurements, fetch inventory and sources. |

`licensing/sheets/README.md` was inspected: the F050 universal-redirect claim, F052 universal
Rhino-shutdown claim, and F194 ten-million-cell claim do not appear, so no correction was needed.
Relevant primary sources read: https://developers.google.com/apps-script/guides/content,
https://developers.google.com/apps-script/guides/v8-runtime/migration,
https://support.google.com/drive/answer/37603.
The app/repo legal copies were searched; their Access/signature wording does not make the corrected
SmartScreen, MFA or universal-bytecode claims. The website download text did and was corrected.

## Wording changes and primary sources

| Text changed | Source read on 2026-10-09 |
| --- | --- |
| Access uses Google login; Google-account 2-Step Verification must be enabled and checked at deployment, not added by Access. | https://developers.cloudflare.com/workers/configuration/cloudflare-access/ ; https://support.google.com/accounts/answer/185839 |
| Workers paid plan is USD 5/month minimum plus usage. | https://developers.cloudflare.com/workers/platform/pricing/ |
| Inno Setup is free for commercial use; above USD 5,000 annual commercial revenue the author's purchase request is optional. | https://jrsoftware.org/files/is/license.txt ; https://jrsoftware.org/isorder.php |
| Lab command is `/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /ALLUSERS`, requiring `PrivilegesRequiredOverridesAllowed=commandline`; administrator action may still be needed. | https://jrsoftware.org/ishelp/topic_setupcmdline.htm |
| Signing makes Smart App Control/SmartScreen much more likely to permit CRATOR but cannot guarantee it; signed apps can still be blocked. Certum price/eligibility will be checked at purchase. | https://support.microsoft.com/en-us/windows/security/threat-malware-protection/smart-app-control-frequently-asked-questions ; https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/smartscreen-reputation |
| Card entry stays in Razorpay hosted checkout; free Cloudflare properties may not collect/process card data. | https://www.cloudflare.com/terms/ |
| Razorpay standard domestic 2% + GST is not universal; enabled methods/account terms apply. Default domestic settlement is T+2 working days, subject to the account's actual cycle. | https://razorpay.com/pricing/ ; https://razorpay.com/docs/payments/settlements/ |
| Website launch checklist includes pricing alongside About/Contact/Terms/Privacy/Refund, explaining electronic delivery. | https://razorpay.com/docs/payments/dashboard/account-settings/business-website-details/ |
| Phase 8 checks real D1 `RETURNING`/`changes()` batches; local SQLite alone does not prove production connection semantics. | https://developers.cloudflare.com/d1/sql-api/sql-statements/ ; https://sqlite.org/lang_returning.html ; https://sqlite.org/lang_corefunc.html |
| Phase 8 inspects the real asset's full GitHub redirect chain against the updater allow-list; release assets stay under 2 GiB. | https://docs.github.com/en/repositories/releasing-projects-on-github/linking-to-releases ; https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases |
| D1 daily free limits are enforced since 2026-09-01, errors last until 00:00 UTC/05:30 IST, stored data is unaffected, and reads/writes are monitored separately. | https://developers.cloudflare.com/changelog/post/2026-09-01-d1-free-tier-limit-enforcement/ |
| `wrangler secret put` publishes immediately; all initial secrets are uploaded in one `secret bulk` step after Access protects the host; `versions secret put` creates an undeployed one-secret version. | https://developers.cloudflare.com/workers/configuration/secrets/ ; pinned local Wrangler 4.138.0 `secret bulk --help` and `versions secret put --help`, read offline |
| Own code is compiled and checked at each build; there is no program-wide promise of zero bytecode. | https://nuitka.net/user-documentation/user-manual.html ; real report's `module/@kind` |
| PP-OCRv6 is the publisher's ONNX, not a CRATOR conversion; only rename, extracted dictionary and build encryption are attributed to CRATOR. | https://huggingface.co/PaddlePaddle/PP-OCRv6_small_rec_onnx/raw/b8f84f0b80c529de40b4fbb3544b84fa7233a513/README.md ; pinned API/blob inventory linked above |
| MNIST/EMNIST creators are attributed; mirror labels and a trained-weight exemption are removed; trained-model terms require legal review before sale. | https://www.nist.gov/itl/products-and-services/emnist-dataset ; training scripts/docs; MNIST creator page was unreachable as stated above |
| The 76 training-font licences/versions and trained-model rights are unconfirmed rather than categorically labelled OFL. | `src/tools/train_icr_ensemble.py::FONT_FAMILIES` and training documentation; no training data opened |
| Excluding unused FFmpeg/pyzbar avoids unused dependencies; it is not a categorical LGPL incompatibility claim. | https://www.gnu.org/licenses/lgpl-3.0.html , section 4 |

## Tests and measurements

- Whole Python: **1,941 passed, 8 skipped, 2 expected failures**; 1951 JUnit cases, zero errors/failures, explicit pytest process exit **0**. Duration 412.247 seconds. Command: `C:\Users\Siddh\.conda\envs\omr\python.exe -m pytest -q --junitxml=.test-runtime/phase6b4-python.xml`. The final run used a Python subprocess to merge expected stderr with stdout and capture the actual exit code; PowerShell had returned a conflicting native-stderr status on an earlier otherwise green run.
- Notice-focused Python: **45 passed**, including the final outer-ZIP and fetched-hash hardening; `C:\Users\Siddh\.conda\envs\omr\python.exe -m pytest -q tests/test_notices.py tests/test_notices_endpoint.py tests/test_nuitka_build.py --junitxml=.test-runtime/notices-tests-final.xml`.
- Web: `npm ci` first; `npm run build` succeeds; `npm test`: **4 passed**. No packages were upgraded.
- Website: `npm run build` succeeds: **14 pages, 368 internal link references, 0 broken**; `npm test`: **11 passed**. Generated licence page: **4,283,932 bytes**.
- Worker: `npm test`: **588 Vitest tests plus 40 Node tests passed**; `npm run typecheck` succeeds. Includes 96 missing-secret cases covering every licence/admin route with valid route IDs.
- `git -c core.whitespace=blank-at-eol,blank-at-eof,space-before-tab,cr-at-eol diff --check` passes; `agent/app.py`, `MODELS.md` and `web/package.json` retain CRLF.


Whole-suite JUnit distinguishes the two `pytest.xfail` cases from the eight actual skips: one
Windows directory-symlink privilege skip and seven opt-in local Worker integration skips. The
existing expected failures concern the WAEC faded/bracketed sample and the dark-background phone
photo marker-search band. No failing test is hidden by a new skip or expected-failure marker.

Notice tests cover synthetic staged and ZIP origins, unmapped files, version mismatch, missing
notice folders, altered/licence-pinned bytes, real report kinds, own source anywhere, unapproved
font extensions, hidden-font PDF rendering, exact endpoint bytes and traversal, lazy/search UI,
website full text and footer, and missing-secret Worker routes. The endpoint resolved-path test
uses a deterministic seam, so it does not need Windows symlink privileges.

No performance target was requested. The notice API reads no text at startup/listing; full texts
load only when opened. No new runtime dependencies were introduced. `npm ci` installed the exact
existing web lock; no audit upgrade or package-lock change was made. Vite still reports its existing
large-chunk advisory; the build succeeds.

**62 components, 233 exact upstream files, 4,146,612 bytes including the index.** The generated readable TXT is 3,964,515 bytes; both delivered formats total 8,111,127 bytes. 119 files were fetched from publisher repositories/releases outside the environment; every one is listed below and marked `outsideEnvironment` in the index.

Counts: 44 pip distributions, 9 conda components, 8 delivered frontend components and 1 official model. CRATOR-owned files are mapped but do not receive a third-party component folder.

### Component folders

| Folder | Upstream files | File bytes |
| --- | ---: | ---: |
| `annotated-doc-0.0.4/` | 1 | 1,086 |
| `annotated-types-0.7.0/` | 1 | 1,083 |
| `anyio-4.12.0/` | 1 | 1,081 |
| `bzip2-1.0.8/` | 1 | 1,896 |
| `cffi-2.1.1/` | 1 | 1,123 |
| `charset-normalizer-3.4.4/` | 1 | 1,092 |
| `click-8.3.1/` | 1 | 1,475 |
| `colorama-0.4.6/` | 1 | 1,491 |
| `contourpy-1.3.2/` | 1 | 1,563 |
| `cryptography-50.0.2/` | 39 | 228,020 |
| `cycler-0.12.1/` | 1 | 1,497 |
| `et-xmlfile-2.0.0/` | 3 | 15,901 |
| `exceptiongroup-1.3.1/` | 1 | 3,704 |
| `fastapi-0.123.5/` | 1 | 1,086 |
| `fontsource-variable-geist-5.3.0/` | 1 | 4,486 |
| `fontsource-variable-geist-mono-5.3.0/` | 1 | 4,498 |
| `h11-0.16.0/` | 1 | 1,124 |
| `idna-3.11/` | 1 | 1,541 |
| `kiwisolver-1.4.9/` | 1 | 3,360 |
| `libexpat-2.8.5/` | 1 | 1,144 |
| `libffi-3.7.0/` | 1 | 1,132 |
| `liblzma-5.8.3/` | 2 | 3,726 |
| `libsqlite-3.53.4/` | 1 | 3,850 |
| `libzlib-1.3.2/` | 1 | 1,002 |
| `matplotlib-3.10.7/` | 18 | 80,637 |
| `nuitka-4.2.2/` | 3 | 37,455 |
| `numpy-2.2.6/` | 4 | 53,946 |
| `onnxruntime-1.23.2/` | 2 | 334,116 |
| `opencv-python-4.12.0.88/` | 5 | 405,845 |
| `openpyxl-3.1.5/` | 1 | 1,131 |
| `openssl-3.6.5/` | 1 | 10,175 |
| `packaging-25.0/` | 3 | 11,715 |
| `pandas-2.3.3/` | 1 | 1,634 |
| `phosphor-icons-react-2.1.10/` | 1 | 1,071 |
| `pillow-12.0.0/` | 1 | 78,078 |
| `pp-ocrv6-small-rec-onnx-b8f84f0b80c529de40b4fbb3544b84fa7233a513/` | 2 | 27,961 |
| `pydantic-2.12.5/` | 1 | 1,129 |
| `pydantic-core-2.41.5/` | 1 | 1,101 |
| `pygments-2.19.2/` | 2 | 12,155 |
| `pyparsing-3.2.5/` | 1 | 1,023 |
| `pypdfium2-5.1.0/` | 18 | 133,837 |
| `python-3.10.22/` | 1 | 13,936 |
| `python-dateutil-2.9.0.post0/` | 1 | 2,889 |
| `python-multipart-0.0.20/` | 1 | 556 |
| `pytz-2025.2/` | 1 | 1,088 |
| `pywin32-312/` | 17 | 94,530 |
| `qrcode-generator-1.4.4/` | 1 | 1,071 |
| `react-18.3.1/` | 1 | 1,086 |
| `react-dom-18.3.1/` | 1 | 1,086 |
| `reportlab-5.0.1/` | 1 | 1,707 |
| `rich-14.2.0/` | 1 | 1,056 |
| `scheduler-0.23.2/` | 1 | 1,086 |
| `six-1.17.0/` | 1 | 1,066 |
| `starlette-0.50.0/` | 1 | 1,518 |
| `typing-extensions-4.15.0/` | 1 | 13,936 |
| `typing-inspection-0.4.2/` | 1 | 1,090 |
| `tzdata-2025.2/` | 2 | 11,949 |
| `uvicorn-0.38.0/` | 1 | 1,526 |
| `vc14-runtime-14.51.36247/` | 3 | 47,188 |
| `vite-5.4.21/` | 1 | 162,419 |
| `xlsxwriter-3.2.9/` | 1 | 1,349 |
| `zxing-cpp-3.1.1/` | 64 | 2,142,481 |

### Every file fetched outside the environment

All URLs below are the exact publisher sources read; SHA-256 pins are in `sources.json` and `index.json`. The rows include supporting model/Cargo files and header notices, not just files named LICENSE.

| Component / preserved file | Publisher URL |
| --- | --- |
| `cryptography-50.0.2/native/OpenSSL-AUTHORS.md` | https://raw.githubusercontent.com/openssl/openssl/openssl-4.0.3/AUTHORS.md |
| `cryptography-50.0.2/native/openssl-4.0.3/LICENSE.txt` | https://raw.githubusercontent.com/openssl/openssl/openssl-4.0.3/LICENSE.txt |
| `cryptography-50.0.2/native/rust/asn1-0.24.1/LICENSE` | https://raw.githubusercontent.com/alex/rust-asn1/0.24.1/LICENSE |
| `cryptography-50.0.2/native/rust/base64-0.23.0/LICENSE-APACHE` | https://raw.githubusercontent.com/marshallpierce/rust-base64/v0.23.0/LICENSE-APACHE |
| `cryptography-50.0.2/native/rust/base64-0.23.0/LICENSE-MIT` | https://raw.githubusercontent.com/marshallpierce/rust-base64/v0.23.0/LICENSE-MIT |
| `cryptography-50.0.2/native/rust/bitflags-2.13.1/LICENSE-APACHE` | https://raw.githubusercontent.com/bitflags/bitflags/2.13.1/LICENSE-APACHE |
| `cryptography-50.0.2/native/rust/bitflags-2.13.1/LICENSE-MIT` | https://raw.githubusercontent.com/bitflags/bitflags/2.13.1/LICENSE-MIT |
| `cryptography-50.0.2/native/rust/cfg-if-1.0.4/LICENSE-APACHE` | https://raw.githubusercontent.com/rust-lang/cfg-if/v1.0.4/LICENSE-APACHE |
| `cryptography-50.0.2/native/rust/cfg-if-1.0.4/LICENSE-MIT` | https://raw.githubusercontent.com/rust-lang/cfg-if/v1.0.4/LICENSE-MIT |
| `cryptography-50.0.2/native/rust/foreign-types-0.3.2/LICENSE-APACHE` | https://raw.githubusercontent.com/sfackler/foreign-types/v0.3.2/LICENSE-APACHE |
| `cryptography-50.0.2/native/rust/foreign-types-0.3.2/LICENSE-MIT` | https://raw.githubusercontent.com/sfackler/foreign-types/v0.3.2/LICENSE-MIT |
| `cryptography-50.0.2/native/rust/itoa-1.0.18/LICENSE-APACHE` | https://raw.githubusercontent.com/dtolnay/itoa/1.0.18/LICENSE-APACHE |
| `cryptography-50.0.2/native/rust/itoa-1.0.18/LICENSE-MIT` | https://raw.githubusercontent.com/dtolnay/itoa/1.0.18/LICENSE-MIT |
| `cryptography-50.0.2/native/rust/libc-0.2.189/LICENSE-APACHE` | https://raw.githubusercontent.com/rust-lang/libc/0.2.189/LICENSE-APACHE |
| `cryptography-50.0.2/native/rust/libc-0.2.189/LICENSE-MIT` | https://raw.githubusercontent.com/rust-lang/libc/0.2.189/LICENSE-MIT |
| `cryptography-50.0.2/native/rust/once_cell-1.21.4/LICENSE-APACHE` | https://raw.githubusercontent.com/matklad/once_cell/v1.21.4/LICENSE-APACHE |
| `cryptography-50.0.2/native/rust/once_cell-1.21.4/LICENSE-MIT` | https://raw.githubusercontent.com/matklad/once_cell/v1.21.4/LICENSE-MIT |
| `cryptography-50.0.2/native/rust/openssl-0.10.81/openssl-errors/LICENSE-APACHE` | https://raw.githubusercontent.com/sfackler/rust-openssl/openssl-v0.10.81/openssl-errors/LICENSE-APACHE |
| `cryptography-50.0.2/native/rust/openssl-0.10.81/openssl-errors/LICENSE-MIT` | https://raw.githubusercontent.com/sfackler/rust-openssl/openssl-v0.10.81/openssl-errors/LICENSE-MIT |
| `cryptography-50.0.2/native/rust/openssl-0.10.81/openssl-macros/LICENSE-APACHE` | https://raw.githubusercontent.com/sfackler/rust-openssl/openssl-v0.10.81/openssl-macros/LICENSE-APACHE |
| `cryptography-50.0.2/native/rust/openssl-0.10.81/openssl-macros/LICENSE-MIT` | https://raw.githubusercontent.com/sfackler/rust-openssl/openssl-v0.10.81/openssl-macros/LICENSE-MIT |
| `cryptography-50.0.2/native/rust/openssl-0.10.81/openssl-sys/LICENSE-MIT` | https://raw.githubusercontent.com/sfackler/rust-openssl/openssl-v0.10.81/openssl-sys/LICENSE-MIT |
| `cryptography-50.0.2/native/rust/openssl-0.10.81/openssl/LICENSE` | https://raw.githubusercontent.com/sfackler/rust-openssl/openssl-v0.10.81/openssl/LICENSE |
| `cryptography-50.0.2/native/rust/openssl-0.10.81/openssl/LICENSE-APACHE` | https://raw.githubusercontent.com/sfackler/rust-openssl/openssl-v0.10.81/openssl/LICENSE-APACHE |
| `cryptography-50.0.2/native/rust/pem-4.0.0/LICENSE.md` | https://raw.githubusercontent.com/jcreekmore/pem-rs/v4.0.0/LICENSE.md |
| `cryptography-50.0.2/native/rust/portable-atomic-1.14.0/LICENSE-APACHE` | https://raw.githubusercontent.com/taiki-e/portable-atomic/v1.14.0/LICENSE-APACHE |
| `cryptography-50.0.2/native/rust/portable-atomic-1.14.0/LICENSE-MIT` | https://raw.githubusercontent.com/taiki-e/portable-atomic/v1.14.0/LICENSE-MIT |
| `cryptography-50.0.2/native/rust/pyo3-0.29.2/LICENSE-APACHE` | https://raw.githubusercontent.com/PyO3/pyo3/v0.29.2/LICENSE-APACHE |
| `cryptography-50.0.2/native/rust/pyo3-0.29.2/LICENSE-MIT` | https://raw.githubusercontent.com/PyO3/pyo3/v0.29.2/LICENSE-MIT |
| `cryptography-50.0.2/native/rust/self_cell-1.3.0/LICENSE-APACHE` | https://raw.githubusercontent.com/Voultapher/self_cell/v1.3.0/LICENSE-APACHE |
| `cryptography-50.0.2/native/rust/self_cell-1.3.0/LICENSE-GPLv2` | https://raw.githubusercontent.com/Voultapher/self_cell/v1.3.0/LICENSE-GPLv2 |
| `cryptography-50.0.2/native/rust/rust-stdlib/COPYRIGHT` | https://raw.githubusercontent.com/rust-lang/rust/48a229ceaefd4985c50990b14116b6d856af0985/COPYRIGHT |
| `cryptography-50.0.2/native/rust/rust-stdlib/LICENSE-APACHE` | https://raw.githubusercontent.com/rust-lang/rust/48a229ceaefd4985c50990b14116b6d856af0985/LICENSE-APACHE |
| `cryptography-50.0.2/native/rust/rust-stdlib/LICENSE-MIT` | https://raw.githubusercontent.com/rust-lang/rust/48a229ceaefd4985c50990b14116b6d856af0985/LICENSE-MIT |
| `cryptography-50.0.2/native/rust/rust-stdlib/license-metadata.json` | https://raw.githubusercontent.com/rust-lang/rust/48a229ceaefd4985c50990b14116b6d856af0985/license-metadata.json |
| `cryptography-50.0.2/native/rust/Cargo.lock` | https://raw.githubusercontent.com/pyca/cryptography/50.0.2/Cargo.lock |
| `libsqlite-3.53.4/upstream/LICENSE.md` | https://raw.githubusercontent.com/sqlite/sqlite/version-3.53.4/LICENSE.md |
| `matplotlib-3.10.7/upstream/LICENSE_AMSFONTS` | https://raw.githubusercontent.com/matplotlib/matplotlib/v3.10.7/LICENSE/LICENSE_AMSFONTS |
| `matplotlib-3.10.7/upstream/LICENSE_BAKOMA` | https://raw.githubusercontent.com/matplotlib/matplotlib/v3.10.7/LICENSE/LICENSE_BAKOMA |
| `matplotlib-3.10.7/upstream/LICENSE_CARLOGO` | https://raw.githubusercontent.com/matplotlib/matplotlib/v3.10.7/LICENSE/LICENSE_CARLOGO |
| `matplotlib-3.10.7/upstream/LICENSE_COLORBREWER` | https://raw.githubusercontent.com/matplotlib/matplotlib/v3.10.7/LICENSE/LICENSE_COLORBREWER |
| `matplotlib-3.10.7/upstream/LICENSE_COURIERTEN` | https://raw.githubusercontent.com/matplotlib/matplotlib/v3.10.7/LICENSE/LICENSE_COURIERTEN |
| `matplotlib-3.10.7/upstream/LICENSE_JSXTOOLS_RESIZE_OBSERVER` | https://raw.githubusercontent.com/matplotlib/matplotlib/v3.10.7/LICENSE/LICENSE_JSXTOOLS_RESIZE_OBSERVER |
| `matplotlib-3.10.7/upstream/LICENSE_QT4_EDITOR` | https://raw.githubusercontent.com/matplotlib/matplotlib/v3.10.7/LICENSE/LICENSE_QT4_EDITOR |
| `matplotlib-3.10.7/upstream/LICENSE_SOLARIZED` | https://raw.githubusercontent.com/matplotlib/matplotlib/v3.10.7/LICENSE/LICENSE_SOLARIZED |
| `matplotlib-3.10.7/upstream/LICENSE_STIX` | https://raw.githubusercontent.com/matplotlib/matplotlib/v3.10.7/LICENSE/LICENSE_STIX |
| `matplotlib-3.10.7/upstream/LICENSE_YORICK` | https://raw.githubusercontent.com/matplotlib/matplotlib/v3.10.7/LICENSE/LICENSE_YORICK |
| `matplotlib-3.10.7/native/agg24/copying` | https://raw.githubusercontent.com/matplotlib/matplotlib/v3.10.7/extern/agg24-svn/src/copying |
| `matplotlib-3.10.7/native/qhull-8.0.2/COPYING.txt` | https://raw.githubusercontent.com/qhull/qhull/v8.0.2/COPYING.txt |
| `matplotlib-3.10.7/native/freetype-2.6.1/LICENSE.TXT` | https://raw.githubusercontent.com/freetype/freetype/VER-2-6-1/docs/LICENSE.TXT |
| `matplotlib-3.10.7/native/freetype-2.6.1/FTL.TXT` | https://raw.githubusercontent.com/freetype/freetype/VER-2-6-1/docs/FTL.TXT |
| `matplotlib-3.10.7/native/freetype-2.6.1/GPLv2.TXT` | https://raw.githubusercontent.com/freetype/freetype/VER-2-6-1/docs/GPLv2.TXT |
| `pp-ocrv6-small-rec-onnx-b8f84f0b80c529de40b4fbb3544b84fa7233a513/upstream/LICENSE` | https://raw.githubusercontent.com/PaddlePaddle/PaddleOCR/v3.3.2/LICENSE |
| `pp-ocrv6-small-rec-onnx-b8f84f0b80c529de40b4fbb3544b84fa7233a513/upstream/README.md` | https://huggingface.co/PaddlePaddle/PP-OCRv6_small_rec_onnx/raw/b8f84f0b80c529de40b4fbb3544b84fa7233a513/README.md |
| `qrcode-generator-1.4.4/upstream/LICENSE` | https://raw.githubusercontent.com/kazuhikoarase/qrcode-generator/js1.4.4/LICENSE |
| `zxing-cpp-3.1.1/upstream/LICENSE` | https://raw.githubusercontent.com/zxing-cpp/zxing-cpp/v3.1.1/LICENSE |
| `zxing-cpp-3.1.1/native/libzueci/zueci.c` | https://raw.githubusercontent.com/zxing-cpp/zxing-cpp/v3.1.1/core/src/libzueci/zueci.c |
| `zxing-cpp-3.1.1/native/librscpp/field.h` | https://raw.githubusercontent.com/zxing-cpp/zxing-cpp/v3.1.1/core/src/librscpp/field.h |
| `zxing-cpp-3.1.1/native/libzint/backend/2of5inter.c` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/2of5inter.c |
| `zxing-cpp-3.1.1/native/libzint/backend/2of5inter_based.c` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/2of5inter_based.c |
| `zxing-cpp-3.1.1/native/libzint/backend/aztec.c` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/aztec.c |
| `zxing-cpp-3.1.1/native/libzint/backend/aztec.h` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/aztec.h |
| `zxing-cpp-3.1.1/native/libzint/backend/big5.h` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/big5.h |
| `zxing-cpp-3.1.1/native/libzint/backend/codabar.c` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/codabar.c |
| `zxing-cpp-3.1.1/native/libzint/backend/code.c` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/code.c |
| `zxing-cpp-3.1.1/native/libzint/backend/code128.c` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/code128.c |
| `zxing-cpp-3.1.1/native/libzint/backend/code128.h` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/code128.h |
| `zxing-cpp-3.1.1/native/libzint/backend/common.c` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/common.c |
| `zxing-cpp-3.1.1/native/libzint/backend/common.h` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/common.h |
| `zxing-cpp-3.1.1/native/libzint/backend/dmatrix.c` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/dmatrix.c |
| `zxing-cpp-3.1.1/native/libzint/backend/dmatrix.h` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/dmatrix.h |
| `zxing-cpp-3.1.1/native/libzint/backend/dxfilmedge.c` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/dxfilmedge.c |
| `zxing-cpp-3.1.1/native/libzint/backend/eci.c` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/eci.c |
| `zxing-cpp-3.1.1/native/libzint/backend/eci.h` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/eci.h |
| `zxing-cpp-3.1.1/native/libzint/backend/eci_sb.h` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/eci_sb.h |
| `zxing-cpp-3.1.1/native/libzint/backend/filemem.c` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/filemem.c |
| `zxing-cpp-3.1.1/native/libzint/backend/filemem.h` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/filemem.h |
| `zxing-cpp-3.1.1/native/libzint/backend/fonts/normal_woff2.h` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/fonts/normal_woff2.h |
| `zxing-cpp-3.1.1/native/libzint/backend/fonts/upcean_woff2.h` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/fonts/upcean_woff2.h |
| `zxing-cpp-3.1.1/native/libzint/backend/gb18030.h` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/gb18030.h |
| `zxing-cpp-3.1.1/native/libzint/backend/gb2312.h` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/gb2312.h |
| `zxing-cpp-3.1.1/native/libzint/backend/gbk.h` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/gbk.h |
| `zxing-cpp-3.1.1/native/libzint/backend/general_field.c` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/general_field.c |
| `zxing-cpp-3.1.1/native/libzint/backend/general_field.h` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/general_field.h |
| `zxing-cpp-3.1.1/native/libzint/backend/gs1.c` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/gs1.c |
| `zxing-cpp-3.1.1/native/libzint/backend/gs1.h` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/gs1.h |
| `zxing-cpp-3.1.1/native/libzint/backend/gs1_lint.h` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/gs1_lint.h |
| `zxing-cpp-3.1.1/native/libzint/backend/iso3166.h` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/iso3166.h |
| `zxing-cpp-3.1.1/native/libzint/backend/iso4217.h` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/iso4217.h |
| `zxing-cpp-3.1.1/native/libzint/backend/ksx1001.h` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/ksx1001.h |
| `zxing-cpp-3.1.1/native/libzint/backend/large.c` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/large.c |
| `zxing-cpp-3.1.1/native/libzint/backend/large.h` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/large.h |
| `zxing-cpp-3.1.1/native/libzint/backend/library.c` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/library.c |
| `zxing-cpp-3.1.1/native/libzint/backend/maxicode.c` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/maxicode.c |
| `zxing-cpp-3.1.1/native/libzint/backend/maxicode.h` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/maxicode.h |
| `zxing-cpp-3.1.1/native/libzint/backend/medical.c` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/medical.c |
| `zxing-cpp-3.1.1/native/libzint/backend/output.c` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/output.c |
| `zxing-cpp-3.1.1/native/libzint/backend/output.h` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/output.h |
| `zxing-cpp-3.1.1/native/libzint/backend/pdf417.c` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/pdf417.c |
| `zxing-cpp-3.1.1/native/libzint/backend/pdf417.h` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/pdf417.h |
| `zxing-cpp-3.1.1/native/libzint/backend/pdf417_tabs.h` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/pdf417_tabs.h |
| `zxing-cpp-3.1.1/native/libzint/backend/qr.c` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/qr.c |
| `zxing-cpp-3.1.1/native/libzint/backend/qr.h` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/qr.h |
| `zxing-cpp-3.1.1/native/libzint/backend/raster.c` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/raster.c |
| `zxing-cpp-3.1.1/native/libzint/backend/raster_font.h` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/raster_font.h |
| `zxing-cpp-3.1.1/native/libzint/backend/reedsol.c` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/reedsol.c |
| `zxing-cpp-3.1.1/native/libzint/backend/reedsol.h` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/reedsol.h |
| `zxing-cpp-3.1.1/native/libzint/backend/reedsol_logs.h` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/reedsol_logs.h |
| `zxing-cpp-3.1.1/native/libzint/backend/rss.c` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/rss.c |
| `zxing-cpp-3.1.1/native/libzint/backend/rss.h` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/rss.h |
| `zxing-cpp-3.1.1/native/libzint/backend/sjis.h` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/sjis.h |
| `zxing-cpp-3.1.1/native/libzint/backend/svg.c` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/svg.c |
| `zxing-cpp-3.1.1/native/libzint/backend/telepen.c` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/telepen.c |
| `zxing-cpp-3.1.1/native/libzint/backend/upcean.c` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/upcean.c |
| `zxing-cpp-3.1.1/native/libzint/backend/vector.c` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/vector.c |
| `zxing-cpp-3.1.1/native/libzint/backend/zfiletypes.h` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/zfiletypes.h |
| `zxing-cpp-3.1.1/native/libzint/backend/zint.h` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/zint.h |
| `zxing-cpp-3.1.1/native/libzint/backend/zintconfig.h` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/backend/zintconfig.h |
| `zxing-cpp-3.1.1/native/libzint/LICENSE` | https://raw.githubusercontent.com/zint/zint/55541e139e62b9209b71cd9b0ba9010cec28b1d9/LICENSE |

