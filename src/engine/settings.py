"""Reading settings of CRATOR's sheet engine (a template folder's config.json).

A ``Settings`` object is a nested dict with attribute access, so both
``settings.dimensions.processing_width`` and ``settings["light_marks"]`` work.
Values come from ``DEFAULTS``, then a config.json (the same keys, any subset),
then the template (its processing size and Light marks level; see
``src.generic.runner.build_tuning_config``).
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Dict, Mapping, Optional

DEFAULTS: Dict[str, Dict[str, Any]] = {
    # Every scan is resized to the processing size before it is straightened.
    "dimensions": {
        "processing_width": 666,
        "processing_height": 820,
    },
    # How a bubble's average darkness is split into marked / not marked.
    "threshold_params": {
        "MIN_JUMP": 15,  # smallest gap in darkness that separates marked from unmarked
        "CONFIDENT_SURPLUS": 3,  # a question's own gap is trusted when it is this much larger
        "MIN_GAP": 15,  # questions with 1-2 options: spread needed to use their own mean
        "PAGE_TYPE_FOR_THRESHOLD": "white",  # "white" paper (threshold 200 if no gap) or "black" (100)
    },
    # Centre-ink look, used only when the darkness finds no mark in a question:
    # thin slashes, crosses and loops.
    "stroke_params": {
        "DARK_PIXEL_THRESHOLD": 180,
        "MIN_INK_RATIO": 0.04,
        "MIN_CONTRAST": 0.03,
        "INNER_MARGIN_RATIO": 0.22,
    },
    # The template's Light marks level (off for Standard): a second look at
    # questions still blank, counting ink at least INK_DROP darker than the
    # question's own paper.
    "light_marks": {
        "enabled": False,
        "INK_DROP": 45,
        "MIN_INK_RATIO": 0.03,
        "MIN_CONTRAST": 0.03,
        "INNER_MARGIN_RATIO": 0.2,
    },
    "second_mark": {"MODE": "strong", "SINGLE_LABELS": []},
    # Read each bubble on the disc of this share of its box (0: the whole box). Set for drawer templates,
    # whose boxes are about 1.4x the printed circle (src/engine/marks.py DISC_MARGIN_SCALE; 4 November 2026).
    "reading": {"DISC": 0.0},
}
# Older config files may also carry display sizes, GAMMA_LOW, JUMP_DELTA,
# "alignment_params" and "outputs" (debug windows, block shifting, image
# stacks): accepted and checked (LIMITS), but no longer used.

# ``light_marks`` values for each Light marks level of a template
# (src/generic/fields.py LIGHT_MARK_LEVELS; Standard leaves it off).
# Measured on synthetic marks and real scans (ADR-019).
LIGHT_MARK_LEVELS: Dict[str, Dict[str, float]] = {
    "sensitive": {"INK_DROP": 45, "MIN_INK_RATIO": 0.03, "MIN_CONTRAST": 0.03, "INNER_MARGIN_RATIO": 0.2},
    "very-sensitive": {"INK_DROP": 35, "MIN_INK_RATIO": 0.03, "MIN_CONTRAST": 0.03, "INNER_MARGIN_RATIO": 0.2},
}

# What a config.json may contain: section -> key -> (kind, lowest, highest).
# "int" and "number" are checked against the range; "bool" and "page" (white/black) by value.
LIMITS: Dict[str, Dict[str, tuple]] = {
    "second_mark": {"MODE": ("second", None, None), "SINGLE_LABELS": ("labels", None, None)},
    "reading": {"DISC": ("number", 0, 0.5)},
    "dimensions": {key: ("int", 1, None) for key in ("processing_width", "processing_height", "display_width", "display_height")},
    "threshold_params": {
        "GAMMA_LOW": ("number", 0, 1),
        "MIN_GAP": ("int", 10, 100),
        "MIN_JUMP": ("int", 10, 100),
        "CONFIDENT_SURPLUS": ("int", 0, 20),
        "JUMP_DELTA": ("int", 10, 100),
        "PAGE_TYPE_FOR_THRESHOLD": ("page", None, None),
    },
    "stroke_params": {
        "DARK_PIXEL_THRESHOLD": ("number", 1, 255),
        "MIN_INK_RATIO": ("number", 0, 1),
        "MIN_CONTRAST": ("number", 0, 1),
        "INNER_MARGIN_RATIO": ("number", 0, 0.45),
    },
    "light_marks": {
        "enabled": ("bool", None, None),
        "INK_DROP": ("number", 1, 255),
        "MIN_INK_RATIO": ("number", 0, 1),
        "MIN_CONTRAST": ("number", 0, 1),
        "INNER_MARGIN_RATIO": ("number", 0, 0.45),
    },
    "alignment_params": {
        "auto_align": ("bool", None, None),
        "match_col": ("int", 0, 10),
        "max_steps": ("int", 1, 100),
        "stride": ("int", 1, 10),
        "thickness": ("int", 1, 10),
    },
    "outputs": {
        "show_image_level": ("int", 0, 6),
        "save_image_level": ("int", 0, 6),
        "save_detections": ("bool", None, None),
        "filter_out_multimarked_files": ("bool", None, None),
    },
}


class SettingsError(ValueError):
    """A config.json that cannot be used."""


class Settings(dict):
    """Nested settings with attribute access (missing keys raise AttributeError)."""

    def __init__(self, values: Optional[Mapping[str, Any]] = None) -> None:
        super().__init__()
        for key, value in (values or {}).items():
            self[key] = value

    def __setitem__(self, key: str, value: Any) -> None:
        if isinstance(value, Mapping) and not isinstance(value, Settings):
            value = Settings(value)
        super().__setitem__(key, value)

    def __getattr__(self, name: str) -> Any:
        try:
            return self[name]
        except KeyError:
            raise AttributeError(name) from None

    def __setattr__(self, name: str, value: Any) -> None:
        self[name] = value

    def to_dict(self) -> Dict[str, Any]:
        return {key: value.to_dict() if isinstance(value, Settings) else copy.deepcopy(value) for key, value in self.items()}

    def copy(self) -> "Settings":  # type: ignore[override]
        return Settings(self.to_dict())


def _merge(base: Dict[str, Any], extra: Mapping[str, Any]) -> Dict[str, Any]:
    """``extra`` over ``base``: nested sections merge key by key, anything else is replaced."""
    for key, value in extra.items():
        if isinstance(value, Mapping) and isinstance(base.get(key), dict):
            _merge(base[key], value)
        else:
            base[key] = copy.deepcopy(value)
    return base


def default_settings() -> Settings:
    return Settings(copy.deepcopy(DEFAULTS))


def _value_problem(value: Any, kind: str, lowest: Any, highest: Any) -> str:
    if kind == "second":
        return "" if value in ("decide", "ignore", "strong", "always") else "must be decide, ignore, strong or always"
    if kind == "labels":
        return "" if isinstance(value, list) and all(isinstance(label, str) for label in value) else "must be a list of labels"
    if kind == "bool":
        return "" if isinstance(value, bool) else "must be true or false"
    if kind == "page":
        return "" if value in ("white", "black") else 'must be "white" or "black"'
    number = isinstance(value, (int, float)) and not isinstance(value, bool)
    if not number or (kind == "int" and not float(value).is_integer()):
        return "must be a whole number" if kind == "int" else "must be a number"
    if lowest is not None and value < lowest:
        return f"must be at least {lowest}"
    if highest is not None and value > highest:
        return f"must be at most {highest}"
    return ""


def _check(values: Dict[str, Any], source: str) -> None:
    problems = []
    for section, content in values.items():
        if section not in LIMITS:
            problems.append(f"'{section}' is not a setting")
            continue
        if not isinstance(content, dict):
            problems.append(f"'{section}' must be an object")
            continue
        for key, value in content.items():
            if key not in LIMITS[section]:
                problems.append(f"'{section}.{key}' is not a setting")
                continue
            problem = _value_problem(value, *LIMITS[section][key])
            if problem:
                problems.append(f"'{section}.{key}' {problem}")
    if problems:
        raise SettingsError(f"The settings file {source} cannot be used: " + "; ".join(problems))


def load_settings(path: Optional[Path] = None) -> Settings:
    """``DEFAULTS`` with a config.json over them (``path`` None: the defaults only)."""
    values = copy.deepcopy(DEFAULTS)
    if path is not None:
        try:
            loaded = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as exc:
            raise SettingsError(f"The settings file {path} could not be read: {exc}") from None
        if not isinstance(loaded, dict):
            raise SettingsError(f"The settings file {path} must contain a JSON object")
        _merge(values, loaded)
        _check(values, str(path))
    return Settings(values)
