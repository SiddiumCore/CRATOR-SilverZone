# Third-party notices

CRATOR includes or is derived from the open-source components below. Their licences require these notices to
accompany copies of the software.

## OMRChecker (MIT)

Parts of CRATOR's original sheet-reading core (`src/core.py`, `src/template.py`, `src/entry.py`, `src/processors`,
`src/utils`, `src/schemas`) were derived from OMRChecker.

```
MIT License

Copyright (c) 2024-present Udayraj Deshmukh and other contributors

Permission is hereby granted, free of charge, to any person obtaining
a copy of this software and associated documentation files (the
"Software"), to deal in the Software without restriction, including
without limitation the rights to use, copy, modify, merge, publish,
distribute, sublicense, and/or sell copies of the Software, and to
permit persons to whom the Software is furnished to do so, subject to
the following conditions:

The above copyright notice and this permission notice shall be
included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,
EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE
LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION
OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION
WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
```

## Other components

Python and JavaScript dependencies (OpenCV, NumPy, reportlab, pypdfium2, zxing-cpp, onnxruntime, openpyxl,
XlsxWriter, FastAPI/uvicorn, React, Vite and others, listed in `requirements.txt` and `web/package.json`) are used
under their own licences; the macOS Access export bundles Jackcess under Apache-2.0
(`macos/access_export/LICENSE-APACHE-2.0.txt`). The bundled ICR and handwriting models are described with their
sources in `src/generic/models/MODELS.md`.
