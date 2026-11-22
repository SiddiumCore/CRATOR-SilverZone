"""Packaged-app self-test: exercise everything a frozen build can be missing.

PyInstaller finds imports by scanning bytecode. Libraries that import modules
from strings or by scanning folders (reportlab's barcode widgets, its font
metrics) or that need data files and native
libraries (pypdfium2, zxing-cpp, onnxruntime, the ICR models) can be missing
from an EXE although every test passes from source: a designer layout once
failed on a client PC with "No module named 'reportlab.graphics.barcode.code93'".

``run(kind)`` runs the checks for one executable ("agent" = CRATOR.exe, "runner"
= CRATORRunner.exe) and returns a report; ``main(kind, argv)`` writes it as JSON
and returns the exit code. The release smoke test runs both executables with
``--self-test <report.json>`` and fails the build on any error. Works from
source too (tests/test_self_test.py).
"""

from __future__ import annotations

import importlib
import json
import pkgutil
import sys
import tempfile
import time
import traceback
from pathlib import Path
from typing import Any, Callable, Dict, List

from src.engine.template_documents import template_file, write_template
from src.runtime_paths import is_packaged, resource_root

# Packages whose every module must import in each executable.
PACKAGES = {
    "agent": ["agent", "src.engine", "src.generic", "src.design", "src.scoring", "src.drawer", "src.utils"],
    "runner": ["src.engine", "src.generic", "src.utils"],
}
# Development tools that are deliberately not bundled.
SKIP_MODULES = {"src.utils.self_test", "agent.self_test"}
SKIP_PREFIXES = ("src.tools.train_icr",)
PACKAGED_MODULES = ()  # The build injects the exact compiled application module inventory.
ROOT = Path(__file__).resolve().parents[2]
# The straightening steps templates may name (src/engine/steps.py).
PROCESSORS = {"CropOnMarkers", "CropPage", "FeatureBasedAlignment", "GaussianBlur", "Levels", "MedianBlur"}


def _modules(package: str) -> List[str]:
    if is_packaged():
        if not PACKAGED_MODULES:
            raise RuntimeError("The compiled application module inventory is missing")
        return [name for name in PACKAGED_MODULES if name == package or name.startswith(package + ".")]
    pkg = importlib.import_module(package)
    names = [package]
    for info in pkgutil.walk_packages(getattr(pkg, "__path__", []), prefix=package + "."):
        if info.name in SKIP_MODULES or info.name.startswith(SKIP_PREFIXES):
            continue
        names.append(info.name)
    return names


def check_imports(kind: str) -> str:
    failed = []
    count = 0
    for package in PACKAGES[kind]:
        for name in _modules(package):
            try:
                importlib.import_module(name)
                count += 1
            except Exception as exc:  # report every module, not just the first
                if sys.platform != "win32" and "win32" in str(exc).lower():
                    continue  # Windows-only helpers on other platforms
                failed.append(f"{name}: {type(exc).__name__}: {exc}")
    if failed:
        raise RuntimeError("; ".join(failed[:12]) + (f" (+{len(failed) - 12} more)" if len(failed) > 12 else ""))
    return f"{count} modules"


def _read_drawn_sheet(folder: Path) -> Dict[str, str]:
    """Straighten and read a drawn sheet (four corner markers, one filled bubble) with a drawn template."""
    import cv2
    import numpy as np

    from src.engine import SheetTemplate, default_settings

    marker = np.full((60, 60), 255, np.uint8)
    cv2.rectangle(marker, (8, 8), (51, 51), 0, -1)
    cv2.rectangle(marker, (22, 22), (37, 37), 255, -1)
    cv2.imwrite(str(folder / "omr_marker.jpg"), marker)
    document = {
        "pageDimensions": [600, 800],
        "bubbleDimensions": [20, 20],
        "preProcessors": [{"name": "CropOnMarkers", "options": {"relativePath": "omr_marker.jpg", "sheetToMarkerWidthRatio": 17}}],
        "fieldBlocks": {"Q": {"fieldType": "QTYPE_MCQ4", "origin": [100, 100], "bubblesGap": 40, "labelsGap": 40, "fieldLabels": ["q1..3"]}},
    }
    template_path = write_template(folder, document, protect=False, indent=None, ensure_ascii=True)
    sheet = np.full((1300, 1000), 255, np.uint8)
    size = 59  # 1000 / 17: the marker's width on this sheet
    for x, y in ((40, 40), (1000 - 40 - size, 40), (40, 1300 - 40 - size), (1000 - 40 - size, 1300 - 40 - size)):
        sheet[y : y + size, x : x + size] = cv2.resize(marker, (size, size))
    # Marker centres (69.5, 69.5) .. (930.5, 1230.5) become the page corners; q1 option B
    # (template centre 150, 110) lands at 69.5 + 150 / 600 * 861, 69.5 + 110 / 800 * 1161.
    cv2.circle(sheet, (285, 229), 12, 0, -1)
    template = SheetTemplate(template_path, default_settings())
    straightened = template.straighten(sheet, "self-test sheet")
    if straightened is None:
        raise RuntimeError("the drawn sheet's markers were not found")
    return template.read(straightened.page)[0]


