"""Optional Gemini extraction for the handwritten contact-information band."""

from __future__ import annotations

import base64
import json
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any, Dict, Iterable, Optional
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import cv2

from src.utils.ai_rate import wait_for_slot


CONTACT_INFO_COLUMNS = [
    "Parent_Name",
    "Mobile_No",
    "Email",
    "Whatsapp_Username",
]
GEMINI_CONTACT_MODEL = "gemini-3.1-flash-lite"

_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "parent_name": {"type": "string"},
        "mobile_no": {"type": "string"},
        "email": {"type": "string"},
        "whatsapp_username": {"type": "string"},
        "uncertain_fields": {
            "type": "array",
            "items": {"type": "string"},
        },
    },
    "required": [
        "parent_name",
        "mobile_no",
        "email",
        "whatsapp_username",
        "uncertain_fields",
    ],
    "additionalProperties": False,
}

_EXTRACTION_PROMPT = """Read only the handwritten or typed values entered in this cropped contact-information section of an OMR sheet.
Return the parent's name, mobile number, email address, and WhatsApp username.

Rules:
- Do not invent, infer, autocorrect, or complete missing text.
- Return an empty string when a field is blank or cannot be read confidently.
- Preserve names as written.
- Preserve mobile numbers as strings, including a leading zero or country-code plus sign.
- For the WhatsApp username, do not return the form's printed @ symbol by itself.
- List the JSON field names that are difficult to read in uncertain_fields.
"""


class ContactInfoError(RuntimeError):
    """A safe contact-extraction failure that never includes the API key."""


@dataclass(frozen=True)
class ContactInfoResult:
    values: Dict[str, str]
    uncertain_fields: tuple[str, ...] = ()
    error: str = ""

    @property
    def status(self) -> str:
        return "error" if self.error else "success"

    def as_row(self) -> list[str]:
        return [self.values.get(column, "") for column in CONTACT_INFO_COLUMNS]


def blank_contact_info(error: str = "") -> ContactInfoResult:
    return ContactInfoResult(
        values={column: "" for column in CONTACT_INFO_COLUMNS},
        error=error,
    )


def _clean_text(value: Any, max_length: int = 320) -> str:
    if value is None:
        return ""
    text = " ".join(str(value).replace("\x00", "").split()).strip()
    return text[:max_length]


def normalize_contact_info(payload: Any) -> ContactInfoResult:
    if not isinstance(payload, dict):
        raise ContactInfoError("Gemini returned a non-object response")

    values = {
        "Parent_Name": _clean_text(payload.get("parent_name")),
        "Mobile_No": _clean_text(payload.get("mobile_no"), max_length=80),
        "Email": _clean_text(payload.get("email")),
        "Whatsapp_Username": _clean_text(
            payload.get("whatsapp_username"), max_length=160
        ),
    }
    if values["Whatsapp_Username"] == "@":
        values["Whatsapp_Username"] = ""

    uncertain_raw = payload.get("uncertain_fields")
    allowed_uncertain = {
        "parent_name",
        "mobile_no",
        "email",
        "whatsapp_username",
    }
    uncertain: Iterable[Any] = (
        uncertain_raw if isinstance(uncertain_raw, list) else []
    )
    uncertain_fields = tuple(
        field
        for field in (_clean_text(item, max_length=40) for item in uncertain)
        if field in allowed_uncertain
    )
    return ContactInfoResult(values=values, uncertain_fields=uncertain_fields)


def crop_contact_region(image, template):
    """Normalize an aligned sheet and return its configured contact band."""
    if image is None:
        raise ContactInfoError("No sheet image was available for contact extraction")

    extraction_config = getattr(template, "info_extraction", None) or {}
    region = extraction_config.get("region") or {}
    try:
        x = int(region["x"])
        y = int(region["y"])
        width = int(region["width"])
        height = int(region["height"])
        page_width = int(template.page_dimensions[0])
        page_height = int(template.page_dimensions[1])
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        raise ContactInfoError(
            "The selected template has no valid infoExtraction region"
        ) from exc

    if width <= 0 or height <= 0 or x < 0 or y < 0:
        raise ContactInfoError("The template contact region is invalid")
    x2 = min(page_width, x + width)
    y2 = min(page_height, y + height)
    if x >= page_width or y >= page_height or x2 <= x or y2 <= y:
        raise ContactInfoError("The template contact region is outside the page")

    interpolation = (
        cv2.INTER_AREA
        if image.shape[1] > page_width or image.shape[0] > page_height
        else cv2.INTER_CUBIC
    )
    normalized = cv2.resize(
        image, (page_width, page_height), interpolation=interpolation
    )
    crop = normalized[y:y2, x:x2]
    if crop.size == 0:
        raise ContactInfoError("The contact crop was empty")
    return crop


