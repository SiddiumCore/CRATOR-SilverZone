"""Write build metadata for a later release build (not called by builds yet)."""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def _identifier(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", value):
        raise argparse.ArgumentTypeError("Use 1 to 128 letters, digits, dots, underscores or hyphens, starting with a letter or digit.")
    return value


def _release_date(value: str) -> str:
    try:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError
        date.fromisoformat(value)
    except ValueError:
        raise argparse.ArgumentTypeError("Use a valid release date in YYYY-MM-DD form.") from None
    return value


def main(argv=None, *, target: Path = ROOT / "src" / "build_info.py") -> int:
    parser = argparse.ArgumentParser(description="Write CRATOR build metadata.")
    parser.add_argument("--licensing", required=True, choices=("off", "enforce"))
    parser.add_argument("--channel", required=True, type=_identifier)
    parser.add_argument("--build-id", required=True, type=_identifier)
    parser.add_argument("--release-date", required=True, type=_release_date)
    parser.add_argument("--entitlement", required=True, choices=("free", "paid"))
    args = parser.parse_args(argv)
    source = (ROOT / "src" / "build_info.py").read_text(encoding="utf-8")
    for name, value in (("LICENSING", args.licensing), ("CHANNEL", args.channel),
                        ("BUILD_ID", args.build_id), ("RELEASE_DATE", args.release_date),
                        ("ENTITLEMENT", args.entitlement)):
        source, count = re.subn(rf"^{name} = .*?$", f"{name} = {value!r}", source, flags=re.MULTILINE)
        if count != 1:
            raise ValueError(f"Expected one {name} constant in build_info.py")
    Path(target).write_text(source, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
