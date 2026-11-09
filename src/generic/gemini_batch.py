"""Gemini's Batch API and Files API over plain HTTPS (standard library only, like ``handwriting.post_generate``).

What Google's documentation says (aistudio.google.com/docs/batch-api and api-reference, read 9 November
2026) and how this module reads it:

* A batch reads a JSONL file uploaded with the Files API (resumable upload: a ``start`` request
  returns the upload URL in ``x-goog-upload-url``, an ``upload, finalize`` request sends the bytes).
* ``POST /v1beta/models/{model}:batchGenerateContent`` with ``{"batch": {"display_name": ..,
  "input_config": {"file_name": "files/.."}}}`` creates it; the answer is an operation whose
  ``name`` (or ``metadata.name``) is ``batches/..``.
* ``GET /v1beta/batches/{id}`` gives its state. The pages disagree on where it is (``metadata.state``,
  ``state``) and how it is spelt (``JOB_STATE_SUCCEEDED``, ``BATCH_STATE_SUCCEEDED``), and on where
  the answer file is named (``response.responsesFile``, ``metadata.output.responsesFile``,
  ``output.responsesFile``, ``dest.fileName``): every one is read (``job_state``, ``answer_file``).
* The answer file downloads from ``/download/v1beta/{file}:download?alt=media``.
* A batch not done within 48 hours expires with no answers; files are deleted after 48 hours; a
  project holds at most 20 GB of files and, on the lowest paid tier, 10 million tokens waiting in
  batches per model (more is refused with HTTP 429, RESOURCE_EXHAUSTED: ``GoogleError.full``).

Errors are ``GoogleError`` and never contain the key. ``API_BASE`` is the service (tests point it at a
local stand-in).
"""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

API_BASE = "https://generativelanguage.googleapis.com"
TIMEOUT = 60.0
UPLOAD_TIMEOUT = 300.0  # seconds without progress while a large request file uploads

# A batch's state, without its prefix (JOB_STATE_ / BATCH_STATE_).
WAITING_STATES = {"PENDING", "RUNNING", "QUEUED", "UNSPECIFIED"}
FINISHED_STATES = {"SUCCEEDED", "PARTIALLY_SUCCEEDED", "FAILED", "CANCELLED", "EXPIRED"}


class GoogleError(RuntimeError):
    """A failed call to Google: ``status`` (HTTP code, 0 when the service could not be reached) and
    ``reason`` (Google's status name, e.g. RESOURCE_EXHAUSTED). The message never holds the key."""

    def __init__(self, message: str, status: int = 0, reason: str = "") -> None:
        super().__init__(message)
        self.status = int(status or 0)
        self.reason = str(reason or "")

    @property
    def unreachable(self) -> bool:
        return self.status == 0 or self.status in (408, 500, 502, 503, 504)

    @property
    def full(self) -> bool:
        """Google refused because too much is waiting already (try again later)."""
        return self.status == 429 or self.reason == "RESOURCE_EXHAUSTED"

    @property
    def gone(self) -> bool:
        """The file or batch no longer exists (or never did). Google answers a deleted file with 403
        PERMISSION_DENIED "... or it may not exist", and creating a batch from one with 404 NOT_FOUND
        "Requested entity was not found." (seen 9 November 2026)."""
        text = str(self).lower()
        return self.status == 404 or self.reason == "NOT_FOUND" or (self.status == 403 and "may not exist" in text)

    @property
    def key_refused(self) -> bool:
        return not self.gone and (self.status in (401, 403) or self.reason in ("PERMISSION_DENIED", "UNAUTHENTICATED"))


def _error(exc: HTTPError, doing: str) -> GoogleError:
    reason = ""
    detail = ""
    try:
        payload = json.loads(exc.read().decode("utf-8", errors="replace"))
        error = payload.get("error") if isinstance(payload, dict) else None
        if isinstance(error, dict):
            reason = str(error.get("status") or "")
            detail = " ".join(str(error.get("message") or "").split())[:200]
    except Exception:
        pass
    text = f"Google refused to {doing} (HTTP {exc.code}{', ' + reason if reason else ''})"
    if detail:
        text += f": {detail}"
    return GoogleError(text, exc.code, reason)


def _call(api_key: str, method: str, url: str, doing: str, body: Optional[Dict[str, Any]] = None, timeout: float = TIMEOUT) -> Dict[str, Any]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"x-goog-api-key": api_key}
    if data is not None:
        headers["Content-Type"] = "application/json"
    request = Request(url, data=data, method=method, headers=headers)
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read()
    except HTTPError as exc:
        raise _error(exc, doing) from None
    except (TimeoutError, URLError, OSError) as exc:
        raise GoogleError(f"Could not reach Google to {doing}: {type(exc).__name__}") from None
    if not raw.strip():
        return {}
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise GoogleError(f"Google's answer to {doing} could not be read") from None
    return payload if isinstance(payload, dict) else {}


# http.client sends a body in the blocks its reader gives; it asks for 8 KB, which held one upload from the
# owner's PC to 444 KB/s, against 1,056 KB/s with 1 MB blocks (measured 9 November 2026).
UPLOAD_BLOCK = 1024 * 1024


