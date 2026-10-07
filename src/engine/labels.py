"""Field labels of a template: ranges like ``q1..20``, column order, field types."""

from __future__ import annotations

import re
from typing import Dict, Iterable, List, Sequence


class TemplateError(ValueError):
    """A template the engine cannot use (the message says what to fix)."""


# Built-in option sets a field block can name instead of listing its
# options ("fieldType"). The names are part of the template file format.
FIELD_TYPES: Dict[str, Dict[str, object]] = {
    "QTYPE_INT": {"bubbleValues": [str(digit) for digit in range(10)], "direction": "vertical"},
    "QTYPE_INT_FROM_1": {"bubbleValues": [str(digit) for digit in range(1, 10)] + ["0"], "direction": "vertical"},
    "QTYPE_MCQ4": {"bubbleValues": ["A", "B", "C", "D"], "direction": "horizontal"},
    "QTYPE_MCQ5": {"bubbleValues": ["A", "B", "C", "D", "E"], "direction": "horizontal"},
    # CRATOR's Silverzone sheets
    "QTYPE_PAPER_TYPE_1": {"bubbleValues": ["A", "B", "C"], "direction": "vertical"},
    "QTYPE_PAPER_TYPE_2": {"bubbleValues": ["A", "B", "C"], "direction": "vertical"},
    "QTYPE_Stream_IOS": {"bubbleValues": ["PCB", "PCM"], "direction": "vertical"},
    "QTYPE_Stream_IIO": {"bubbleValues": ["IP", "CS"], "direction": "vertical"},
    "QTYPE_Absent": {"bubbleValues": ["1"], "direction": "vertical"},
}

# A label is either plain text without dots, or a range: a prefix without
# digits, a first number, two or three dots and a last number ("q1..20").
_RANGE = re.compile(r"(?P<prefix>[^.\d]+)(?P<first>\d+)\.{2,3}(?P<last>\d+)")
LABEL_PATTERN = re.compile(r"^(?:[^.]+|[^.\d]+\d+\.{2,3}\d+)$")


def expand_label(spec: str) -> List[str]:
    """``"q1..3"`` -> ``["q1", "q2", "q3"]``; a plain label stays as it is."""
    if "." not in spec:
        return [spec]
    found = _RANGE.fullmatch(spec)
    if found is None:
        raise TemplateError(f"'{spec}' is not a label or a label range (write a range like q1..20)")
    first, last = int(found["first"]), int(found["last"])
    if first >= last:
        raise TemplateError(f"In the label range '{spec}' the first number ({first}) must be smaller than the last ({last})")
    return [f"{found['prefix']}{number}" for number in range(first, last + 1)]


def expand_labels(where: str, specs: Iterable[str]) -> List[str]:
    """All labels of ``specs`` in order; two specs may not produce the same label."""
    labels: List[str] = []
    seen: set = set()
    for spec in specs:
        produced = expand_label(spec)
        repeated = seen.intersection(produced)
        if repeated:
            raise TemplateError(f"{where}: '{spec}' repeats label(s) already listed: {sorted(repeated)}")
        seen.update(produced)
        labels.extend(produced)
    return labels


_FIRST_WORD = re.compile(r"([^\d]+)(\d*)")


def column_order(label: str) -> list:
    """Sort key putting q2 before q10: the first non-digit part, then the number after it."""
    found = _FIRST_WORD.search(label)
    if found is None:  # only digits
        return ["", int(label)]
    return [found.group(1), int(found.group(2)) if found.group(2) else 0]


def sorted_columns(labels: Sequence[str]) -> List[str]:
    return sorted(labels, key=column_order)
