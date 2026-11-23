"""A batch for the tests of AI's verdict on the correction window (ADR-066), made here the same way every time: its
pictures, its record (the bubble reading's check), its template (a contact box and a correction window set to AI).
Also used, with int-250's code, to make tests/fixtures/ai_correction_contact_lines.json (the contact requests before
ADR-066)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

import cv2
import numpy as np

from src.generic import ai_batch
from src.generic.fields import normalize_crator
from src.generic.runner import scan_fingerprint
from test_ai_batch import BAND

PAGE = [1300, 1700]
WINDOW = {"id": "z_printed", "kind": "correction", "name": "Printed details", "rect": [0, 86, 1290, 378],
          "printBoxes": [{"name": "Name", "rect": [20, 200, 640, 50]}, {"name": "Class", "rect": [20, 290, 120, 50]}], "ai": True}
CONTACT = ["Parent_Name", "Mobile_Number", "Email_ID"]
READINGS = [
    {"Parent_Name": "ZORVIK", "Mobile_Number": "7012345648", "Email_ID": "zorvik@gmail.com"},
    {"Parent_Name": "TELMAR", "Mobile_Number": "9876543210", "Email_ID": "telmar@gmail.com"},
    {"Parent_Name": "QUANEL", "Mobile_Number": "9876543211", "Email_ID": "quanel@gmail.com"},
    {"Parent_Name": "VORANE", "Mobile_Number": "9123456789", "Email_ID": "vorane@gmail.com"},
]
# What the bubble reading recorded: the local check's verdict and the finder's (a mark of the size floor).
LOCAL = [("clean", True), ("marked", True), ("clean", False), ("clean", True)]
YES = {"kind": "written", "correction": True, "fields": ["name"]}
NO = {"kind": "none", "correction": False, "fields": []}


def _page(index: int) -> np.ndarray:
    """A sheet of its own (made here, the same bytes every time): red labels, black print, a contact box."""
    page = np.full((PAGE[1], PAGE[0], 3), 246, np.uint8)
    font = cv2.FONT_HERSHEY_DUPLEX
    cv2.putText(page, "SCHOOL", (24, 130), font, 0.7, (40, 40, 210), 2, cv2.LINE_AA)
    cv2.putText(page, f"ORVENTA HALL {index}", (24, 180), font, 1.0, (25, 25, 25), 2, cv2.LINE_AA)
    cv2.putText(page, f"KESTRA MOLVANE {index}", (24, 240), font, 1.0, (25, 25, 25), 2, cv2.LINE_AA)
    cv2.putText(page, "CLASS 7", (24, 330), font, 0.9, (25, 25, 25), 2, cv2.LINE_AA)
    cv2.rectangle(page, (14, 1482), (1290, 1650), (60, 60, 60), 2)
    cv2.putText(page, f"PARENT {index}", (320, 1530), cv2.FONT_HERSHEY_SCRIPT_SIMPLEX, 1.2, (120, 60, 20), 2, cv2.LINE_AA)
    if index % 2:
        cv2.line(page, (400, 300), (700, 312), (200, 80, 30), 3)  # blue pen under the name
    return page


def _seed(root: Path, readings=READINGS, local=LOCAL, window=WINDOW, turned=(), suffix=".jpg", flag=True) -> Path:
    """A batch read offline, the bubble reading's check recorded (verdict and finder), result files written."""
    from src.generic import export

    out = root / "results"
    record = out / ".crator"
    (record / "template").mkdir(parents=True)
    inputs = root / "inputs"
    inputs.mkdir(exist_ok=True)
    zones = [dict(BAND)] + ([dict(window)] if window else [])
    meta = normalize_crator({"fields": [], "zones": zones}, PAGE)
    summary = {
        "format": 1, "app": "CRATOR", "created": "2026-11-23T10:00:00+00:00", "templateName": "Window", "templateId": "window",
        "inputDir": str(inputs), "outputDir": str(out), "columns": list(CONTACT), "pageDimensions": PAGE,
        "counts": {"total": len(readings), "ok": len(readings), "review": 0, "error": 0},
        "handwriting": {"choice": "local", "engine": "local", "offline": ["Contact details"], "ai": [], "skipped": [], "aiReadOffline": ["Contact details"]},
    }
    (record / "run.json").write_text(json.dumps(summary), encoding="utf-8")
    (record / "template" / "template.json").write_text(json.dumps({"pageDimensions": PAGE, "crator": meta}), encoding="utf-8")
    sheets, rows = [], []
    for index, values in enumerate(readings):
        path = inputs / f"S{index}{suffix}"
        image = _page(index)
        matrix = np.eye(3)
        if index in turned:  # scanned upside down: the run's matrix holds the turn (ADR-063)
            image = cv2.rotate(image, cv2.ROTATE_180)
            matrix = np.array([[-1.0, 0.0, PAGE[0] - 1.0], [0.0, -1.0, PAGE[1] - 1.0], [0.0, 0.0, 1.0]])
        cv2.imwrite(str(path), image)
        state, flagged = local[index]
        row = {"i": index, "file": path.name, "rel": path.name, "path": str(path), "folder": "inputs", "status": "ok", "issues": [],
               "values": {column: "" for column in CONTACT}, "M": [float(v) for v in matrix.reshape(9)], "scan": scan_fingerprint(path),
               "printedCheck": state}
        if flag:
            row["printedFlag"] = flagged
        if index in turned:
            row["turned"] = 1
        sheets.append(row)
        rows.append({"path": str(path), "rel": path.name, "values": dict(values), "uncertain": [], "crossed": [], "error": ""})
    (record / "sheets.jsonl").write_text("".join(json.dumps(row) + "\n" for row in sheets), encoding="utf-8")
    (record / "handwriting.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    export.build_outputs(out, formats=["csv"])
    return out


def _pack(out: Path, batch_dir: Path) -> Dict[str, Any]:
    """The Google batch's packing, in this process (the worker calls this; real crops of real pictures)."""
    from src.generic.fields import compile_template
    from src.generic.runner import load_template_document

    template = out / ".crator" / "template" / "template.json"
    document = compile_template(load_template_document(template))
    return ai_batch.prepare_batch(out / ".crator", template, document, 1, None, out / ".crator" / "sheets.jsonl", batch_dir)
