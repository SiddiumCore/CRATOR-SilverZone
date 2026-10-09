"""Inventory final payload bytes, then sign with sign_release.py --manifest."""

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.licensing.integrity import INTEGRITY_PATH, MAX_BYTES, hash_file, payload_files, validate_inventory

RUNTIME_DIRS = {"agent_work", "outputs", "results", "logs", "licence", "usage", "cache", "settings", "updates"}
RUNTIME_FILES = {"current.json", "update-state.json", "install.json"}


def runtime_written(relative):
    parts = relative.casefold().split("/")
    return (
        parts[0] in RUNTIME_DIRS or parts[0] in RUNTIME_FILES
        or relative.casefold() in {INTEGRITY_PATH.casefold(), (INTEGRITY_PATH + ".sig").casefold()}
        or parts[-1] == "gemini_config.json" or parts[-1].startswith("crator.log")
    )


def build_integrity(root: Path, version: str, build: str, kid: str) -> Path:
    root = Path(root).absolute()
    files = []
    for path in payload_files(root):
        relative = path.relative_to(root).as_posix()
        if not runtime_written(relative):
            files.append({"path": relative, "size": path.stat().st_size, "sha256": hash_file(path)})
    files.sort(key=lambda item: item["path"])
    data = validate_inventory({"v": 1, "kid": kid, "version": version, "build": build, "files": files})
    raw = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if len(raw) > MAX_BYTES:
        raise ValueError("Integrity inventory exceeds its size limit")
    target = root / INTEGRITY_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    return target


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--payload", type=Path, required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--build-id", required=True)
    parser.add_argument("--kid", required=True)
    args = parser.parse_args(argv)
    try:
        target = build_integrity(args.payload, args.version, args.build_id, args.kid)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(target)


if __name__ == "__main__":
    main()
