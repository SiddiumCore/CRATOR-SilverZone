"""Barcode and QR encoders for the designer.

Bars are returned as intervals in *module units* so the renderer can scale a
symbol to any width and draw it directly as filled rectangles (much faster
than reportlab's widget/Drawing path, and pixel-exact).

* Code 128  - reportlab's encoder (automatic A/B/C code-set switching).
* Code 39   - reportlab's encoder, no check character, wide:narrow = 2.5.
* EAN-13    - encoded here (12 digits + computed check, or 13 digits verified).
* QR        - reportlab's qrencoder (auto version, chosen error level).
"""

from __future__ import annotations

from functools import lru_cache
from typing import Dict, List, Optional, Sequence, Tuple

MIN_MODULE = 0.19  # mm, narrowest bar printers + scanners handle reliably
MAX_MODULE = 0.50  # mm, fatter bars only add robustness when the box allows
HR_TEXT_H = 3.4  # mm reserved under the bars for human-readable text
CODE39_RATIO = 2.5
QUIET_MODULES = {"code128": 10, "code39": 10, "ean13": 11}
RECOMMENDED_MODULE = {"code128": 0.30, "code39": 0.33, "ean13": 0.37}  # reliable on blurred 200 dpi scans

_CODE39_CHARS = set("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-. $/+%")

_EAN_L = ["0001101", "0011001", "0010011", "0111101", "0100011", "0110001", "0101111", "0111011", "0110111", "0001011"]
_EAN_G = ["0100111", "0110011", "0011011", "0100001", "0011101", "0111001", "0000101", "0010001", "0001001", "0010111"]
_EAN_R = ["1110010", "1100110", "1101100", "1000010", "1011100", "1001110", "1010000", "1000100", "1001000", "1110100"]
_EAN_PARITY = ["LLLLLL", "LLGLGG", "LLGGLG", "LLGGGL", "LGLLGG", "LGGLLG", "LGGGLL", "LGLGLG", "LGLGGL", "LGGLGL"]


class SymbolError(ValueError):
    pass


def ean13_check_digit(digits12: str) -> str:
    total = sum(int(ch) * (1 if index % 2 == 0 else 3) for index, ch in enumerate(digits12))
    return str((10 - total % 10) % 10)


def ean13_full(value: str) -> str:
    """The 13-digit EAN for a 12- or 13-digit input (raises SymbolError)."""
    text = str(value).strip()
    if not text.isdigit() or len(text) not in (12, 13):
        raise SymbolError(f"EAN-13 needs 12 or 13 digits, got '{text}'")
    check = ean13_check_digit(text[:12])
    if len(text) == 13 and text[12] != check:
        raise SymbolError(f"EAN-13 '{text}' has a wrong check digit (expected {check})")
    return text[:12] + check


def validate_value(symbology: str, value: str) -> Optional[str]:
    """A human-readable problem with encoding ``value``, or None."""
    text = str(value)
    if text == "":
        return "Barcode value is empty"
    if symbology == "ean13":
        try:
            ean13_full(text)
        except SymbolError as exc:
            return str(exc)
        return None
    if symbology == "code39":
        bad = sorted({ch for ch in text.upper() if ch not in _CODE39_CHARS})
        if bad:
            return f"Code 39 cannot encode {''.join(bad)!r} in '{text}' (use A-Z, 0-9, - . $ / + % space)"
        return None
    if symbology == "code128":
        bad = sorted({ch for ch in text if ord(ch) > 127})
        if bad:
            return f"Code 128 cannot encode non-ASCII characters {''.join(bad)!r} in '{text}'"
        return None
    return f"Unknown symbology '{symbology}'"


def expected_text(symbology: str, value: str) -> str:
    """The text a scanner returns for ``value`` (EAN-13 gains its check digit)."""
    if symbology == "ean13":
        return ean13_full(value)
    if symbology == "code39":
        return str(value).upper()
    return str(value)