def check_processors(kind: str) -> str:
    """Every straightening step a template can name is in the build, a drawn sheet is
    straightened and read, and the built-in template loads where it is bundled."""
    from src.engine import SheetTemplate, default_settings
    from src.engine.steps import STEPS

    missing = PROCESSORS - set(STEPS)
    if missing:
        raise RuntimeError(f"straightening steps missing: {sorted(missing)}")
    with tempfile.TemporaryDirectory(prefix="crator_selftest_") as folder:
        answers = _read_drawn_sheet(Path(folder))
    if answers != {"q1": "B", "q2": "", "q3": ""}:
        raise RuntimeError(f"the drawn sheet was read as {answers}")
    library = resource_root() / "templates" / "library" / "olympiad-50"
    try:
        library = template_file(library)
    except FileNotFoundError:
        if is_packaged():
            raise RuntimeError("The packaged olympiad library template is missing") from None
        library = None
    if library is not None:
        from src.generic.runner import snapshot_template

        with tempfile.TemporaryDirectory(prefix="crator_selftest_") as folder:
            SheetTemplate(snapshot_template(library, Path(folder), protect=False), default_settings())
    return ", ".join(sorted(STEPS)) + "; drawn sheet read"


def check_reportlab_barcodes(kind: str) -> str:
    # Importing the package builds every barcode widget from code strings (code39, code93, usps, ...).
    from reportlab.graphics.barcode import getCodes, qrencoder  # noqa: F401
    from reportlab.graphics.barcode.code39 import Standard39  # noqa: F401
    from reportlab.graphics.barcode.code128 import Code128  # noqa: F401

    drawn = 0
    for name, widget in sorted(getCodes().items()):
        try:
            widget().draw()
            drawn += 1
        except ImportError:
            raise
        except Exception:
            pass  # a default value that a symbology rejects is not a packaging problem
    return f"{len(getCodes())} symbologies, {drawn} drawn"


def check_pdf_fonts(kind: str) -> str:
    from reportlab.pdfbase.pdfmetrics import standardFonts, stringWidth

    for font in standardFonts:
        if stringWidth("CRATOR 0123456789", font, 10) <= 0:
            raise RuntimeError(f"no metrics for {font}")
    return f"{len(standardFonts)} standard fonts"


def check_designs(kind: str) -> str:
    """Every built-in designer sheet: lay out, render to PDF, rasterise; read its barcode back."""
    import numpy as np
    import zxingcpp
    from src.design.layout import layout_design
    from src.design.presets import PRESETS
    from src.design.render import rasterize, render_pdf_bytes
    from src.design.symbols import barcode_bars, qr_matrix

    for symbology, value in (("code128", "26101007"), ("code39", "CRATOR-7"), ("ean13", "590123412345")):
        bars, modules = barcode_bars(symbology, value)
        if not bars or modules <= 0:
            raise RuntimeError(f"{symbology} produced no bars")
    if len(qr_matrix("https://crator.example/7")) < 21:
        raise RuntimeError("QR matrix too small")
    read_codes = 0
    for preset_id, (factory, _title, _desc) in PRESETS.items():
        design = factory()
        layout_design(design)
        page = rasterize(render_pdf_bytes(design), dpi=200, grayscale=True)[0]
        if page is None or page.size == 0:
            raise RuntimeError(f"{preset_id}: empty raster")
        gray = page if page.ndim == 2 else page[..., 0]
        read_codes += len(zxingcpp.read_barcodes(np.ascontiguousarray(gray)))
    if read_codes == 0:
        raise RuntimeError("no barcode could be read back from the rendered sheets")
    return f"{len(PRESETS)} presets, {read_codes} codes read back"