class _Reading:
    """A file read for an upload, in UPLOAD_BLOCK pieces whatever size is asked (http.client sends what it
    gets), telling ``progress(sent, total)`` as it goes."""

    def __init__(self, handle: Any, total: int, progress: Optional[Callable[[int, int], None]]) -> None:
        self.handle = handle
        self.total = total
        self.sent = 0
        self.progress = progress
        self._told = 0.0

    def read(self, size: int = -1) -> bytes:
        data = self.handle.read(max(int(size or 0), UPLOAD_BLOCK))
        self.sent += len(data)
        if self.progress is not None and (time.monotonic() - self._told > 0.5 or not data):
            self._told = time.monotonic()
            self.progress(self.sent, self.total)
        return data


def upload_file(api_key: str, path: Path, display_name: str, mime_type: str = "application/jsonl",
                progress: Optional[Callable[[int, int], None]] = None) -> str:
    """Upload a request file (resumable upload, streamed from disk); returns its name (``files/..``).
    ``progress(sent, total)`` is told as the bytes go."""
    path = Path(path)
    size = path.stat().st_size
    start = Request(
        f"{API_BASE}/upload/v1beta/files",
        data=json.dumps({"file": {"display_name": display_name}}).encode("utf-8"),
        method="POST",
        headers={
            "x-goog-api-key": api_key,
            "X-Goog-Upload-Protocol": "resumable",
            "X-Goog-Upload-Command": "start",
            "X-Goog-Upload-Header-Content-Length": str(size),
            "X-Goog-Upload-Header-Content-Type": mime_type,
            "Content-Type": "application/json",
        },
    )
    try:
        with urlopen(start, timeout=TIMEOUT) as response:
            upload_url = response.headers.get("x-goog-upload-url") or response.headers.get("X-Goog-Upload-URL")
    except HTTPError as exc:
        raise _error(exc, "start the upload of the sheets") from None
    except (TimeoutError, URLError, OSError) as exc:
        raise GoogleError(f"Could not reach Google to upload the sheets: {type(exc).__name__}") from None
    if not upload_url:
        raise GoogleError("Google did not give an upload address for the sheets")
    with path.open("rb") as handle:
        send = Request(
            upload_url, data=_Reading(handle, size, progress), method="POST",
            headers={"Content-Length": str(size), "X-Goog-Upload-Offset": "0", "X-Goog-Upload-Command": "upload, finalize"},
        )
        try:
            with urlopen(send, timeout=UPLOAD_TIMEOUT) as response:
                raw = response.read()
        except HTTPError as exc:
            raise _error(exc, "upload the sheets") from None
        except (TimeoutError, URLError, OSError) as exc:
            raise GoogleError(f"The upload of the sheets to Google stopped: {type(exc).__name__}") from None
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise GoogleError("Google's answer to the upload could not be read") from None
    name = str(((payload.get("file") or {}) if isinstance(payload, dict) else {}).get("name") or "")
    if not name.startswith("files/"):
        raise GoogleError("Google's answer to the upload named no file")
    return name


def create_batch(api_key: str, model: str, file_name: str, display_name: str) -> Dict[str, Any]:
    """Create a batch reading ``file_name``; Google's answer (``batch_name`` gives its name)."""
    body = {"batch": {"display_name": display_name, "input_config": {"file_name": file_name}}}
    return _call(api_key, "POST", f"{API_BASE}/v1beta/models/{quote(model)}:batchGenerateContent", "start the batch", body)


def batch_name(job: Dict[str, Any]) -> str:
    for candidate in (job.get("name"), (job.get("metadata") or {}).get("name") if isinstance(job.get("metadata"), dict) else None):
        if isinstance(candidate, str) and candidate.startswith("batches/"):
            return candidate
    return ""


def get_batch(api_key: str, name: str) -> Dict[str, Any]:
    return _call(api_key, "GET", f"{API_BASE}/v1beta/{name}", "tell how the batch is doing")


def cancel_batch(api_key: str, name: str) -> None:
    _call(api_key, "POST", f"{API_BASE}/v1beta/{name}:cancel", "cancel the batch", {})


def delete_file(api_key: str, name: str) -> None:
    _call(api_key, "DELETE", f"{API_BASE}/v1beta/{name}", "delete a file")


def list_batches(api_key: str, page_token: str = "") -> Tuple[List[Dict[str, Any]], str]:
    """One page of this key's batches, newest first, and the next page's token ("" at the end)."""
    url = f"{API_BASE}/v1beta/batches?pageSize=100" + (f"&pageToken={quote(page_token)}" if page_token else "")
    payload = _call(api_key, "GET", url, "list the batches")
    items = payload.get("operations") or payload.get("batches") or []
    return [item for item in items if isinstance(item, dict)], str(payload.get("nextPageToken") or "")