@lru_cache(maxsize=4096)
def barcode_bars(symbology: str, value: str) -> Tuple[Tuple[Tuple[float, float, bool], ...], float]:
    """Bars as ``((start, width, is_guard), ...)`` in module units, plus total modules."""
    problem = validate_value(symbology, value)
    if problem:
        raise SymbolError(problem)
    bars: List[Tuple[float, float, bool]] = []
    if symbology == "ean13":
        full = ean13_full(value)
        first, left, right = int(full[0]), full[1:7], full[7:]
        pattern = "101"
        guard = [True] * 3
        for index, ch in enumerate(left):
            code = _EAN_L[int(ch)] if _EAN_PARITY[first][index] == "L" else _EAN_G[int(ch)]
            pattern += code
            guard += [False] * 7
        pattern += "01010"
        guard += [True] * 5
        for ch in right:
            pattern += _EAN_R[int(ch)]
            guard += [False] * 7
        pattern += "101"
        guard += [True] * 3
        position = 0
        while position < len(pattern):
            if pattern[position] == "1":
                end = position
                while end < len(pattern) and pattern[end] == "1":
                    end += 1
                bars.append((float(position), float(end - position), guard[position]))
                position = end
            else:
                position += 1
        return tuple(bars), float(len(pattern))
    if symbology == "code128":
        from reportlab.graphics.barcode.code128 import Code128

        code = Code128(str(value), barWidth=1, quiet=0)
        code.validate()
        code.encode()
        code.decompose()
        left = 0.0
        for ch in code.decomposed:
            if "A" <= ch <= "Z":
                width = float(ord(ch) - ord("A") + 1)
                bars.append((left, width, False))
                left += width
            elif "a" <= ch <= "z":
                left += float(ord(ch) - ord("a") + 1)
        return tuple(bars), left
    if symbology == "code39":
        from reportlab.graphics.barcode.code39 import Standard39

        code = Standard39(str(value).upper(), barWidth=1, quiet=0, checksum=0, ratio=CODE39_RATIO)
        code.validate()
        code.encode()
        code.decompose()
        left = 0.0
        for ch in code.decomposed:
            if ch == "b":
                bars.append((left, 1.0, False))
                left += 1.0
            elif ch == "B":
                bars.append((left, CODE39_RATIO, False))
                left += CODE39_RATIO
            elif ch == "S":
                left += CODE39_RATIO
            elif ch in "si":
                left += 1.0
        return tuple(bars), left
    raise SymbolError(f"Unknown symbology '{symbology}'")


def barcode_modules(symbology: str, value: str) -> float:
    return barcode_bars(symbology, str(value))[1]


def barcode_bar_height(el: Dict) -> float:
    return float(el["h"]) - (HR_TEXT_H if el.get("humanReadable", True) else 0.0)


def fit_module(symbology: str, total_modules: float, box_w: float, quiet: float) -> float:
    """Module width (mm) so bars + quiet zones (>= ``quiet`` mm and >= 10 modules) fit ``box_w``."""
    quiet_modules = QUIET_MODULES.get(symbology, 10)
    by_quiet = (box_w - 2.0 * quiet) / max(1.0, total_modules)
    by_modules = box_w / (total_modules + 2.0 * quiet_modules)
    return max(0.0, min(MAX_MODULE, by_quiet, by_modules))


@lru_cache(maxsize=4096)
def qr_matrix(value: str, level: str = "M") -> Tuple[Tuple[bool, ...], ...]:
    from reportlab.graphics.barcode import qrencoder

    ec_level = getattr(qrencoder.QRErrorCorrectLevel, level)
    code = qrencoder.QRCode(None, ec_level)
    code.addData(str(value))
    code.make()
    return tuple(tuple(bool(cell) for cell in row) for row in code.modules)


def qr_module_count(value: str, level: str = "M") -> int:
    return len(qr_matrix(str(value), level))


def run_lengths(row: Sequence[bool]) -> List[Tuple[int, int]]:
    """``[(start, length)]`` of dark runs in a QR row."""
    runs = []
    index = 0
    count = len(row)
    while index < count:
        if row[index]:
            end = index
            while end < count and row[end]:
                end += 1
            runs.append((index, end - index))
            index = end
        else:
            index += 1
    return runs
