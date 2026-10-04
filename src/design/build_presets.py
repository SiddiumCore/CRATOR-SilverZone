"""Build the built-in designer templates under ``templates/library/<id>/``.

    python -m src.design.build_presets            # all presets
    python -m src.design.build_presets --out DIR  # somewhere else

Each folder gets:
    template.json   compiled engine template (crator.design = the design)
    omr_marker.jpg  the concentric marker (compile.marker_image)
    thumbnail.jpg   520 px wide page preview
    reference.jpg   the page cropped to the marker-centre frame, resized to
                    pageDimensions (the aligned sheet shown by review/drawer)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Iterable, List, Optional

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_LIBRARY = ROOT / "templates" / "library"


def build_preset(template_id: str, library_root: Optional[Path] = None) -> Path:
    import cv2

    from src.design.compile import compile_design, write_marker
    from src.design.presets import PRESETS
    from src.design.render import render_page_png, render_reference

    function, name, description = PRESETS[template_id]
    design = function()
    folder = Path(library_root or DEFAULT_LIBRARY) / template_id
    folder.mkdir(parents=True, exist_ok=True)
    document = compile_design(design, name=name, description=description, template_id=template_id,
                              reference="reference.jpg")
    temp = folder / "template.json.tmp"
    temp.write_text(json.dumps(document, indent=2, ensure_ascii=True), encoding="utf-8")  # ASCII: engine loader uses the system code page
    os.replace(temp, folder / "template.json")
    write_marker(folder / "omr_marker.jpg")
    # As the sheet prints: no dashed "LOGO" box where an image element has no picture.
    thumbnail = render_page_png(document, width=520, asset_dir=folder, placeholders=False)
    cv2.imwrite(str(folder / "thumbnail.jpg"), thumbnail, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
    reference = render_reference(document, asset_dir=folder)
    cv2.imwrite(str(folder / "reference.jpg"), reference, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
    return folder


def build_all(library_root: Optional[Path] = None, ids: Optional[Iterable[str]] = None) -> List[Path]:
    from src.design.presets import PRESETS

    return [build_preset(template_id, library_root) for template_id in (ids or PRESETS)]


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Build CRATOR built-in designer templates")
    parser.add_argument("--out", type=Path, default=DEFAULT_LIBRARY, help="library folder (default templates/library)")
    parser.add_argument("ids", nargs="*", help="preset ids (default: all)")
    args = parser.parse_args(argv)
    for folder in build_all(args.out, args.ids or None):
        print(f"built {folder}")
    return 0


if __name__ == "__main__":
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    sys.exit(main())
