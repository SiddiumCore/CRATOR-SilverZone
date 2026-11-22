"""The page -> scan matrix of every sheet of the configured batches, as the app lines a sheet up with its template
(src.generic.handwriting.snapshot_aligner). Writes <work>/data/matrices_<batch>.json ({file: [9 floats] or an error}).
Read-only on the scans. Usage: python tools/correction_model/align.py [batch ...]   (CORRECTION_WORKERS, default 8)"""
import json
import os
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sheets as q  # noqa: E402

_ALIGNER = None


def _init():
    global _ALIGNER
    import cv2

    cv2.setNumThreads(1)
    from src.generic.fields import compile_template
    from src.generic.handwriting import snapshot_aligner
    from src.generic.runner import load_template_document

    document = compile_template(load_template_document(q.TPL / "template.json"))
    (q.WORK / "tmp").mkdir(parents=True, exist_ok=True)
    _ALIGNER = snapshot_aligner(Path(tempfile.mkdtemp(prefix="al_", dir=q.WORK / "tmp")), q.TPL / "template.json", document, None)


def _align(path):
    try:
        _image, m = _ALIGNER.align(Path(path))
        return path, [float(v) for v in m.reshape(-1)]
    except Exception as exc:  # noqa: BLE001
        return path, f"{type(exc).__name__}: {exc}"[:200]


def main():
    (q.WORK / "data").mkdir(parents=True, exist_ok=True)
    for name in sys.argv[1:] or list(q.BATCHES):
        files = sorted(str(p) for p in q.BATCH_DIR[name].iterdir() if p.suffix.lower() in (".jpg", ".jpeg"))
        started = time.perf_counter()
        out = {}
        with ProcessPoolExecutor(max_workers=int(os.environ.get("CORRECTION_WORKERS", "8")), initializer=_init) as pool:
            for path, result in pool.map(_align, files, chunksize=8):
                out[Path(path).name] = result
        (q.WORK / "data" / f"matrices_{name}.json").write_bytes(json.dumps(out).encode("utf-8"))
        errors = sum(1 for v in out.values() if isinstance(v, str))
        print(f"{name}: {len(files)} sheets, {errors} not aligned, {time.perf_counter() - started:.0f} s")


if __name__ == "__main__":
    main()
