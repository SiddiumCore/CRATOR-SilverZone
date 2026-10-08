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

## QR Code Generator for JavaScript (qrcode-generator 1.4.4)

Copyright (c) 2009 Kazuhiko Arase. Distributed under the MIT licence:

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.