def check_report_graphics(kind: str) -> str:
    from reportlab.graphics import renderPDF
    from reportlab.graphics.charts.barcharts import VerticalBarChart
    from reportlab.graphics.shapes import Drawing

    drawing = Drawing(200, 120)
    chart = VerticalBarChart()
    chart.data = [(3, 5, 2, 7)]
    drawing.add(chart)
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / "chart.pdf"
        renderPDF.drawToFile(drawing, str(out))
        if out.stat().st_size < 500:
            raise RuntimeError("chart PDF too small")
    importlib.import_module("src.scoring.report_pdf")
    return "chart PDF rendered"


def check_checked_sheets(kind: str) -> str:
    """Checked sheets draw their text with the UI's Geist (a WOFF2 file: Pillow's
    FreeType needs brotli for it) and fall back to reportlab's Vera without a
    word: a missing piece would only show as the wrong font on the sheets."""
    import numpy as np

    from src.scoring import checked_sheets as cs

    fonts = cs.FontBook()
    if cs._ui_font_files() and fonts.family != "Geist":
        raise RuntimeError(f"the UI font is bundled but did not load (got {fonts.family})")
    if fonts.family == "default":
        raise RuntimeError("no TrueType font for checked sheets (reportlab's Vera is missing)")
    info = {"exam": "Unit Test", "title": "Sample Student", "details": ["Roll 1001"], "total": 32, "max": 40, "percent": 80.0,
            "rank": 1, "evaluated": 30, "grade": "A", "pass": True, "counts": {"correct": 8, "wrong": 1, "blank": 1},
            "sections": [{"name": "Physics", "marks": 32, "max": 40, "percent": 80.0}], "note": "", "scored": True}
    header = cs._HeaderPainter(1600, fonts).paint(info, "")
    if header.shape[1] != 1600 or float(header.std()) < 5.0:
        raise RuntimeError("the checked-sheet header did not render")
    badge = np.full((64, 64, 3), 255, np.uint8)
    cs.draw_badge(badge, 32.0, 32.0, 40.0, "tick", (74, 150, 22), False)
    if int((badge != 255).any(axis=2).sum()) < 400:
        raise RuntimeError("the checked-sheet badge did not render")
    return f"font {fonts.family}, header {header.shape[1]}x{header.shape[0]}"


def check_excel(kind: str) -> str:
    import xlsxwriter

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "check.xlsx"
        book = xlsxwriter.Workbook(str(path))
        sheet = book.add_worksheet("Results")
        sheet.write_row(0, 0, ["File", "Q1", "Score"])
        sheet.write_row(1, 0, ["sheet_001.jpg", "B", 4])
        book.close()
        if kind == "agent":
            import openpyxl

            workbook = openpyxl.load_workbook(path)
            try:
                values = [cell.value for cell in workbook["Results"][2]]
            finally:
                workbook.close()
            if values != ["sheet_001.jpg", "B", 4]:
                raise RuntimeError(f"read back {values}")
    return "xlsx written" + (" and read" if kind == "agent" else "")


def check_zxing(kind: str) -> str:
    import numpy as np
    import zxingcpp

    zxingcpp.read_barcodes(np.full((64, 64), 255, np.uint8))
    return "native library loaded"


def check_pdfium(kind: str) -> str:
    import pypdfium2

    with tempfile.TemporaryDirectory() as folder:
        from reportlab.pdfgen import canvas

        path = Path(folder) / "page.pdf"
        pdf = canvas.Canvas(str(path))
        pdf.drawString(72, 720, "CRATOR")
        pdf.save()
        document = pypdfium2.PdfDocument(str(path))
        try:
            image = document[0].render(scale=1).to_numpy()
        finally:
            document.close()
    if image.size == 0:
        raise RuntimeError("empty render")
    return "page rendered"


