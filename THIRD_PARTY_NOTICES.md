# Third-party notices

Exact upstream licences and notices, component versions and shipped-path coverage are in
[`legal/third_party/`](legal/third_party/) and its generated `index.json`.
Release builds deliver that folder and `CRATOR_Files/legal/THIRD_PARTY_NOTICES.txt`, include them
in the signed integrity list, and reject missing origins/notices or version drift.
The app's **Open-source licences** view and the website expose the same texts.
These component licences grant no right in CRATOR's proprietary code.

CRATOR's sheet engine (`src/engine`) is CRATOR's own code. It reads the template file format CRATOR has always
used, which comes from the OMRChecker project (MIT); no OMRChecker code or files are part of CRATOR.
(OMRChecker's sample scans in `samples/` are kept only as test data in the source repository, with their
licence in `samples/NOTICE.md`; they are not part of the application.)

The Windows build reads handwriting on a graphics card with `onnxruntime-directml` 1.23.0 (MIT), whose
`DirectML.dll` (DirectML 1.15.4) is under Microsoft's own DirectML licence terms: that licence and DirectML's
third-party notices, taken from Microsoft's `Microsoft.AI.DirectML` 1.15.4 package, are kept with the component's
notices (`legal/third_party/onnxruntime-directml-1.23.0/upstream/`).

The handwriting models and unresolved training terms are documented in
[`src/generic/models/MODELS.md`](src/generic/models/MODELS.md).
The qrcode-generator 1.4.4 MIT text is preserved in its component folder.
The future macOS Access export uses Jackcess; its source Apache text remains at
`macos/access_export/LICENSE-APACHE-2.0.txt`. A Mac payload needs its own delivered-JAR notice inventory.
