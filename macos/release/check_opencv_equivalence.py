"""Prove that the FFmpeg-free OpenCV build reads exactly like the PyPI wheel (macos/release/build_opencv.sh).

    python macos/release/check_opencv_equivalence.py --reference <python with PyPI cv2> \
        --candidate <python with the built cv2> --images <folder> [--images <folder> ...] --out <report.json>

For every image it compares the SHA-256 of the decoded pixels for each way CRATOR reads (grayscale,
colour, unchanged, the reduced JPEG modes) and of the encoded bytes for each way it writes (JPEG at the
qualities CRATOR uses, PNG, WebP). Then the caller compares whole reading results (mac_gates samples).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

EXTENSIONS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".webp"}


def worker(paths: list[str]) -> dict:
    import cv2
    import numpy as np

    flags = {name: getattr(cv2, name) for name in (
        "IMREAD_GRAYSCALE", "IMREAD_COLOR", "IMREAD_UNCHANGED", "IMREAD_ANYCOLOR",
        "IMREAD_REDUCED_GRAYSCALE_2", "IMREAD_REDUCED_GRAYSCALE_4", "IMREAD_REDUCED_COLOR_2")}
    result = {"cv2": cv2.__version__, "ffmpeg": "FFMPEG:                      YES" in cv2.getBuildInformation(), "images": {}}
    for index, path in enumerate(paths):
        data = np.fromfile(path, dtype=np.uint8)
        entry = {}
        for name, flag in flags.items():
            image = cv2.imdecode(data, flag)
            entry[name] = None if image is None else hashlib.sha256(
                image.tobytes() + str(image.shape).encode() + str(image.dtype).encode()).hexdigest()
        if index % 25 == 0:  # encoders on a spread of images (they are slower)
            gray = cv2.imdecode(data, cv2.IMREAD_GRAYSCALE)
            colour = cv2.imdecode(data, cv2.IMREAD_COLOR)
            for label, image, extension, params in (
                ("jpg90", colour, ".jpg", [cv2.IMWRITE_JPEG_QUALITY, 90]),
                ("jpg75", gray, ".jpg", [cv2.IMWRITE_JPEG_QUALITY, 75]),
                ("png3", gray, ".png", [cv2.IMWRITE_PNG_COMPRESSION, 3]),
                ("webp80", colour, ".webp", [cv2.IMWRITE_WEBP_QUALITY, 80]),
            ):
                if image is not None:
                    ok, encoded = cv2.imencode(extension, image, params)
                    entry[label] = hashlib.sha256(encoded.tobytes()).hexdigest() if ok else None
        result["images"][path] = entry
    return result


def run(python: str, paths: list[str]) -> dict:
    completed = subprocess.run([python, "-I", __file__, "--worker"], input=json.dumps(paths), capture_output=True,
                               text=True, check=True)
    return json.loads(completed.stdout)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--reference")
    parser.add_argument("--candidate")
    parser.add_argument("--images", type=Path, action="append", default=[])
    parser.add_argument("--out", type=Path)
    options = parser.parse_args(argv)
    if options.worker:
        print(json.dumps(worker(json.loads(sys.stdin.read()))))
        return 0
    paths = sorted(str(p) for folder in options.images for p in folder.rglob("*")
                   if p.is_file() and p.suffix.lower() in EXTENSIONS and not p.name.startswith("._"))
    reference, candidate = run(options.reference, paths), run(options.candidate, paths)
    differences = [path for path in paths if reference["images"][path] != candidate["images"][path]]
    report = {"images": len(paths), "reference": {"cv2": reference["cv2"], "ffmpeg": reference["ffmpeg"]},
              "candidate": {"cv2": candidate["cv2"], "ffmpeg": candidate["ffmpeg"]},
              "decodeModes": 7, "encodedSamples": sum(1 for e in candidate["images"].values() if "jpg90" in e),
              "identical": not differences, "differences": differences[:50]}
    if options.out:
        options.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "differences"}, indent=2))
    if differences:
        print(f"{len(differences)} images differ, first: {differences[0]}")
    return 0 if not differences and not candidate["ffmpeg"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