def check_icr(kind: str) -> str:
    import numpy as np
    from src.generic.icr import CLASS_VALUES, CLASSES, MODEL_FILES, TOKEN_SIZE, BoxedIcr

    if not BoxedIcr.available():
        raise RuntimeError("ICR models missing")
    reader = BoxedIcr.load()
    glyph = np.zeros((28, 28), np.uint8)
    glyph[6:22, 12:16] = 255
    for charset in CLASSES:  # digits: both ensemble models
        probs = reader.classify([glyph], charset)
        if probs.shape != (1, len(CLASSES[charset])):
            raise RuntimeError(f"{charset}: output {probs.shape}")
    token = np.zeros(TOKEN_SIZE, np.uint8)
    token[4:28, 28:33] = 255
    if reader.classify_tokens([token]).shape != (1, len(CLASS_VALUES)):
        raise RuntimeError("class reader output")
    return f"{len(MODEL_FILES)} models"


def check_correction_marks(kind: str) -> str:
    """The correction check's segmenter (ADR-065): its model opens (decrypted in a release) and answers a blank
    window and a scribbled one."""
    import numpy as np
    from src.generic import correction_marks

    if not correction_marks.available():
        raise RuntimeError("correction model missing")
    crop = np.full((96, 200, 3), 238, np.uint8)
    if correction_marks.marks(crop, [])["marked"]:
        raise RuntimeError("blank window marked")
    for k in range(6):
        crop[30 + (k % 2) * 30:34 + (k % 2) * 30, 40 + 12 * k:60 + 12 * k] = (150, 40, 30)
    if not correction_marks.marks(crop, [], policy="P1")["marked"]:
        raise RuntimeError("scribble not marked")
    correction_marks.marks(crop, [])  # the second stage runs (its trees load)
    return "model answers"


def check_offline_handwriting(kind: str) -> str:
    import numpy as np
    from src.generic.handwriting_local import LocalTextReader

    reader = LocalTextReader.load()
    crop = np.full((48, 240), 255, np.uint8)
    result = reader.read([crop], ["text"])
    if len(result) != 1:
        raise RuntimeError("no result")
    return "reader loaded and ran"


def check_graphics_card_part(kind: str) -> str:
    """The graphics-card part (onnxruntime-directml, ADR-059), no graphics card needed: DirectML.dll beside onnxruntime's
    extension module (the runtime loads it from that folder), found as Settings finds it (``hw_check``: the package's
    folder, without importing onnxruntime), and DirectML among onnxruntime's providers. A packaged build must have it;
    a source checkout with plain onnxruntime passes and says so (its handwriting is read on the processor). The card
    itself is proven by Settings' Check now and by a run."""
    if sys.platform != "win32":
        return "Windows only (DirectML): handwriting is read on the processor here"
    import onnxruntime
    from onnxruntime.capi import onnxruntime_pybind11_state as state

    from src.generic import hw_card, hw_check

    location = getattr(state, "__file__", None)
    folder = Path(location).resolve().parent if location else Path(sys.executable).resolve().parent / "onnxruntime" / "capi"
    beside = (folder / hw_check.DIRECTML_LIBRARY).is_file()
    found = any((place / "capi" / hw_check.DIRECTML_LIBRARY).is_file() for place in hw_check._onnxruntime_folders())
    provider = hw_card.PROVIDER in onnxruntime.get_available_providers()
    if beside and found and provider:
        return f"{hw_check.DIRECTML_LIBRARY} beside {Path(location or folder).name}; {hw_card.PROVIDER} available"
    missing = [what for what, ok in (("DirectML.dll beside onnxruntime's extension module", beside),
                                     ("DirectML.dll where Settings looks", found),
                                     (f"{hw_card.PROVIDER} in onnxruntime", provider)) if not ok]
    if is_packaged():
        raise RuntimeError("the graphics-card part is incomplete: " + "; ".join(missing))
    return "not in this environment (plain onnxruntime): handwriting is read on the processor"


