"""The Worker's small closed-schema validator, using the same bundled JSON file."""

import math
import os
import re
import sys
import json
from pathlib import Path


def resource_root() -> Path:
    if getattr(sys, "frozen", False) and getattr(sys, "_MEIPASS", None):
        # Mac's writable UI/template cache is not the canonical legal/schema
        # source; one-file Windows runners also extract into this bundle root.
        return Path(sys._MEIPASS)
    if os.environ.get("CRATOR_RESOURCE_ROOT"):
        return Path(os.environ["CRATOR_RESOURCE_ROOT"])
    if getattr(sys, "frozen", False):
        folder = Path(sys.executable).parent
        return folder / "CRATOR_Files" if (folder / "CRATOR_Files").exists() else folder
    return Path(__file__).resolve().parents[2]


SCHEMA = json.loads((resource_root() / "licensing/schema/telemetry.v1.json").read_text(encoding="utf-8"))


def resolve(schema):
    if "$ref" in schema:
        return SCHEMA["$defs"][schema["$ref"].removeprefix("#/$defs/")]
    return schema


def _compile(schema):
    schema = resolve(schema)
    kind = schema["type"]
    children = {name: _compile(child) for name, child in schema.get("properties", {}).items()}
    item = _compile(schema["items"]) if kind == "array" else None
    pattern = re.compile(schema["pattern"]) if "pattern" in schema else None

    def check(value, path):
        if kind == "object":
            if not isinstance(value, dict):
                return path
            for name in schema.get("required", []):
                if name not in value:
                    return f"{path}.{name}"
            if schema.get("additionalProperties") is False and any(name not in children for name in value):
                return f"{path}.additionalProperties"
            for name, validate in children.items():
                if name in value:
                    error = validate(value[name], f"{path}.{name}")
                    if error:
                        return error
        elif kind == "array":
            if not isinstance(value, list) or not schema.get("minItems", 0) <= len(value) <= schema.get("maxItems", math.inf):
                return path
            for index, value_item in enumerate(value):
                error = item(value_item, f"{path}[{index}]")
                if error:
                    return error
        elif kind == "string":
            # JavaScript measures UTF-16 code units.
            if not isinstance(value, str):
                return path
            units = len(value.encode("utf-16-le", errors="surrogatepass")) // 2
            if units > schema.get("maxLength", math.inf):
                return path
            if "enum" in schema and value not in schema["enum"]:
                return path
            if pattern and not pattern.search(value):
                return path
        elif kind in ("integer", "number"):
            if type(value) not in (int, float) or not math.isfinite(value):
                return path
            if kind == "integer" and value != int(value):
                return path
            if not schema.get("minimum", -math.inf) <= value <= schema.get("maximum", math.inf):
                return path
        elif kind == "boolean":
            if type(value) is not bool:
                return path
        else:
            raise ValueError("Unsupported telemetry schema type")
        return None

    return check


_validate_report = _compile(SCHEMA)


def validate_telemetry(value, path="report"):
    return _validate_report(value, path)


def numeric_fields(schema=SCHEMA, prefix=""):
    result = {}
    for name, child in resolve(schema).get("properties", {}).items():
        child = resolve(child)
        path = f"{prefix}.{name}" if prefix else name
        if child["type"] == "object":
            result.update(numeric_fields(child, path))
        elif child["type"] in ("number", "integer"):
            result[path] = child
    return result


NUMBERS = numeric_fields()


def empty_value(schema=SCHEMA):
    schema = resolve(schema)
    kind = schema["type"]
    if kind == "object":
        return {name: empty_value(child) for name, child in schema["properties"].items()}
    if kind == "array":
        return []
    if kind in ("number", "integer"):
        return schema.get("minimum", 0)
    if kind == "boolean":
        return False
    return schema.get("enum", [""])[0]
