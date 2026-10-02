"""Regenerate the built-in "Silverzone Olympiad" template folder.

The bubble geometry is copied exactly from the original production template
(templates/main/template.json), so detection is unchanged. The page-wide,
content-guessing barcode reader is replaced by three drawn zones, and the
contact band becomes one Gemini handwriting zone with four outputs.

The reference image is the marker-aligned page of inputs/Input_2.jpeg with the
handwritten contact details blurred (the owner asked that student/school
details never ship in template images). Run from the repository root:

    python -m src.tools.make_silverzone_builtin
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[2]
TARGET = ROOT / "templates" / "library" / "silverzone-olympiad"

QUESTION_BLOCKS = [(61, 1), (305, 11), (551, 21), (796, 31), (1038, 41)]
BLUR_RECTS = [  # page px: handwritten contact boxes
    (312, 1608, 478, 64),
    (912, 1608, 328, 66),
    (120, 1668, 478, 68),
    (846, 1668, 394, 70),
]


def build_document() -> dict:
    fields = []
    for origin_x, start in QUESTION_BLOCKS:
        fields.append(
            {
                "id": f"q{start}_{start + 9}",
                "kind": "mcq",
                "name": f"Questions {start}-{start + 9}",
                "origin": [origin_x, 955],
                "bubble": [47, 47],
                "rows": 10,
                "cols": 4,
                "rowGap": 57,
                "colGap": 48,
                "axis": "rows",
                "values": ["A", "B", "C", "D"],
                "labels": {"prefix": "F", "start": start, "step": 1, "pad": 3},
                "role": "question",
            }
        )
    choices = [
        ("test_p1", "Test P1", [80, 727], ["A", "B", "C"], 57, "set"),
        ("test_p2", "Test P2", [185, 727], ["A", "B", "C"], 57, "info"),
        ("stream_ios", "Stream IOS", [529, 727], ["PCB", "PCM"], 56, "info"),
        ("stream_iio", "Stream IIO", [910, 727], ["IP", "CS"], 56, "info"),
        ("absent", "Absent", [1096, 727], ["1"], 0, "info"),
    ]
    for field_id, label, origin, values, gap, role in choices:
        fields.append(
            {
                "id": field_id,
                "kind": "choice",
                "name": label,
                "origin": origin,
                "bubble": [47, 47],
                "rows": len(values),
                "cols": 1,
                "rowGap": gap,
                "colGap": 100,
                "axis": "cols",
                "values": values,
                "labels": [label],
                "role": role,
            }
        )
    zones = [
        # Optional: sheets printed without barcodes were always valid (blank cells).
        {"id": "bc_subject", "kind": "barcode", "name": "Subject S Code", "rect": [20, 500, 330, 84], "symbology": "code39", "required": False},
        {"id": "bc_paper", "kind": "barcode", "name": "Paper Type", "rect": [955, 328, 270, 82], "symbology": "code39", "required": False},
        {"id": "bc_class", "kind": "barcode", "name": "Class S No", "rect": [885, 500, 335, 84], "symbology": "code39", "required": False},
        {
            "id": "hw_contact",
            "kind": "handwriting",
            "name": "Contact details",
            "rect": [15, 1540, 1210, 210],
            "engine": "gemini",
            "outputs": [
                {"name": "Parent_Name", "hint": "the parent's (mother's or father's) name"},
                {"name": "Mobile_No", "hint": "the mobile number, digits only, keep any leading zero or +"},
                {"name": "Email", "hint": "the email address"},
                {"name": "Whatsapp_Username", "hint": "the WhatsApp username without the printed @"},
            ],
        },
    ]
    columns = [f"F{number:03d}" for number in range(1, 51)]
    columns += ["Test P1", "Test P2", "Stream IOS", "Stream IIO", "Absent"]
    columns += ["Subject S Code", "Paper Type", "Class S No"]
    columns += ["Parent_Name", "Mobile_No", "Email", "Whatsapp_Username"]
    return {
        "pageDimensions": [1240, 1760],
        "bubbleDimensions": [47, 47],
        "fieldBlocks": {},
        "preProcessors": [
            {
                "name": "CropOnMarkers",
                "options": {"relativePath": "omr_marker.jpg", "sheetToMarkerWidthRatio": 18},
            }
        ],
        "emptyValue": "",
        # Kept for the standalone contact workflow of older callers.
        "infoExtraction": {"region": {"x": 15, "y": 1540, "width": 1210, "height": 210}},
        "crator": {
            "schema": 2,
            "name": "Silverzone Olympiad",
            "description": "Silverzone olympiad answer sheet: 50 questions (A-D), test paper type, streams, absent flag, three Code 39 barcodes and the handwritten contact band.",
            "source": "drawer",
            "validation": "legacy",
            "processing": {"width": 666, "height": 820},
            "reference": "reference.jpg",
            "fields": fields,
            "zones": zones,
            "columns": columns,
        },
    }


def build_reference(document: dict) -> "cv2.Mat":
    from src.generic import geometry
    from src.template import Template
    from src.utils.parsing import open_config_with_defaults

    config = open_config_with_defaults(ROOT / "templates" / "config.json")
    template = Template(ROOT / "templates" / "main" / "template.json", config)
    color = cv2.imread(str(ROOT / "inputs" / "Input_2.jpeg"), cv2.IMREAD_COLOR)
    gray = cv2.cvtColor(color, cv2.COLOR_BGR2GRAY)
    context: dict = {}
    template.image_instance_ops.apply_preprocessors("Input_2.jpeg", gray, template, context)
    page = geometry.original_to_page(context["matrix"], context["aligned_shape"], document["pageDimensions"])
    aligned = geometry.aligned_page_image(color, geometry.invert(page), document["pageDimensions"])
    for x, y, w, h in BLUR_RECTS:
        region = aligned[y : y + h, x : x + w]
        small = cv2.resize(region, (max(1, w // 18), max(1, h // 18)), interpolation=cv2.INTER_AREA)
        region[:] = cv2.GaussianBlur(cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR), (0, 0), 6)
    return aligned


def main() -> None:
    from src.generic.fields import compile_template
    from src.generic.thumbnails import render_thumbnail

    TARGET.mkdir(parents=True, exist_ok=True)
    document = compile_template(build_document())
    document["crator"]["id"] = TARGET.name
    (TARGET / "template.json").write_text(json.dumps(document, indent=2, ensure_ascii=False), encoding="utf-8")
    shutil.copyfile(ROOT / "templates" / "main" / "omr_marker.jpg", TARGET / "omr_marker.jpg")
    reference = build_reference(document)
    cv2.imwrite(str(TARGET / "reference.jpg"), reference, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
    render_thumbnail(TARGET)
    print(f"Wrote {TARGET}")


if __name__ == "__main__":
    main()
