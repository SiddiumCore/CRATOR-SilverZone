"""Signed batch permissions and the immutable sheet identities they cover."""

import hashlib
import json
import re
import uuid
from pathlib import Path

from .client import LicenceError
from .envelope import LicenceVerificationError, verify
from .fingerprint import matches
from .store import canonical, read_json

TICKET_REQUIRED_EXIT = 24
TICKET_INVALID_EXIT = 25
TICKET_REUSED_EXIT = 26
TICKET_COUNT_EXIT = 27


class DemoRunError(LicenceError):
    def __init__(self, code, exit_code=TICKET_INVALID_EXIT):
        self.exit_code = exit_code
        super().__init__(code)


def sheet_digest(records) -> str:
    """Hash UTF-8 `i:sha256\n`, sorted numerically by i; values are excluded."""
    rows = list(records)
    indices = [row.get("i") for row in rows]
    if any(type(index) is not int or index < 0 for index in indices) or len(set(indices)) != len(indices):
        raise ValueError("invalid sheet indices")
    digest = hashlib.sha256()
    for row in sorted(rows, key=lambda item: item["i"]):
        value = row.get("sha256")
        if not isinstance(value, str) or (value and not re.fullmatch(r"[0-9a-f]{64}", value)):
            raise ValueError("invalid sheet hash")
        digest.update(f"{row['i']}:{value}\n".encode("utf-8"))
    return digest.hexdigest()


def sheet_records(record_dir: Path) -> list:
    path = Path(record_dir) / "sheets.jsonl"
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def _identity(data, lease, current_fp):
    if data.get("pcId") != lease["pcId"] or not matches(lease["fp"], current_fp):
        raise LicenceVerificationError("wrong_pc")
    if type(data.get("serverTime")) is not int or data["serverTime"] < 0:
        raise LicenceVerificationError("bad_time")
    if not isinstance(data.get("ticketId"), str) or not data["ticketId"]:
        raise LicenceVerificationError("bad_ticket")
    try:
        uuid.UUID(data["runId"])
    except (KeyError, ValueError, TypeError, AttributeError):
        raise LicenceVerificationError("bad_run") from None


def checked_ticket(envelope, lease, current_fp, now, *, run_id=None, allow_expired=False):
    try:
        data = verify(envelope, "ticket")
        _identity(data, lease, current_fp)
        if type(data.get("granted")) is not int or data["granted"] < 1:
            raise LicenceVerificationError("bad_count")
        if type(data.get("expires")) is not int or (not allow_expired and now >= data["expires"]):
            raise LicenceVerificationError("expired")
        if run_id is not None and data["runId"] != run_id:
            raise LicenceVerificationError("other_run")
        return data
    except LicenceVerificationError:
        raise DemoRunError("demo_ticket_invalid") from None


def claim_ticket(ticket, output_dir: Path, licence_folder: Path):
    """One atomic local claim, also across separate CLI processes/output folders."""
    for name in (".crator", ".crator.new", ".crator.prev"):
        previous = read_json(Path(output_dir) / name / "run.json") or {}
        if (previous.get("demo") or {}).get("ticketId") == ticket["ticketId"]:
            raise DemoRunError("demo_ticket_reused", TICKET_REUSED_EXIT)
    folder = Path(licence_folder) / "tickets"
    folder.mkdir(parents=True, exist_ok=True)
    token = hashlib.sha256(ticket["ticketId"].encode("utf-8")).hexdigest()
    try:
        with (folder / (token + ".json")).open("xb") as handle:
            handle.write(canonical({"runId": ticket["runId"], "ticketId": ticket["ticketId"], "output": str(Path(output_dir).resolve())}))
    except FileExistsError:
        raise DemoRunError("demo_ticket_reused", TICKET_REUSED_EXIT) from None


def checked_seal(envelope, lease, current_fp, summary, records):
    try:
        data = verify(envelope, "seal")
        _identity(data, lease, current_fp)
        demo = summary.get("demo") or {}
        if data["runId"] != demo.get("runId") or data["ticketId"] != demo.get("ticketId"):
            raise LicenceVerificationError("other_run")
        if type(data.get("used")) is not int or data["used"] != len(records) or data["used"] > demo.get("granted", -1):
            raise LicenceVerificationError("bad_count")
        if data.get("digest") != sheet_digest(records):
            raise LicenceVerificationError("bad_digest")
        return data
    except (LicenceVerificationError, ValueError, TypeError, AttributeError):
        raise LicenceError("demo_batch_invalid") from None


def require_batch(manager, output_dir: Path, *, handwriting=False):
    if not manager.enforced:
        return
    lease, fp, now = manager.batch_context()
    if lease["type"] != "demo":
        return
    record = Path(output_dir) / ".crator"
    summary = read_json(record / "run.json") or {}
    try:
        records = sheet_records(record)
        sheet_digest(records)
    except (OSError, ValueError, TypeError, AttributeError):
        raise LicenceError("demo_batch_invalid") from None
    seal = read_json(record / "seal.json")
    if seal is not None:
        checked_seal(seal, lease, fp, summary, records)
        return
    if (record / "seal.json").exists():
        raise LicenceError("demo_batch_invalid")
    demo = summary.get("demo") or {}
    envelope = read_json(record / "ticket.json")
    if handwriting and envelope:
        try:
            ticket = checked_ticket(envelope, lease, fp, now, run_id=demo.get("runId"), allow_expired=True)
            if ticket["ticketId"] != demo.get("ticketId") or ticket["granted"] != demo.get("granted") or len(records) > ticket["granted"]:
                raise LicenceError("demo_batch_invalid")
            return
        except DemoRunError:
            raise LicenceError("demo_batch_invalid") from None
    if demo and envelope:
        try:
            checked_ticket(envelope, lease, fp, now, run_id=demo.get("runId"), allow_expired=True)
        except DemoRunError:
            raise LicenceError("demo_batch_invalid") from None
        raise LicenceError("demo_seal_pending")
    raise LicenceError("demo_batch_invalid")
