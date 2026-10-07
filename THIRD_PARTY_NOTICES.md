# Third-party notices

CRATOR uses the open-source components below. Their licences require these notices to accompany copies of
the software. Each notice applies only to the component it names, as published by its authors; none of them
grants any right in CRATOR itself, which is proprietary.

CRATOR's sheet engine (`src/engine`) is CRATOR's own code. It reads the template file format CRATOR has always
used, which comes from the OMRChecker project (MIT); no OMRChecker code or files are part of CRATOR.
(OMRChecker's sample scans in `samples/` are kept only as test data in the source repository, with their
licence in `samples/NOTICE.md`; they are not part of the application.)

## Other components

Python and JavaScript dependencies (OpenCV, NumPy, reportlab, pypdfium2, zxing-cpp, onnxruntime, openpyxl,
XlsxWriter, FastAPI/uvicorn, React, Vite and others, listed in `requirements.txt` and `web/package.json`) are used
under their own licences; the macOS Access export bundles Jackcess under Apache-2.0
(`macos/access_export/LICENSE-APACHE-2.0.txt`). The bundled ICR and handwriting models are described with their
sources in `src/generic/models/MODELS.md`.