def check_handwriting_plan(kind: str) -> str:
    """The As set in the template / Offline only / Off choice: which reader reads which box (pure functions, no network)."""
    from datetime import datetime

    from src.generic.fields import normalize_crator
    from src.generic.handwriting_plan import plan_zones, readers_summary, recorded_engine, run_record, worker_engine
    from src.generic.run_folders import dated_folder_name

    zones = [
        {"id": "a", "kind": "handwriting", "name": "Name", "engine": "local", "charset": "name", "rect": [10, 10, 200, 40]},
        {"id": "b", "kind": "handwriting", "name": "Class", "engine": "gemini", "rect": [10, 60, 200, 40]},
        {"id": "c", "kind": "handwriting", "name": "Contact", "engine": "gemini", "rect": [10, 110, 400, 80], "outputs": [{"name": "Phone"}, {"name": "Email"}]},
    ]
    meta = normalize_crator({"fields": [], "zones": zones}, [1000, 1400])
    ai, offline, skipped = plan_zones(meta, "local")
    if ai or [zone["name"] for zone in offline] != ["Name", "Class"] or [zone["name"] for zone in skipped] != ["Contact"]:
        raise RuntimeError("offline plan is wrong")
    ai, offline, skipped = plan_zones(meta, "template")
    if [zone["name"] for zone in ai] != ["Class", "Contact"] or [zone["name"] for zone in offline] != ["Name"] or skipped:
        raise RuntimeError("template plan is wrong")
    # A box set to Offline is never read with AI: "ai" from an older client reads as the template sets it.
    if worker_engine("ai", ai_ready=True) != "template" or worker_engine("template", ai_ready=False) != "local":
        raise RuntimeError("run choice mapping is wrong")
    if readers_summary(meta)["offline"] != 2 or recorded_engine({"handwriting": run_record(meta, "off")}) != "local":
        raise RuntimeError("reader summary or default reader is wrong")
    if dated_folder_name('Exam: "A"', datetime(2026, 1, 2, 3, 4)) != "Exam_ _A_ 2026-01-02 03.04":
        raise RuntimeError("dated folder name is wrong")
    return "per-box engines, offline only and dated folders"


def check_crypto_windows(kind: str) -> str:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    cipher = AESGCM(b"TEST" * 8)
    nonce, plain = b"TEST" * 3, b"CRATOR TEST self-test"
    assert cipher.decrypt(nonce, cipher.encrypt(nonce, plain, b"TEST"), b"TEST") == plain
    # RFC 8032 test 1: public key/signature only; no private signing material is shipped.
    public = bytes.fromhex("d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a")
    signature = bytes.fromhex(
        "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555f"
        "b8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"
    )
    Ed25519PublicKey.from_public_bytes(public).verify(signature, b"")
    if sys.platform == "win32":
        import win32crypt

        for name in ("win32job", "win32process", "win32event", "win32cred", "pythoncom", "pywintypes"):
            importlib.import_module(name)
        encrypted = win32crypt.CryptProtectData(plain, "CRATOR TEST", None, None, None, 1)
        assert win32crypt.CryptUnprotectData(encrypted, None, None, None, 1)[1] == plain
    return "AES-GCM, Ed25519; Windows native imports and DPAPI when applicable"


CHECKS: Dict[str, List[Callable[[str], str]]] = {
    "agent": [check_imports, check_processors, check_reportlab_barcodes, check_pdf_fonts, check_designs,
              check_report_graphics, check_checked_sheets, check_excel, check_zxing, check_pdfium, check_icr,
              check_correction_marks, check_offline_handwriting, check_graphics_card_part, check_handwriting_plan, check_crypto_windows],
    "runner": [check_imports, check_processors, check_excel, check_zxing, check_icr, check_correction_marks,
               check_offline_handwriting, check_graphics_card_part, check_handwriting_plan, check_crypto_windows],
}


def run(kind: str) -> Dict[str, Any]:
    if kind not in CHECKS:
        raise ValueError(f"unknown self-test kind {kind!r}")
    results = []
    for check in CHECKS[kind]:
        started = time.perf_counter()
        try:
            detail, ok = check(kind), True
        except Exception as exc:
            detail, ok = f"{type(exc).__name__}: {exc}", False
            tail = traceback.format_exc().strip().splitlines()[-3:]
            detail += " | " + " / ".join(line.strip() for line in tail)
        results.append({"check": check.__name__.replace("check_", ""), "ok": ok,
                        "ms": round((time.perf_counter() - started) * 1000), "detail": detail[:600]})
    return {"kind": kind, "frozen": is_packaged(), "platform": sys.platform,
            "ok": all(r["ok"] for r in results), "checks": results}


def main(kind: str, argv: List[str]) -> int:
    """``--self-test [report.json]``: run the checks, write the report, exit 0 when all pass."""
    report = run(kind)
    text = json.dumps(report, indent=2)
    target = argv[0] if argv else ""
    if target:
        Path(target).write_text(text, encoding="utf-8")
    else:
        try:
            print(text)
        except Exception:
            pass
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "agent", sys.argv[2:]))
