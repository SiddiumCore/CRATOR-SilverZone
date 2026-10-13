"""The app fills its legal texts with the website's business details (tools/sync_legal.mjs keeps them in step)."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAMES = ("privacy", "terms", "refund", "contact")


def test_app_legal_copies_and_values_match_the_shared_sources():
    config = json.loads((ROOT / "website/config.json").read_text(encoding="utf-8"))
    known = {**config["placeholders"], "PRICE_INR": config["PRICE_INR"], "PRICE_USD": config["PRICE_USD"]}
    used = set()
    for name in NAMES:
        shared = (ROOT / "legal" / f"{name}.md").read_text(encoding="utf-8")
        assert (ROOT / "web/src/legal" / f"{name}.md").read_text(encoding="utf-8") == shared, name
        used.update(re.findall(r"\{\{([A-Z0-9_]+)\}\}", shared))
    expected = {key: known[key] for key in sorted(used)
                if isinstance(known.get(key), str) and known[key].strip() and "{{" not in known[key]}
    assert json.loads((ROOT / "web/src/legal/values.json").read_text(encoding="utf-8")) == expected, \
        "run: node tools/sync_legal.mjs"