def find_batches(api_key: str, display_names: List[str], pages: int = 5) -> Dict[str, Dict[str, Any]]:
    """The batches named ``display_names`` that Google has (``{display name: batch}``): jobs created
    just before CRATOR stopped or the connection dropped, whose answer never came; adopted instead of
    being created, and paid, twice. Newest first, ``pages`` pages of 100."""
    wanted = set(display_names)
    found: Dict[str, Dict[str, Any]] = {}
    token = ""
    for _page in range(pages):
        items, token = list_batches(api_key, token)
        for item in items:
            meta = item.get("metadata") if isinstance(item.get("metadata"), dict) else item
            name = str(meta.get("displayName") or meta.get("display_name") or "")
            if name in wanted and name not in found:
                found[name] = item
        if not token or len(found) == len(wanted):
            break
    return found


def find_batch(api_key: str, display_name: str, pages: int = 5) -> Optional[Dict[str, Any]]:
    """The batch named ``display_name``, or None (``find_batches`` for one name)."""
    return find_batches(api_key, [display_name], pages).get(display_name)


def download_file(api_key: str, name: str, destination: Path) -> int:
    """Download a file Google made (a batch's answers) to ``destination``; returns its size."""
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temp = destination.with_name(destination.name + ".part")
    request = Request(f"{API_BASE}/download/v1beta/{name}:download?alt=media", method="GET", headers={"x-goog-api-key": api_key})
    try:
        with urlopen(request, timeout=UPLOAD_TIMEOUT) as response, temp.open("wb") as handle:
            shutil.copyfileobj(response, handle, 1024 * 1024)
    except HTTPError as exc:
        temp.unlink(missing_ok=True)
        raise _error(exc, "download the batch's answers") from None
    except (TimeoutError, URLError, OSError) as exc:
        temp.unlink(missing_ok=True)
        raise GoogleError(f"The download of the batch's answers stopped: {type(exc).__name__}") from None
    temp.replace(destination)
    return destination.stat().st_size


def _metadata(job: Dict[str, Any]) -> Dict[str, Any]:
    meta = job.get("metadata")
    return meta if isinstance(meta, dict) else {}


def job_state(job: Dict[str, Any]) -> str:
    """The batch's state without its prefix: PENDING, RUNNING, SUCCEEDED, PARTIALLY_SUCCEEDED, FAILED,
    CANCELLED, EXPIRED (UNSPECIFIED when Google gave none)."""
    raw = _metadata(job).get("state") or job.get("state") or ""
    text = str(raw).strip().upper()
    for prefix in ("JOB_STATE_", "BATCH_STATE_"):
        if text.startswith(prefix):
            text = text[len(prefix):]
    if not text:
        if job.get("done") and job.get("error"):
            return "FAILED"
        if job.get("done"):
            return "SUCCEEDED"
        return "UNSPECIFIED"
    return text


def answer_file(job: Dict[str, Any]) -> str:
    """The name of a finished batch's answer file ("" when it has none)."""
    meta = _metadata(job)
    response = job.get("response") if isinstance(job.get("response"), dict) else {}
    candidates = [
        response.get("responsesFile"),
        (response.get("output") or {}).get("responsesFile") if isinstance(response.get("output"), dict) else None,
        (meta.get("output") or {}).get("responsesFile") if isinstance(meta.get("output"), dict) else None,
        (job.get("output") or {}).get("responsesFile") if isinstance(job.get("output"), dict) else None,
        (job.get("dest") or {}).get("fileName") if isinstance(job.get("dest"), dict) else None,
        (job.get("dest") or {}).get("file_name") if isinstance(job.get("dest"), dict) else None,
    ]
    for candidate in candidates:
        if isinstance(candidate, str) and candidate.startswith("files/"):
            return candidate
    return ""


def inlined_responses(job: Dict[str, Any]) -> List[Dict[str, Any]]:
    """A finished batch's answers returned inside the job instead of a file ([] when none)."""
    meta = _metadata(job)
    response = job.get("response") if isinstance(job.get("response"), dict) else {}
    for holder in (response, meta.get("output") if isinstance(meta.get("output"), dict) else {}, job.get("dest") if isinstance(job.get("dest"), dict) else {}):
        found = holder.get("inlinedResponses") or holder.get("inlined_responses")
        if isinstance(found, dict):
            found = found.get("inlinedResponses") or found.get("inlined_responses")
        if isinstance(found, list):
            return [item for item in found if isinstance(item, dict)]
    return []


def job_counts(job: Dict[str, Any]) -> Dict[str, int]:
    """Google's counts for the batch (``batchStats``; strings in the answer): requests, done, failed, waiting."""
    stats = _metadata(job).get("batchStats") or job.get("batchStats") or {}
    if not isinstance(stats, dict):
        return {}

    def number(name: str) -> int:
        try:
            return int(stats.get(name) or 0)
        except (TypeError, ValueError):
            return 0

    return {
        "requests": number("requestCount"), "done": number("successfulRequestCount"),
        "failed": number("failedRequestCount"), "waiting": number("pendingRequestCount"),
    }


def job_error(job: Dict[str, Any]) -> str:
    error = job.get("error") if isinstance(job.get("error"), dict) else _metadata(job).get("error")
    if isinstance(error, dict):
        return " ".join(str(error.get("message") or "").split())[:200]
    return ""