class BoundedExecutor:
    """Thread pool with a bounded pending queue to cap retained image memory."""

    def __init__(self, max_workers: int, max_pending: Optional[int] = None):
        workers = max(1, int(max_workers))
        pending = max(workers, int(max_pending or workers * 3))
        self._executor = ThreadPoolExecutor(
            max_workers=workers, thread_name_prefix="crator-gemini"
        )
        self._slots = threading.BoundedSemaphore(pending)

    def submit(self, fn, *args, **kwargs):
        self._slots.acquire()
        try:
            future = self._executor.submit(fn, *args, **kwargs)
        except Exception:
            self._slots.release()
            raise
        future.add_done_callback(lambda _future: self._slots.release())
        return future

    def shutdown(self, wait: bool = True, cancel_futures: bool = False):
        self._executor.shutdown(wait=wait, cancel_futures=cancel_futures)


class GeminiContactExtractor:
    def __init__(
        self,
        api_key: str,
        model: str = GEMINI_CONTACT_MODEL,
        timeout_seconds: float = 45.0,
        max_retries: int = 2,
    ):
        api_key = (api_key or "").strip()
        if not api_key:
            raise ContactInfoError("Gemini API key is not configured")
        self._api_key = api_key
        self.model = model
        self.timeout_seconds = max(5.0, float(timeout_seconds))
        self.max_retries = max(0, int(max_retries))

    def _build_payload(self, crop) -> bytes:
        success, encoded = cv2.imencode(
            ".jpg", crop, [int(cv2.IMWRITE_JPEG_QUALITY), 88]
        )
        if not success:
            raise ContactInfoError("Could not encode the contact crop")
        image_b64 = base64.b64encode(encoded.tobytes()).decode("ascii")
        payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {"text": _EXTRACTION_PROMPT},
                        {
                            "inlineData": {
                                "mimeType": "image/jpeg",
                                "data": image_b64,
                            }
                        },
                    ],
                }
            ],
            "generationConfig": {
                "temperature": 0,
                "maxOutputTokens": 320,
                "responseMimeType": "application/json",
                "responseJsonSchema": _RESPONSE_SCHEMA,
            },
        }
        return json.dumps(payload, separators=(",", ":")).encode("utf-8")

    @staticmethod
    def _parse_response(response_body: bytes) -> ContactInfoResult:
        try:
            envelope = json.loads(response_body.decode("utf-8"))
            candidates = envelope.get("candidates") or []
            parts = candidates[0]["content"]["parts"]
            response_text = "".join(
                str(part.get("text", ""))
                for part in parts
                if isinstance(part, dict)
            ).strip()
            if response_text.startswith("```"):
                response_text = response_text.strip("`").strip()
                if response_text.lower().startswith("json"):
                    response_text = response_text[4:].strip()
            return normalize_contact_info(json.loads(response_text))
        except (IndexError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            raise ContactInfoError("Gemini returned an unreadable response") from exc

    def extract(self, crop) -> ContactInfoResult:
        body = self._build_payload(crop)
        endpoint = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent"
        )
        retryable_statuses = {408, 429, 500, 502, 503, 504}

        for attempt in range(self.max_retries + 1):
            wait_for_slot()  # never more than AI_MAX_PER_MINUTE requests a minute (src/utils/ai_rate.py)
            request = Request(
                endpoint,
                data=body,
                method="POST",
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": self._api_key,
                },
            )
            try:
                with urlopen(request, timeout=self.timeout_seconds) as response:
                    return self._parse_response(response.read())
            except HTTPError as exc:
                should_retry = (
                    exc.code in retryable_statuses and attempt < self.max_retries
                )
                if not should_retry:
                    raise ContactInfoError(
                        f"Gemini request failed with HTTP {exc.code}"
                    ) from exc
            except (TimeoutError, URLError) as exc:
                if attempt >= self.max_retries:
                    raise ContactInfoError("Gemini request timed out or was unavailable") from exc

            delay = min(8.0, 1.0 * (2**attempt)) + random.uniform(0.0, 0.35)
            time.sleep(delay)

        raise ContactInfoError("Gemini extraction failed")

    def extract_safely(self, crop) -> ContactInfoResult:
        try:
            return self.extract(crop)
        except ContactInfoError as exc:
            return blank_contact_info(str(exc))
        except Exception:
            return blank_contact_info("Unexpected Gemini extraction failure")
