"""Font fallback for text the 14 standard PDF fonts cannot encode.

Latin text (cp1252) is drawn with the theme font (Helvetica / Times / Courier).
Other scripts (Greek, Cyrillic, Indic, CJK, ...) use the first installed
TrueType font whose character map covers the text. Nothing here raises.
Complex-script shaping (conjuncts) is limited to what reportlab supports.
"""

from __future__ import annotations

import os
from typing import Dict, List, Optional, Tuple

# Fallback fonts for text the standard PDF fonts cannot encode (Greek, Cyrillic,
# Indic, CJK, ...). Small files first; each is loaded only when needed and the
# first one whose character map covers the text is used.
_FONT_FILES = [
    "segoeui.ttf", "arial.ttf", "tahoma.ttf", "Nirmala.ttc", "LeelawUI.ttf", "ebrima.ttf", "gadugi.ttf",
    "malgun.ttf", "seguisym.ttf", "msgothic.ttc", "msyh.ttc", "simsun.ttc",
    "Arial Unicode.ttf", "Supplemental/Arial Unicode.ttf", "Kohinoor.ttc", "PingFang.ttc",
    "dejavu/DejaVuSans.ttf", "noto/NotoSans-Regular.ttf", "noto/NotoSansDevanagari-Regular.ttf",
    "opentype/noto/NotoSansCJK-Regular.ttc",
]
_FONT_DIRS = [
    os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts"),
    "/Library/Fonts", "/System/Library/Fonts", "/usr/share/fonts/truetype", "/usr/share/fonts",
]
_LOADED_FONTS: List[Tuple[str, set]] = []
_FONT_SCAN = {"index": 0, "paths": None}
_TEXT_FONT_CACHE: Dict[str, Optional[str]] = {}


def _font_paths() -> List[str]:
    if _FONT_SCAN["paths"] is None:
        paths = []
        extra = os.environ.get("CRATOR_UNICODE_FONT")
        if extra and os.path.isfile(extra):
            paths.append(extra)
        for name in _FONT_FILES:
            for folder in _FONT_DIRS:
                candidate = os.path.join(folder, name)
                if os.path.isfile(candidate) and candidate not in paths:
                    paths.append(candidate)
                    break
        _FONT_SCAN["paths"] = paths
    return _FONT_SCAN["paths"]


def _load_next_font() -> bool:
    paths = _font_paths()
    while _FONT_SCAN["index"] < len(paths):
        path = paths[_FONT_SCAN["index"]]
        _FONT_SCAN["index"] += 1
        try:
            from reportlab.pdfbase import pdfmetrics
            from reportlab.pdfbase.ttfonts import TTFont

            name = f"CratorFallback{len(_LOADED_FONTS) + 1}"
            font = TTFont(name, path, subfontIndex=0) if path.lower().endswith(".ttc") else TTFont(name, path)
            pdfmetrics.registerFont(font)
            _LOADED_FONTS.append((name, set(font.face.charToGlyph.keys())))
            return True
        except Exception:
            continue
    return False


def _fallback_font(text: str) -> Optional[str]:
    if text in _TEXT_FONT_CACHE:
        return _TEXT_FONT_CACHE[text]
    needed = {ord(ch) for ch in text if not ch.isspace()}
    best, best_cover = None, -1
    index = 0
    while True:
        while index < len(_LOADED_FONTS):
            name, cmap = _LOADED_FONTS[index]
            cover = len(needed & cmap)
            if cover == len(needed):
                _TEXT_FONT_CACHE[text] = name
                return name
            if cover > best_cover:
                best, best_cover = name, cover
            index += 1
        if not _load_next_font():
            break
    _TEXT_FONT_CACHE[text] = best
    return best


def safe_text(text: str, font: str) -> Tuple[str, str]:
    """Text + font that reportlab can draw.

    Latin-1/cp1252 text uses the theme font; anything else uses the first
    installed TrueType font that covers its characters (never raises; without
    any usable font the unsupported characters become '?').
    """
    try:
        text.encode("cp1252")
        return text, font
    except UnicodeEncodeError:
        pass
    try:
        fallback = _fallback_font(text)
    except Exception:
        fallback = None
    if fallback:
        return text, fallback
    return text.encode("cp1252", "replace").decode("cp1252"), font
