"""The AI output hint and acceptance rules for one boxed-character field."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, Optional


@dataclass(frozen=True)
class BoxedAiField:
    boxes: int
    charset: str
    format: Optional[str]

    @classmethod
    def from_zone(cls, zone: Dict[str, Any]) -> "BoxedAiField":
        boxes = max(1, int(zone.get("boxes", 1) or 1))
        charset = str(zone.get("charset") or "digits")
        if charset not in ("digits", "letters", "alnum"):
            charset = "digits"
        value_format = zone.get("format")
        # Match BoxedIcr.read_crop's fallbacks for unfinished template settings.
        if value_format == "class" and boxes != 1:
            value_format = None
        if value_format in ("date-dmy", "date-mdy", "date-ymd") and (charset != "digits" or boxes not in (6, 8)):
            value_format = None
        return cls(boxes, charset, value_format)

    @property
    def hint(self) -> str:
        if self.format == "class":
            return "Handwritten class in one box (1-12, possibly written as 04, 4th, IV or 4A); answer only the class number from 1 to 12, no leading zero or section letter"
        chars, answer = {
            "digits": ("digits", "digits"),
            "letters": ("letters A-Z", "uppercase letters"),
            "alnum": ("characters A-Z and 0-9", "uppercase letters and digits"),
        }[self.charset]
        count = str(self.boxes) if self.format == "full" or str(self.format).startswith("date-") else f"1 to {self.boxes}"
        date = ""
        if str(self.format).startswith("date-"):
            year = "YYYY" if self.boxes == 8 else "YY"
            order = {"date-dmy": f"DDMM{year}", "date-mdy": f"MMDD{year}", "date-ymd": f"{year}MMDD"}[self.format]
            date = f" forming a real calendar date in {order} order"
        return f"{count} handwritten {chars}, one per box{date}; answer only the {answer}, no spaces or separators"

    def normalize(self, answer: Any) -> Optional[str]:
        """An offline-format value, or None when the answer does not fit."""
        if not isinstance(answer, str):
            return None
        text = re.sub(r"[\s./\-]+", "", answer).upper()
        if self.format == "class":
            if re.fullmatch(r"[0-9]{1,2}", text) and 1 <= int(text) <= 12:
                return str(int(text))
            return None
        charset = {"digits": "0-9", "letters": "A-Z", "alnum": "A-Z0-9"}[self.charset]
        if not re.fullmatch(f"[{charset}]+", text) or not 1 <= len(text) <= self.boxes:
            return None
        dated = str(self.format).startswith("date-")
        if (self.format == "full" or dated) and len(text) != self.boxes:
            return None
        if dated:
            from src.generic.icr import date_problem

            if date_problem(text, self.format):
                return None
        return text
