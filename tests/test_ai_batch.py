"""Google batch (half price): packing the sheets, Google's answers, the merge, the agent's checks.

Owner, 9 November 2026: every sheet's boxes set to AI go to Google's Batch API at half price; CRATOR
checks every two minutes (and on Check now), lays the answers over the offline readings, reads at once
(full price) what Google did not answer, and writes the result files when AI's answers are in. A
mobile number AI reads differently from a sure offline reading keeps AI's reading, flagged.

Google is a local stand-in here (``FakeGoogle``): no request leaves this computer.
"""

from __future__ import annotations

import csv
import json
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List

import pytest
from fastapi.testclient import TestClient

from src.generic import ai_batch, gemini_batch
from src.generic.fields import normalize_crator
from src.generic.handwriting import merge_ai_answer
from src.generic.handwriting_plan import batch_columns
from src.generic.value_checks import mobile_digits

ORIGIN = {"Origin": "http://127.0.0.1:5757"}
PAGE = [1300, 1700]
BAND = {
    "id": "z_contact", "kind": "handwriting", "name": "Contact details", "engine": "gemini", "rect": [20, 1484, 1225, 136],
    "outputs": [
        {"name": "Parent_Name", "hint": "", "rect": [306, 1490, 488, 54], "charset": "name"},
        {"name": "Mobile_Number", "hint": "", "rect": [911, 1492, 329, 50], "charset": "mobile", "check": True},
        {"name": "Email_ID", "hint": "", "rect": [121, 1546, 481, 65], "charset": "email", "check": True},
    ],
}
NAME = {"id": "z_name", "kind": "handwriting", "name": "Participant_Name", "engine": "local", "charset": "name", "rect": [11, 206, 1191, 59]}
CONTACT = ["Parent_Name", "Mobile_Number", "Email_ID"]
# What the offline reader read; S1's participant name is unclear (flagged), the rest is sure.
READINGS = [
    {"Parent_Name": "NEHA", "Mobile_Number": "7012345648", "Email_ID": "neha@gmail.com", "Participant_Name": "ANYA"},
    {"Parent_Name": "RAVI", "Mobile_Number": "9876543210", "Email_ID": "ravi@gmail.com", "Participant_Name": "ASHA"},
    {"Parent_Name": "MEENA", "Mobile_Number": "+91 98765 43211", "Email_ID": "meena@gmail.com", "Participant_Name": "ROHAN"},
    {"Parent_Name": "JOHN", "Mobile_Number": "9123456789", "Email_ID": "john@gmail.com", "Participant_Name": "LEO"},
]
UNSURE = {1: ["Participant_Name"]}


# ---------------------------------------------------------------- the rules


def test_a_google_batch_asks_every_value_of_the_boxes_set_to_ai_on_every_sheet():
    """Every sheet, not only the unsure ones (owner: "the rest we can handle with AI by default");
    a box set to Offline only for its flagged values; never a corrected value, a verified sheet or a
    sheet that could not be read."""
    zones = [BAND, NAME]

    def sheet(flags=(), edited=(), **extra):
        return {"issues": [{"col": column, "code": code} for column, code in flags], "edited": list(edited), **extra}

    assert batch_columns(sheet(), zones) == set(CONTACT)
    assert batch_columns(sheet([("Participant_Name", "icr_low")]), zones) == set(CONTACT) | {"Participant_Name"}
    assert batch_columns(sheet(edited=["Mobile_Number"]), zones) == {"Parent_Name", "Email_ID"}
    assert batch_columns(sheet(verified=True), zones) == set()
    assert batch_columns(sheet(status="error"), zones) == set()
    assert batch_columns(sheet(), [NAME]) == set()  # nothing set to AI and nothing flagged: not sent


@pytest.mark.parametrize("offline, ai, flagged", [
    ("7012345648", "7012345643", True),  # one digit: the readers disagree
    ("9876543210", "98765 43210", False),  # the same number written another way
    ("+91 98765 43210", "9876543210", False),
    ("09876543210", "9876543210", False),
    ("", "9876543210", True),  # the offline reader was sure the box was empty
])
def test_a_sure_mobile_number_ai_reads_differently_keeps_ai_reading_flagged(offline, ai, flagged):
    """Owner, 9 November 2026: AI's number in the cell, flagged, with the offline reading in the note."""
    row = {"path": "S0.jpg", "values": {"Mobile_Number": offline, "Parent_Name": "A"}, "uncertain": [], "crossed": []}
    resolved = merge_ai_answer(row, {"Mobile_Number": ai, "Parent_Name": "B"}, [], ["Mobile_Number", "Parent_Name"], set(), mobile=["Mobile_Number"])
    assert resolved == ["Mobile_Number", "Parent_Name"]
    assert row["values"] == {"Mobile_Number": ai, "Parent_Name": "B"}
    assert row.get("disagree") == ({"Mobile_Number": offline} if flagged else None)
    assert mobile_digits(offline) == mobile_digits(ai) or flagged


def test_an_unsure_mobile_number_takes_ai_reading_without_a_disagreement():
    """Only a reading the offline reader was sure of can disagree; an unsure one is what AI is there for.
    A later answer for the value clears a disagreement it had."""
    row = {"path": "S0.jpg", "values": {"Mobile_Number": "70123456"}, "uncertain": ["Mobile_Number"], "crossed": []}
    merge_ai_answer(row, {"Mobile_Number": "7012345643"}, [], ["Mobile_Number"], {"Mobile_Number"}, mobile=["Mobile_Number"])
    assert row["values"]["Mobile_Number"] == "7012345643" and "disagree" not in row and row["uncertain"] == []
    row["disagree"] = {"Mobile_Number": "1"}
    merge_ai_answer(row, {"Mobile_Number": "7012345643"}, [], ["Mobile_Number"], {"Mobile_Number"}, mobile=["Mobile_Number"])
    assert "disagree" not in row


def test_the_same_answer_laid_over_twice_keeps_the_disagreement():
    """CRATOR stopped after writing the merged readings but before noting it: the answers are laid over
    again at the next start, when the cell already holds AI's number. The flag and the offline reading stay."""
    row = {"path": "S0.jpg", "values": {"Mobile_Number": "7012345648"}, "uncertain": [], "crossed": []}
    answer = {"Mobile_Number": "7012345643"}
    merge_ai_answer(row, answer, [], ["Mobile_Number"], set(), mobile=["Mobile_Number"])
    once = json.loads(json.dumps(row))
    merge_ai_answer(row, answer, [], ["Mobile_Number"], set(), mobile=["Mobile_Number"])
    assert row == once and row["disagree"] == {"Mobile_Number": "7012345648"}
    # A newer answer that agrees with the offline reading settles it.
    merge_ai_answer(row, {"Mobile_Number": "70123 45648"}, [], ["Mobile_Number"], set(), mobile=["Mobile_Number"])
    assert "disagree" not in row and row["values"]["Mobile_Number"] == "70123 45648"


def test_the_disagreement_is_a_flag_for_the_team_with_the_offline_reading(tmp_path):
    from src.generic import export, runstore

    out = _seed(tmp_path)
    rows = [json.loads(line) for line in (out / ".crator" / "handwriting.jsonl").read_text(encoding="utf-8").splitlines()]
    rows[0]["values"]["Mobile_Number"] = "7012345643"
    rows[0]["disagree"] = {"Mobile_Number": "7012345648"}
    (out / ".crator" / "handwriting.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    _summary, sheets = runstore.load_run(out)
    assert sheets[0]["issues"] == [{"col": "Mobile_Number", "code": "hw_disagree", "msg": "AI and the offline reader read different numbers: offline read 7012345648"}]
    assert sheets[0]["status"] == "review"
    with open(export.build_outputs(out, formats=["csv"])["csv"], encoding="utf-8-sig", newline="") as handle:
        first = next(csv.DictReader(handle))
    assert first["Mobile_Number"] == "7012345643" and first["Handwriting To Check"] == "Mobile_Number"
    # The team's correction (or Verified) settles it.
    runstore.save_edit(out, sheets[0]["rel"], {"Mobile_Number": "7012345648"})
    assert runstore.load_run(out)[1][0]["issues"] == []


# ---------------------------------------------------------------- Google's answers


def test_every_spelling_of_a_batch_state_and_of_its_answer_file_is_read():
    """Google's pages disagree (JOB_STATE_ / BATCH_STATE_, metadata.state / state, and four places for
    the answer file); ZODO polled a PARTIALLY_SUCCEEDED batch forever. Every one is read."""
    assert gemini_batch.job_state({"metadata": {"state": "BATCH_STATE_RUNNING"}}) == "RUNNING"
    assert gemini_batch.job_state({"state": "JOB_STATE_SUCCEEDED"}) == "SUCCEEDED"
    assert gemini_batch.job_state({"metadata": {"state": "JOB_STATE_PARTIALLY_SUCCEEDED"}}) in gemini_batch.FINISHED_STATES
    assert gemini_batch.job_state({"done": True, "error": {"message": "x"}}) == "FAILED"
    assert gemini_batch.job_state({}) == "UNSPECIFIED"
    for job in (
        {"response": {"responsesFile": "files/a"}},
        {"metadata": {"output": {"responsesFile": "files/a"}}},
        {"output": {"responsesFile": "files/a"}},
        {"dest": {"fileName": "files/a"}},
        {"dest": {"file_name": "files/a"}},
    ):
        assert gemini_batch.answer_file(job) == "files/a"
    assert gemini_batch.batch_name({"name": "batches/x"}) == gemini_batch.batch_name({"metadata": {"name": "batches/x"}}) == "batches/x"
    assert gemini_batch.job_counts({"metadata": {"batchStats": {"requestCount": "4", "successfulRequestCount": "3", "failedRequestCount": "1"}}}) == {
        "requests": 4, "done": 3, "failed": 1, "waiting": 0}
    inlined = {"response": {"inlinedResponses": {"inlinedResponses": [{"metadata": {"key": "s1"}, "response": {"candidates": []}}]}}}
    assert gemini_batch.inlined_responses(inlined) == [{"metadata": {"key": "s1"}, "response": {"candidates": []}}]


def test_an_answer_file_is_matched_by_key_and_a_duplicate_keeps_the_first_good_answer(tmp_path):
    path = tmp_path / "answers.jsonl"
    lines = [
        {"key": "s2", "response": _envelope({"a": "two"})},
        {"key": "s0", "error": {"code": 500, "message": "internal"}},
        {"key": "s0", "response": _envelope({"a": "zero"})},  # a good answer after an error wins
        {"key": "s2", "response": _envelope({"a": "second"})},  # a duplicate after a good one is ignored
        {"metadata": {"key": "s3"}, "response": _envelope({"a": "three"})},
        {"response": _envelope({"a": "no key"})},
    ]
    path.write_text("\n".join(json.dumps(line) for line in lines) + "\nnot json\n", encoding="utf-8")
    answers, counts = ai_batch.read_answer_file(path)
    assert sorted(answers) == ["s0", "s2", "s3"]
    assert counts == {"lines": 7, "bad": 2, "duplicates": 2}
    manifest = {"sheets": {key: {"names": {"a": "A"}} for key in ("s0", "s1", "s2", "s3")}}
    answers["s3"] = {"envelope": {"candidates": [{"finishReason": "MAX_TOKENS", "content": {"parts": [{"text": '{"a": "cut'}]}}]}}
    read, missing, tokens = ai_batch.parse_answers(manifest, ["s0", "s1", "s2", "s3"], answers)
    assert read == {"s0": ({"A": "zero"}, []), "s2": ({"A": "two"}, [])}
    assert missing == {"s1": "Google's answers had no line for this sheet", "s3": "The AI reader returned an unreadable answer (MAX_TOKENS)"}
    assert tokens == {"in": 200, "out": 20}


# ---------------------------------------------------------------- Google, on this computer


class FakeGoogle:
    """The Batch and Files API as CRATOR uses them. ``answers``: {sheet key: {JSON key: value}};
    ``refuse_create``: how many creations are refused with 429 (queue full) first; ``finish``: the
    state the batch reports once ``finished`` is set; ``drop``: keys left out of the answer file;
    ``fail``: keys answered with an error line."""

    def __init__(self) -> None:
        self.calls: List[str] = []
        self.files: Dict[str, bytes] = {}
        self.batches: Dict[str, Dict[str, Any]] = {}
        self.answers: Dict[str, Dict[str, str]] = {}
        self.refuse_create = 0
        self.create_gone = 0  # creations answered as Google does for a deleted request file
        self.create_then_drop = 0  # creations Google makes but whose answer never arrives (the connection dropped)
        self.upload_fail = 0  # uploads that stop with 503 (the line dropped)
        self.download_gone = False  # the answer file deleted (Google: 403 "... or it may not exist")
        self.finished = False
        self.finish = "BATCH_STATE_SUCCEEDED"
        self.drop: List[str] = []
        self.fail: List[str] = []
        self.keys_seen: List[str] = []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):  # quiet
                pass

            def _send(self, code: int, payload: Any = None, headers: Dict[str, str] = None, raw: bytes = None) -> None:
                body = raw if raw is not None else json.dumps(payload or {}).encode("utf-8")
                self.send_response(code)
                for name, value in (headers or {}).items():
                    self.send_header(name, value)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _body(self) -> bytes:
                return self.rfile.read(int(self.headers.get("Content-Length") or 0))

            def do_POST(self):
                assert self.headers.get("x-goog-api-key") or self.path.startswith("/upload-session/")
                path = self.path
                fake.calls.append(f"POST {path.split('?')[0]}")
                if path == "/upload/v1beta/files":
                    self._body()
                    assert self.headers.get("X-Goog-Upload-Command") == "start"
                    return self._send(200, {}, {"x-goog-upload-url": f"http://127.0.0.1:{fake.port}/upload-session/{len(fake.files) + 1}"})
                if path.startswith("/upload-session/"):
                    data = self._body()
                    if fake.upload_fail > 0:
                        fake.upload_fail -= 1
                        return self._send(503, {"error": {"code": 503, "status": "UNAVAILABLE", "message": "upload stopped"}})
                    assert self.headers.get("X-Goog-Upload-Command") == "upload, finalize"
                    name = f"files/in{len(fake.files) + 1}"
                    fake.files[name] = data
                    return self._send(200, {"file": {"name": name}})
                if path.endswith(":batchGenerateContent"):
                    body = json.loads(self._body())
                    if fake.refuse_create > 0:
                        fake.refuse_create -= 1
                        return self._send(429, {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "message": "Enqueued tokens limit reached"}})
                    if fake.create_gone > 0:  # the exact answer Google gave on 9 November 2026
                        fake.create_gone -= 1
                        return self._send(404, {"error": {"code": 404, "status": "NOT_FOUND", "message": "Requested entity was not found."}})
                    source = body["batch"]["input_config"]["file_name"]
                    name = f"batches/b{len(fake.batches) + 1}"
                    fake.batches[name] = {"source": source, "display": body["batch"]["display_name"], "cancelled": False}
                    if fake.create_then_drop > 0:
                        fake.create_then_drop -= 1
                        return self._send(503, {"error": {"code": 503, "status": "UNAVAILABLE", "message": "The service is currently unavailable."}})
                    return self._send(200, {"name": name, "metadata": {"name": name, "displayName": body["batch"]["display_name"], "state": "BATCH_STATE_PENDING"}})
                if path.endswith(":cancel"):
                    fake.batches[path[len("/v1beta/"):-len(":cancel")]]["cancelled"] = True
                    return self._send(200, {})
                return self._send(404, {"error": {"code": 404, "message": "no such call"}})

            def do_GET(self):
                path = self.path
                fake.calls.append(f"GET {path.split('?')[0]}")
                if path.startswith("/v1beta/batches?"):
                    items = [{"name": name, "metadata": {"name": name, "displayName": batch["display"]}} for name, batch in fake.batches.items()]
                    return self._send(200, {"operations": items})
                if path.startswith("/v1beta/batches/"):
                    name = path[len("/v1beta/"):]
                    batch = fake.batches.get(name)
                    if batch is None:
                        return self._send(404, {"error": {"code": 404, "message": "not found"}})
                    if batch["cancelled"]:
                        return self._send(200, {"name": name, "metadata": {"state": "BATCH_STATE_CANCELLED"}, "done": True})
                    if not fake.finished:
                        return self._send(200, {"name": name, "metadata": {"state": "BATCH_STATE_RUNNING", "batchStats": {"requestCount": "4", "pendingRequestCount": "4"}}})
                    if fake.finish != "BATCH_STATE_SUCCEEDED":
                        return self._send(200, {"name": name, "metadata": {"state": fake.finish}, "done": True})
                    out = f"files/out-{name.split('/')[-1]}"
                    fake.files[out] = fake.answer_file(fake.files[batch["source"]])
                    return self._send(200, {"name": name, "done": True, "metadata": {"state": "BATCH_STATE_SUCCEEDED", "output": {"responsesFile": out}},
                                            "response": {"responsesFile": out}})
                if path.startswith("/download/v1beta/files/"):
                    name = path[len("/download/v1beta/"):path.index(":download")]
                    if fake.download_gone:
                        return self._send(403, {"error": {"code": 403, "status": "PERMISSION_DENIED",
                                                          "message": f"You do not have permission to access the File {name[6:]} or it may not exist."}})
                    return self._send(200, raw=fake.files[name])
                return self._send(404, {"error": {"code": 404, "message": "no such call"}})

            def do_DELETE(self):
                fake.calls.append(f"DELETE {self.path}")
                return self._send(200, {})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def answer(self, key: str, request: Dict[str, Any]) -> Dict[str, Any]:
        """Google's answer to one request: the test's values for its JSON keys ("" for the others)."""
        keys = [name for name in request["generationConfig"]["responseJsonSchema"]["properties"] if name != "uncertain_fields"]
        given = self.answers.get(key, {})
        return _envelope({name: given.get(name, "") for name in keys})

    def answer_file(self, source: bytes) -> bytes:
        lines = []
        for raw in source.decode("utf-8").splitlines():
            line = json.loads(raw)
            self.keys_seen.append(line["key"])
            if line["key"] in self.drop:
                continue
            if line["key"] in self.fail:
                lines.append({"key": line["key"], "error": {"code": 500, "message": "internal"}})
                continue
            lines.append({"key": line["key"], "response": self.answer(line["key"], line["request"])})
        return "".join(json.dumps(line) + "\n" for line in lines).encode("utf-8")

    def close(self) -> None:
        self.server.shutdown()


def _envelope(payload: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": json.dumps(dict(payload, uncertain_fields=[]))}]}}],
        "usageMetadata": {"promptTokenCount": 100, "candidatesTokenCount": 10},
    }


@pytest.fixture()
def google(monkeypatch):
    fake = FakeGoogle()
    monkeypatch.setattr(gemini_batch, "API_BASE", f"http://127.0.0.1:{fake.port}")
    yield fake
    fake.close()


@pytest.fixture()
def now_requests(monkeypatch):
    """Ordinary (full price) requests, answered here: {sheet path name: values}; each call is listed."""
    from src.generic import handwriting

    calls: List[Dict[str, Any]] = []
    answers: Dict[str, Dict[str, str]] = {}

    def post_generate(api_key, model, body, timeout_seconds=45.0, max_retries=2):
        request = json.loads(body.decode("utf-8"))
        keys = [name for name in request["generationConfig"]["responseJsonSchema"]["properties"] if name != "uncertain_fields"]
        calls.append({"keys": keys, "model": model, "timeout": timeout_seconds})
        values = answers.get(model, answers.get("all", {}))
        return json.dumps(_envelope({name: values.get(name, "") for name in keys})).encode("utf-8")

    monkeypatch.setattr(handwriting, "post_generate", post_generate)
    return calls, answers


FAKE_PACK_WORKER = r"""
import pathlib, sys
import numpy as np
from src.generic import handwriting

input_dir, output_dir, template, batch_dir = map(pathlib.Path, sys.argv[1:5])

class Aligner:
    def __init__(self, snapshot_path, template_dir, document, resource_config):
        pass
    def crops(self, path, zones):
        return [np.full((20, 80), 240, np.uint8) for _ in zones]
    def zone_crops(self, image, matrix, zones):
        return self.crops(None, zones)

handwriting._Aligner = Aligner
handwriting.run_handwriting_extraction(input_dir, output_dir, template, info_threads=1, engine="ai-batch", batch_dir=batch_dir)
"""


@pytest.fixture()
def fake_pack_worker(monkeypatch):
    """The packing worker with pictures made here (the sheets are not real scans)."""
    real_popen = subprocess.Popen

    def popen(command, *args, **kwargs):
        if "--handwritingOnly" not in command or command[command.index("--hwEngine") + 1] != "ai-batch":
            return real_popen(command, *args, **kwargs)
        return real_popen([
            sys.executable, "-c", FAKE_PACK_WORKER, command[command.index("-i") + 1], command[command.index("--outputDir") + 1],
            command[command.index("--template") + 1], command[command.index("--aiBatchDir") + 1],
        ], *args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", popen)


@pytest.fixture()
def client(tmp_path, monkeypatch):
    import agent.ai_batches as batches

    monkeypatch.setattr(batches, "CHECK_EVERY", 3600.0)  # checks come from Check now in these tests
    monkeypatch.setattr(batches, "TICK", 0.05)
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-that-is-never-sent-anywhere")
    from agent.app import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


def _seed(root: Path, readings=READINGS, unsure=UNSURE) -> Path:
    """A finished batch read offline (both boxes), result files written."""
    from src.generic import export

    out = root / "results"
    record = out / ".crator"
    (record / "template").mkdir(parents=True)
    inputs = root / "inputs"
    inputs.mkdir(exist_ok=True)
    meta = normalize_crator({"fields": [], "zones": [dict(BAND), dict(NAME)]}, PAGE)
    columns = CONTACT + ["Participant_Name"]
    summary = {
        "format": 1, "app": "CRATOR", "created": "2026-11-09T10:00:00+00:00", "templateName": "Contact", "templateId": "contact",
        "inputDir": str(inputs), "outputDir": str(out), "columns": columns, "pageDimensions": PAGE,
        "counts": {"total": len(readings), "ok": len(readings), "review": 0, "error": 0},
        "handwriting": {"choice": "local", "engine": "local", "offline": ["Contact details", "Participant_Name"], "ai": [], "skipped": [], "aiReadOffline": ["Contact details"]},
    }
    (record / "run.json").write_text(json.dumps(summary), encoding="utf-8")
    (record / "template" / "template.json").write_text(json.dumps({"pageDimensions": PAGE, "crator": meta}), encoding="utf-8")
    sheets, rows = [], []
    for index, values in enumerate(readings):
        path = inputs / f"S{index}.jpg"
        path.write_bytes(b"not an image")
        sheets.append({"i": index, "file": path.name, "rel": path.name, "path": str(path), "folder": "inputs", "status": "ok", "issues": [],
                       "values": {column: "" for column in columns}, "M": [[1, 0, 0], [0, 1, 0], [0, 0, 1]]})
        rows.append({"path": str(path), "rel": path.name, "values": dict(values), "uncertain": list(unsure.get(index, [])), "crossed": [], "error": ""})
    (record / "sheets.jsonl").write_text("".join(json.dumps(row) + "\n" for row in sheets), encoding="utf-8")
    (record / "handwriting.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    export.build_outputs(out, formats=["csv"])
    return out


def _open(client, out: Path) -> str:
    response = client.post("/api/runs/open", json={"dir": str(out)}, headers=ORIGIN)
    assert response.status_code == 200, response.text
    return response.json()["dir"]


def _batch(client, run: str) -> Dict[str, Any]:
    return client.get("/api/runs/ai-batch", params={"dir": run}).json()["batch"]


def _until(client, run: str, states, seconds: float = 30.0, check: bool = False) -> Dict[str, Any]:
    deadline = time.time() + seconds
    batch = None
    while time.time() < deadline:
        batch = _batch(client, run)
        if batch and batch["state"] in states and not batch.get("checking"):
            return batch
        if check and batch and batch["state"] not in ("packing",) and not batch.get("checking"):
            client.post("/api/runs/ai-batch/check", json={"dir": run}, headers=ORIGIN)
        time.sleep(0.1)
    raise AssertionError(f"the batch did not reach {states}: {batch}")


def _until_true(client, run: str, test, seconds: float = 30.0, check: bool = False) -> Dict[str, Any]:
    """Wait until ``test(batch)`` holds (asking for a check now and then when ``check``)."""
    deadline = time.time() + seconds
    batch = None
    while time.time() < deadline:
        batch = _batch(client, run)
        if batch and test(batch):
            return batch
        if check and batch and not batch.get("checking"):
            client.post("/api/runs/ai-batch/check", json={"dir": run}, headers=ORIGIN)
        time.sleep(0.1)
    raise AssertionError(f"the batch never got there: {batch}")


def _values(client, run: str) -> Dict[int, Dict[str, Any]]:
    return {row["i"]: row for row in client.get("/api/runs/sheets", params={"dir": run}).json()["sheets"]}


def _csv(out: Path) -> List[Dict[str, str]]:
    with open(out / "results.csv", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


# ---------------------------------------------------------------- the whole way


def test_a_batch_goes_to_google_waits_and_its_answers_are_laid_over_the_offline_readings(client, tmp_path, google, now_requests, fake_pack_worker):
    """Packed, uploaded, created (after Google's queue was full once), checked, downloaded, merged; a sheet
    Google did not answer and one it answered with an error are read now (full price); a value corrected
    while waiting is not replaced; the result files are written when AI is in; Google's files are deleted."""
    out = _seed(tmp_path)
    run = _open(client, out)
    google.refuse_create = 1
    google.answers = {
        "s0": {"parent_name": "NEHA VERMA", "mobile_number": "7012345643", "email_id": "neha@gmail.com"},
        "s1": {"parent_name": "RAVI KUMAR", "mobile_number": "98765 43210", "email_id": "ravi@gmail.com", "participant_name": "ASHA RANI"},
        "s3": {"parent_name": "JOHN P", "mobile_number": "9123456789", "email_id": "john@gmail.com"},
    }
    google.drop = ["s2"]
    google.fail = ["s3"]
    calls, answers = now_requests
    answers["all"] = {"parent_name": "NOW", "mobile_number": "9876543211", "email_id": "now@gmail.com"}

    started = client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"], "infoThreads": 1}, headers=ORIGIN)
    assert started.status_code == 200, started.text
    # Google's queue is full at first: the batch waits and is sent at a later check.
    # The part's "full" is saved a moment before the batch's message says so: wait for both, and check the reading
    # waited on (reading again could already find the next check sending it).
    deadline = time.time() + 30
    while True:
        created = len(google.batches)
        batch = _batch(client, run) or {}
        if batch.get("full") and "full" in batch.get("message", ""):
            break
        assert time.time() < deadline, batch
        time.sleep(0.05)
    assert batch["state"] == "sending" and created == 0
    batch = _until_true(client, run, lambda batch: batch["state"] == "waiting" and batch["google"] == ["RUNNING"], check=True)
    assert batch["sheets"] == 4 and batch["googleCounts"]["requests"] == 4
    assert batch["lastChecked"] and batch["sent"]
    # Handwriting cannot be read while the batch waits (both write the readings).
    refused = client.post("/api/runs/handwriting", json={"dir": run, "engine": "local"}, headers=ORIGIN)
    assert refused.status_code == 409 and "waiting for AI" in refused.json()["detail"]
    # Corrected while waiting: AI's answer for it is not used.
    edit = client.post("/api/runs/sheet/edit", json={"dir": run, "i": 0, "values": {"Parent_Name": "Teacher's correction"}}, headers=ORIGIN)
    assert edit.status_code == 200, edit.text
    (out / "results.csv").unlink()

    google.finished = True
    batch = _until(client, run, ("done",), check=True)
    rows = _values(client, run)
    # s0: AI's values; the corrected name stays; the mobile number AI read differently is flagged.
    assert rows[0]["values"] == {"Parent_Name": "Teacher's correction", "Mobile_Number": "7012345643", "Email_ID": "neha@gmail.com", "Participant_Name": "ANYA"}
    assert [(item["col"], item["code"], item["msg"]) for item in rows[0]["issues"]] == [
        ("Mobile_Number", "hw_disagree", "AI and the offline reader read different numbers: offline read 7012345648")]
    # s1: the flagged participant name (a box set to Offline) went too; the same number written otherwise is not a disagreement.
    assert rows[1]["values"] == {"Parent_Name": "RAVI KUMAR", "Mobile_Number": "98765 43210", "Email_ID": "ravi@gmail.com", "Participant_Name": "ASHA RANI"}
    assert rows[1]["issues"] == []
    # s2 (no line) and s3 (an error line) were read now, at full price, with the same request.
    assert sorted(len(call["keys"]) for call in calls) == [3, 3]
    assert rows[2]["values"]["Parent_Name"] == "NOW" and rows[3]["values"]["Parent_Name"] == "NOW"
    # s2: "+91 98765 43211" offline and 9876543211 now are the same number; s3's sure 9123456789 is not.
    assert rows[2]["issues"] == []
    assert [(item["col"], item["code"]) for item in rows[3]["issues"]] == [("Mobile_Number", "hw_disagree")]
    assert batch["result"]["sheets"] == 4 and batch["result"]["now"] == 2 and batch["result"]["failed"] == 0
    assert batch["result"]["tokens"] == {"batchIn": 200, "batchOut": 20, "nowIn": 200, "nowOut": 20}
    assert batch["result"]["costUsd"] == round((200 * 0.25 + 20 * 1.5) / 1e6 * 0.5 + (200 * 0.25 + 20 * 1.5) / 1e6, 4)
    assert batch["filesWritten"] is True
    assert [row["Parent_Name"] for row in _csv(out)] == ["Teacher's correction", "RAVI KUMAR", "NOW", "NOW"]
    assert sorted(google.keys_seen) == ["s0", "s1", "s2", "s3"]
    # One batch created (the refused attempt created nothing); Google's files deleted after use.
    assert sum(1 for call in google.calls if call.endswith(":batchGenerateContent")) == 2 and len(google.batches) == 1
    assert {"DELETE /v1beta/files/in1", "DELETE /v1beta/files/out-b1"} <= set(google.calls)
    # The large request file is gone; the manifest and the answers stay.
    batch_dir = ai_batch.batch_root(out) / batch["id"]
    assert not (batch_dir / "part-001.jsonl").exists() and (batch_dir / ai_batch.MANIFEST_FILE).is_file()
    record = json.loads((out / ".crator" / "run.json").read_text(encoding="utf-8"))["handwriting"]["aiBatch"]
    assert record["sheetsRead"] == 4 and record["readNow"] == 2 and record["cancelled"] is False
    # The list of results shows it; the run is no longer waiting.
    listed = next(item for item in client.get("/api/runs").json()["runs"] if item["dir"] == run)
    assert listed["aiBatch"]["state"] == "done"
    assert client.get("/api/ai-batches").json()["batches"] == []
    # The batch engine is not a reading of its own on the handwriting endpoint.
    assert client.post("/api/runs/handwriting", json={"dir": run, "engine": "ai-batch"}, headers=ORIGIN).status_code == 400


PRINTED = {
    "id": "z_printed", "kind": "handwriting", "name": "Printed details", "engine": "gemini", "printed": True, "rect": [0, 180, 1000, 180],
    "outputs": [{"name": "Participant_Name_Printed", "rect": [10, 218, 600, 60]}, {"name": "Section_Printed", "rect": [140, 294, 100, 58]}],
}


def _seed_printed(root: Path) -> Path:
    """A batch read offline with a printed-details zone (ADR-055); sheet 0 written on (marked), sheet 1 not."""
    from src.generic import export

    out = root / "results"
    record = out / ".crator"
    (record / "template").mkdir(parents=True)
    inputs = root / "inputs"
    inputs.mkdir(exist_ok=True)
    meta = normalize_crator({"fields": [], "zones": [dict(BAND), dict(PRINTED)]}, PAGE)
    assert meta["zones"][1].get("printed") is True
    columns = CONTACT + ["Participant_Name_Printed", "Section_Printed"]
    summary = {
        "format": 1, "app": "CRATOR", "created": "2026-11-11T10:00:00+00:00", "templateName": "Printed", "templateId": "printed",
        "inputDir": str(inputs), "outputDir": str(out), "columns": columns, "pageDimensions": PAGE, "counts": {"total": 2, "ok": 2, "review": 0, "error": 0},
        "handwriting": {"choice": "local", "engine": "local", "offline": ["Contact details", "Printed details"], "ai": [], "skipped": [], "aiReadOffline": ["Contact details"]},
    }
    (record / "run.json").write_text(json.dumps(summary), encoding="utf-8")
    (record / "template" / "template.json").write_text(json.dumps({"pageDimensions": PAGE, "crator": meta}), encoding="utf-8")
    sheets, rows = [], []
    for index in range(2):
        path = inputs / f"S{index}.jpg"
        path.write_bytes(b"not an image")
        sheets.append({"i": index, "file": path.name, "rel": path.name, "path": str(path), "folder": "inputs", "status": "ok", "issues": [],
                       "values": {column: "" for column in columns}, "M": [[1, 0, 0], [0, 1, 0], [0, 0, 1]]})
        rows.append({"path": str(path), "rel": path.name, "uncertain": [], "crossed": [], "error": "",
                     "values": dict(READINGS[index], Participant_Name_Printed=f"PRINTED {index} 1325", Section_Printed="A"),
                     **({"marked": ["Participant_Name_Printed", "Section_Printed"]} if index == 0 else {})})
    (record / "sheets.jsonl").write_text("".join(json.dumps(row) + "\n" for row in sheets), encoding="utf-8")
    (record / "handwriting.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    export.build_outputs(out, formats=["csv"])
    return out


def test_printed_details_go_in_a_part_of_their_own_read_with_the_stronger_model(client, tmp_path, google, now_requests, fake_pack_worker):
    """ADR-055: a sheet a student wrote on sends its printed details alone (key "s0-p"), in a part of their own that
    Google reads with handwriting.PRINTED_MODEL (low thinking); its answer is laid over the sheet with the other one, and
    the sheet is counted once. Sheet 1 (not written on) sends no printed details."""
    from src.generic.handwriting import PRINTED_MODEL

    out = _seed_printed(tmp_path)
    run = _open(client, out)
    google.answers = {
        "s0": {"parent_name": "NEHA VERMA", "mobile_number": "7012345648", "email_id": "neha@gmail.com"},
        "s0-p": {"participant_name_printed": "Pihuli Malkani", "participant_name_printed_as_printed": "PIHUL MALKANI",
                 "section_printed": "A", "section_printed_as_printed": "A"},
        "s1": {"parent_name": "RAVI KUMAR", "mobile_number": "9876543210", "email_id": "ravi@gmail.com"},
    }
    started = client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"], "infoThreads": 1}, headers=ORIGIN)
    assert started.status_code == 200, started.text
    batch = _until_true(client, run, lambda batch: batch["state"] == "waiting" and batch["stages"]["partsAtGoogle"] == 2, check=True)
    assert batch["sheets"] == 2 and batch["stages"]["sent"] == 2  # the printed request is no sheet of its own
    created = sorted(call for call in google.calls if call.endswith(":batchGenerateContent"))
    assert created == sorted([f"POST /v1beta/models/{PRINTED_MODEL}:batchGenerateContent", "POST /v1beta/models/gemini-3.1-flash-lite:batchGenerateContent"])
    lines = [json.loads(line) for data in google.files.values() for line in data.decode("utf-8").splitlines()]
    printed = next(line for line in lines if line["key"] == "s0-p")["request"]
    assert printed["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "low"}
    assert set(printed["generationConfig"]["responseJsonSchema"]["properties"]) >= {"participant_name_printed", "section_printed_as_printed"}
    contact = next(line for line in lines if line["key"] == "s0")["request"]
    assert "thinkingConfig" not in contact["generationConfig"] and "participant_name_printed" not in contact["generationConfig"]["responseJsonSchema"]["properties"]

    google.finished = True
    batch = _until(client, run, ("done",), check=True)
    assert sorted(google.keys_seen) == ["s0", "s0-p", "s1"]
    rows = _values(client, run)
    assert rows[0]["values"]["Participant_Name_Printed"] == "Pihuli Malkani" and rows[0]["values"]["Parent_Name"] == "NEHA VERMA"
    assert [(item["col"], item["code"]) for item in rows[0]["issues"]] == [("Participant_Name_Printed", "hw_corrected")]
    assert rows[1]["values"]["Participant_Name_Printed"] == "PRINTED 1 1325" and rows[1]["issues"] == []
    assert batch["result"]["sheets"] == 2 and batch["result"]["failed"] == 0 and now_requests[0] == []
    # Each part at its own model's price (three requests of 100 tokens in, 10 out; half price in a batch).
    assert batch["result"]["costUsd"] == round(((200 * 0.25 + 20 * 1.5) + (100 * 0.75 + 10 * 3.75)) / 1e6 * 0.5, 4)
    assert [row["Correction"] for row in _csv(out)] == ["Participant_Name_Printed", ""]


def test_printed_details_google_did_not_answer_are_read_now_with_the_stronger_model(client, tmp_path, google, now_requests, fake_pack_worker):
    from src.generic.handwriting import PRINTED_MODEL, PRINTED_TIMEOUT

    out = _seed_printed(tmp_path)
    run = _open(client, out)
    google.answers = {"s0": {"parent_name": "NEHA VERMA", "mobile_number": "7012345648", "email_id": "neha@gmail.com"},
                      "s1": {"parent_name": "RAVI KUMAR", "mobile_number": "9876543210", "email_id": "ravi@gmail.com"}}
    google.drop = ["s0-p"]
    calls, answers = now_requests
    answers[PRINTED_MODEL] = {"participant_name_printed": "PIHUL MALKANI", "participant_name_printed_as_printed": "PIHUL MALKANI",
                              "section_printed": "B", "section_printed_as_printed": "-"}
    assert client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"], "infoThreads": 1}, headers=ORIGIN).status_code == 200
    _until_true(client, run, lambda batch: batch["state"] == "waiting" and batch["stages"]["partsAtGoogle"] == 2, check=True)
    google.finished = True
    batch = _until(client, run, ("done",), check=True)
    assert [(call["model"], call["timeout"]) for call in calls] == [(PRINTED_MODEL, PRINTED_TIMEOUT)]
    assert "section_printed_as_printed" in calls[0]["keys"]
    rows = _values(client, run)
    # The print read again by AI (the offline reading had taken in a number); the section written over "-" is named.
    assert rows[0]["values"]["Participant_Name_Printed"] == "PIHUL MALKANI" and rows[0]["values"]["Section_Printed"] == "B"
    assert [(item["col"], item["code"]) for item in rows[0]["issues"]] == [("Section_Printed", "hw_corrected")]
    assert batch["result"]["sheets"] == 2 and batch["result"]["failed"] == 0


def test_a_batch_that_expires_is_read_now_at_full_price(client, tmp_path, google, now_requests, fake_pack_worker):
    """Owner's choice for a batch Google did not finish (48 hours: no answers): every sheet of it is read at once."""
    out = _seed(tmp_path)
    run = _open(client, out)
    calls, answers = now_requests
    answers["all"] = {"parent_name": "NOW", "mobile_number": "", "email_id": "now@gmail.com"}
    assert client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"]}, headers=ORIGIN).status_code == 200
    _until(client, run, ("waiting",), check=True)
    google.finished, google.finish = True, "BATCH_STATE_EXPIRED"
    batch = _until(client, run, ("done",), check=True)
    assert len(calls) == 4 and batch["result"]["now"] == 4
    assert "expired" in " ".join(batch["result"]["notes"])
    rows = _values(client, run)
    assert [rows[index]["values"]["Parent_Name"] for index in range(4)] == ["NOW"] * 4
    # AI read no mobile number: the sure offline numbers stay, flagged (the readers disagree, never silently).
    assert rows[0]["values"]["Mobile_Number"] == "7012345648"
    assert ("Mobile_Number", "icr_low") in [(item["col"], item["code"]) for item in rows[0]["issues"]]


def test_a_cancelled_batch_reads_nothing_at_full_price_and_writes_the_files(client, tmp_path, google, now_requests, fake_pack_worker):
    out = _seed(tmp_path)
    run = _open(client, out)
    (out / "results.csv").unlink()
    calls, _answers = now_requests
    assert client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"]}, headers=ORIGIN).status_code == 200
    _until(client, run, ("waiting",), check=True)
    cancelled = client.post("/api/runs/ai-batch/cancel", json={"dir": run}, headers=ORIGIN)
    assert cancelled.status_code == 200, cancelled.text
    batch = _until(client, run, ("cancelled",))
    assert google.batches["batches/b1"]["cancelled"] is True and calls == []
    assert batch["filesWritten"] is True and [row["Parent_Name"] for row in _csv(out)] == ["NEHA", "RAVI", "MEENA", "JOHN"]
    assert client.post("/api/runs/ai-batch/cancel", json={"dir": run}, headers=ORIGIN).status_code == 409


def test_a_batch_created_just_before_crator_stopped_is_adopted_not_paid_twice(tmp_path, google, now_requests, fake_pack_worker, monkeypatch):
    """CRATOR named the job and Google created it, but the answer never came back (CRATOR stopped): at
    the next check the job is found by its name instead of being created again."""
    import agent.ai_batches as batches

    monkeypatch.setattr(batches, "TICK", 0.05)
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-that-is-never-sent-anywhere")
    from agent.app import create_app

    out = _seed(tmp_path)
    with TestClient(create_app()) as client:
        run = _open(client, out)
        assert client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"]}, headers=ORIGIN).status_code == 200
        batch = _until(client, run, ("waiting",), check=True)
    # As if the answer to the creation had been lost: the part is only named.
    path = batches.state_path(Path(run))
    state = json.loads(path.read_text(encoding="utf-8"))
    part = state["parts"][0]
    part.update(step="creating", job=None)
    state["state"] = "sending"
    path.write_text(json.dumps(state), encoding="utf-8")
    google.finished = True
    google.answers = {key: {"parent_name": "AI"} for key in ("s0", "s1", "s2", "s3")}
    with TestClient(create_app()) as client:  # the agent starts again: the batch is still on its list
        batch = _until(client, run, ("done",), check=True)
    assert len(google.batches) == 1 and batch["result"]["sheets"] == 4 and now_requests[0] == []


def test_without_a_key_the_batch_waits_with_a_reason_and_goes_on_when_tried_again(client, tmp_path, google, now_requests, fake_pack_worker):
    """The key was removed while the batch waited: it stops with the reason (nothing is lost) and goes on
    from where it was with Try again once a key is back."""
    out = _seed(tmp_path)
    run = _open(client, out)
    assert client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"]}, headers=ORIGIN).status_code == 200
    _until(client, run, ("waiting",), check=True)
    batches = client.app.state.ai_batches
    real_key = batches.key
    batches.key = lambda: ("", "")
    client.post("/api/runs/ai-batch/check", json={"dir": run}, headers=ORIGIN)
    batch = _until(client, run, ("error",))
    assert "No AI key" in batch["message"]
    # Not checked again by itself while it waits for a key.
    time.sleep(0.3)
    assert _batch(client, run)["state"] == "error"
    batches.key = real_key
    google.finished = True
    batch = _until(client, run, ("done",), check=True)
    assert batch["result"]["sheets"] == 4 and len(google.batches) == 1


def test_a_batch_cannot_start_twice(client, tmp_path, google, fake_pack_worker):
    out = _seed(tmp_path)
    run = _open(client, out)
    assert client.post("/api/runs/ai-batch", json={"dir": run}, headers=ORIGIN).status_code == 200
    second = client.post("/api/runs/ai-batch", json={"dir": run}, headers=ORIGIN)
    assert second.status_code == 409 and ("already waiting" in second.json()["detail"] or "busy" in second.json()["detail"])
    _until(client, run, ("waiting",), check=True)
    assert len(google.batches) == 1


@pytest.fixture()
def no_ai_key(monkeypatch):
    """No key anywhere: not in the environment, the settings file or Windows' credential store."""
    import pathlib

    for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    real_read_text = pathlib.Path.read_text

    def read_text(self, *args, **kwargs):
        if self.name == "gemini_config.json":
            raise FileNotFoundError(str(self))
        return real_read_text(self, *args, **kwargs)

    monkeypatch.setattr(pathlib.Path, "read_text", read_text)
    try:
        import win32cred  # type: ignore[import-not-found]

        monkeypatch.setattr(win32cred, "CredRead", lambda *_args, **_kwargs: (_ for _ in ()).throw(OSError("no credential")))
    except ImportError:
        pass


def test_a_batch_needs_a_key_to_start(client, tmp_path, no_ai_key):
    out = _seed(tmp_path)
    run = _open(client, out)
    response = client.post("/api/runs/ai-batch", json={"dir": run}, headers=ORIGIN)
    assert response.status_code == 400 and "No AI key" in response.json()["detail"]
    assert _batch(client, run) is None


def test_a_batch_is_named_and_the_list_shows_the_name(client, tmp_path):
    out = _seed(tmp_path)
    run = _open(client, out)
    named = client.post("/api/runs/label", json={"dir": run, "label": "  Delhi   schools — day 2  "}, headers=ORIGIN)
    assert named.status_code == 200 and named.json()["label"] == "Delhi schools — day 2"
    listed = next(item for item in client.get("/api/runs").json()["runs"] if item["dir"] == run)
    assert listed["label"] == "Delhi schools — day 2" and listed["name"] == "results" and listed["aiBatch"] is None
    assert client.get("/api/runs/summary", params={"dir": run}).json()["summary"]["label"] == "Delhi schools — day 2"
    assert client.post("/api/runs/label", json={"dir": run, "label": ""}, headers=ORIGIN).json()["label"] == ""
    assert next(item for item in client.get("/api/runs").json()["runs"] if item["dir"] == run)["label"] == ""


def test_the_agent_checks_by_itself_every_interval_without_a_click(client, tmp_path, google, now_requests, fake_pack_worker, monkeypatch):
    """The owner: CRATOR asks Google every two minutes for each batch (shortened here); no Check now needed."""
    import agent.ai_batches as batches

    monkeypatch.setattr(batches, "CHECK_EVERY", 0.3)
    out = _seed(tmp_path)
    run = _open(client, out)
    assert client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"]}, headers=ORIGIN).status_code == 200
    batch = _until_true(client, run, lambda batch: batch["state"] == "waiting" and batch["google"] == ["RUNNING"])
    assert batch["checkEvery"] == 0.3 and batch["nextCheck"] and batch["lastChecked"]
    checks = sum(1 for call in google.calls if call.startswith("GET /v1beta/batches/"))
    time.sleep(1.2)
    assert sum(1 for call in google.calls if call.startswith("GET /v1beta/batches/")) >= checks + 2
    google.finished = True
    batch = _until(client, run, ("done",))
    assert batch["result"]["sheets"] == 4


def test_processing_the_folder_again_cancels_its_waiting_batch_at_google(client, tmp_path, google, now_requests, fake_pack_worker):
    """The batch is processed again into the same folder: its answers would belong to sheets that are no
    longer there, so the waiting batch is cancelled at Google and no result files are written for it."""
    out = _seed(tmp_path)
    run = _open(client, out)
    (out / "results.csv").unlink()
    assert client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"]}, headers=ORIGIN).status_code == 200
    _until(client, run, ("waiting",), check=True)
    client.app.state.ai_batches.supersede(Path(run))
    batch = _batch(client, run)
    assert batch["state"] == "cancelled" and "processed again" in batch["message"]
    assert google.batches["batches/b1"]["cancelled"] is True and not (out / "results.csv").exists()
    assert client.get("/api/ai-batches").json()["batches"] == []
    # A batch whose run changed under it (its record is newer) is superseded at its next check too.
    assert client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"]}, headers=ORIGIN).status_code == 200
    _until(client, run, ("waiting",), check=True)
    summary_path = out / ".crator" / "run.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    summary["created"] = "2026-11-09T12:00:00+00:00"
    summary_path.write_text(json.dumps(summary), encoding="utf-8")
    batch = _until(client, run, ("cancelled",), check=True)
    assert google.batches["batches/b2"]["cancelled"] is True and now_requests[0] == []


def test_the_files_of_a_finished_batch_are_rewritten_with_every_format_it_had(client, tmp_path, google, now_requests, fake_pack_worker):
    """The batch had an Excel file too: both files are written again with AI's answers."""
    from src.generic import export

    out = _seed(tmp_path)
    export.build_outputs(out, formats=["csv", "xlsx"])
    run = _open(client, out)
    google.answers = {key: {"parent_name": f"AI {key}"} for key in ("s0", "s1", "s2", "s3")}
    assert client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"]}, headers=ORIGIN).status_code == 200
    _until(client, run, ("waiting",), check=True)
    google.finished = True
    _until(client, run, ("done",), check=True)
    import openpyxl

    sheet = openpyxl.load_workbook(out / "results.xlsx")["Results"]
    header = [cell.value for cell in sheet[1]]
    assert sheet.cell(2, header.index("Parent_Name") + 1).value == "AI s0"
    assert _csv(out)[3]["Parent_Name"] == "AI s3"


def test_a_request_file_google_no_longer_has_is_uploaded_again_not_paid_at_full_price(client, tmp_path, google, now_requests, fake_pack_worker):
    """Google deleted the uploaded file before the batch was created (it keeps files 48 hours) and answers
    404 "Requested entity was not found.": the file is uploaded again and the batch created; nothing is
    read at the full price."""
    out = _seed(tmp_path)
    run = _open(client, out)
    google.create_gone = 1
    assert client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"]}, headers=ORIGIN).status_code == 200
    _until(client, run, ("waiting",), check=True)
    assert sum(1 for call in google.calls if call == "POST /upload/v1beta/files") == 2 and len(google.batches) == 1
    google.finished = True
    google.answers = {key: {"parent_name": "AI"} for key in ("s0", "s1", "s2", "s3")}
    batch = _until(client, run, ("done",), check=True)
    assert batch["result"]["now"] == 0 and now_requests[0] == []


def test_answers_google_has_deleted_are_read_now(client, tmp_path, google, now_requests, fake_pack_worker):
    """The answers were deleted at Google before CRATOR downloaded them (closed for more than 2 days):
    Google answers 403 "... or it may not exist", which is not a refused key; the sheets are read now."""
    out = _seed(tmp_path)
    run = _open(client, out)
    calls, answers = now_requests
    answers["all"] = {"parent_name": "NOW"}
    assert client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"]}, headers=ORIGIN).status_code == 200
    _until(client, run, ("waiting",), check=True)
    google.finished, google.download_gone = True, True
    batch = _until(client, run, ("done",), check=True)
    assert batch["result"]["now"] == 4 and len(calls) == 4
    assert "deleted the answers" in " ".join(batch["result"]["notes"])


def test_google_errors_say_whether_a_file_is_gone_or_the_key_refused():
    gone = gemini_batch.GoogleError("Google refused (HTTP 403, PERMISSION_DENIED): You do not have permission to access the File x or it may not exist.", 403, "PERMISSION_DENIED")
    assert gone.gone and not gone.key_refused
    refused = gemini_batch.GoogleError("Google refused (HTTP 403, PERMISSION_DENIED): Method doesn't allow unregistered callers", 403, "PERMISSION_DENIED")
    assert refused.key_refused and not refused.gone
    assert gemini_batch.GoogleError("x", 404, "NOT_FOUND").gone
    assert gemini_batch.GoogleError("x", 429, "RESOURCE_EXHAUSTED").full
    assert gemini_batch.GoogleError("x", 0).unreachable


def test_a_large_batch_goes_as_parts_uploaded_side_by_side(client, tmp_path, google, now_requests, fake_pack_worker, monkeypatch):
    """One upload to Google runs at about a third of the line's speed (9 November 2026: 127 KB/s alone, 406
    KB/s four at once), so a batch is cut into parts that upload side by side; each part is a Google job of
    its own, checked on its own; the batch is done when every part is in."""
    monkeypatch.setenv("CRATOR_AI_BATCH_PART_SHEETS", "2")
    out = _seed(tmp_path)
    run = _open(client, out)
    assert client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"]}, headers=ORIGIN).status_code == 200
    batch = _until(client, run, ("waiting",), check=True)
    assert batch["parts"] == 2 and batch["sheets"] == 4 and len(google.batches) == 2
    assert sum(1 for call in google.calls if call == "POST /upload/v1beta/files") == 2
    sources = sorted(json.loads(line)["key"] for name, data in google.files.items() if name.startswith("files/in") for line in data.decode("utf-8").splitlines())
    assert sources == ["s0", "s1", "s2", "s3"]  # every sheet in exactly one part
    google.finished = True
    google.answers = {key: {"parent_name": f"AI {key}"} for key in ("s0", "s1", "s2", "s3")}
    batch = _until(client, run, ("done",), check=True)
    assert batch["partsDone"] == 2 and batch["result"]["sheets"] == 4 and now_requests[0] == []
    assert [row["Parent_Name"] for row in _csv(out)] == ["AI s0", "AI s1", "AI s2", "AI s3"]


def test_a_creation_whose_answer_was_lost_is_found_by_its_name_not_created_twice(client, tmp_path, google, now_requests, fake_pack_worker):
    """Google created the job but the connection dropped before its answer came (503): the part stays "creating"
    and is looked up by its name at the next check, so the sheets are never sent, and paid for, twice."""
    out = _seed(tmp_path)
    run = _open(client, out)
    google.create_then_drop = 1
    assert client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"]}, headers=ORIGIN).status_code == 200
    batch = _until_true(client, run, lambda batch: "could not be reached" in batch["message"])
    assert batch["state"] == "sending" and len(google.batches) == 1
    batch = _until(client, run, ("waiting",), check=True)
    assert len(google.batches) == 1 and any(call.startswith("GET /v1beta/batches") and "?" not in call for call in google.calls)
    google.finished = True
    batch = _until(client, run, ("done",), check=True)
    assert len(google.batches) == 1 and batch["result"]["sheets"] == 4 and now_requests[0] == []


def test_a_part_that_fails_to_upload_does_not_hold_back_the_others(client, tmp_path, google, now_requests, fake_pack_worker, monkeypatch):
    """Each part starts at Google as soon as its upload is done (the owner's 2,726 sheets: the first parts
    were up at 45 s and waited until 130 s for the last). A part whose upload stopped tries again at a
    later check; the others are at Google meanwhile, and the batch says how far it is."""
    monkeypatch.setenv("CRATOR_AI_BATCH_PART_SHEETS", "2")
    out = _seed(tmp_path)
    run = _open(client, out)
    google.upload_fail = 1
    assert client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"]}, headers=ORIGIN).status_code == 200
    batch = _until_true(client, run, lambda batch: batch["stages"]["partsAtGoogle"] == 1 and batch["stages"]["partsToSend"] == 1)
    assert batch["state"] == "sending" and len(google.batches) == 1
    assert batch["stages"]["sent"] == 2 and batch["stages"]["total"] == 4
    batch = _until(client, run, ("waiting",), check=True)
    assert len(google.batches) == 2 and batch["stages"]["partsAtGoogle"] == 2 and batch["stages"]["sent"] == 4
    google.finished = True
    batch = _until(client, run, ("done",), check=True)
    assert batch["stages"] == {"total": 4, "sent": 4, "read": 4, "in": 4, "partsSent": 2, "partsAtGoogle": 0, "partsIn": 2, "partsToSend": 0}
    assert batch["result"]["sheets"] == 4


def test_the_answers_of_every_part_that_is_in_are_laid_over_in_one_go(client, tmp_path, google, now_requests, fake_pack_worker, monkeypatch):
    """One load and one write of the run for all the parts that are in (the owner's 11 parts took 8 seconds
    each, one after another); the counts of each part stay its own."""
    from src.generic import ai_batch as module

    monkeypatch.setenv("CRATOR_AI_BATCH_PART_SHEETS", "1")
    calls = []
    real = module.merge_answers

    def counting(folder, manifest, read):
        calls.append(sorted(read))
        return real(folder, manifest, read)

    monkeypatch.setattr(module, "merge_answers", counting)
    out = _seed(tmp_path)
    run = _open(client, out)
    google.answers = {key: {"parent_name": f"AI {key}"} for key in ("s0", "s1", "s2", "s3")}
    google.finished = True  # every part is finished at its first check (all four are checked in one round)
    assert client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"]}, headers=ORIGIN).status_code == 200
    batch = _until(client, run, ("done",), check=True)
    assert calls == [["s0", "s1", "s2", "s3"]]
    assert batch["parts"] == 4 and batch["result"]["sheets"] == 4
    state = json.loads((ai_batch.batch_root(out) / "state.json").read_text(encoding="utf-8"))
    assert [part["merged"]["sheets"] for part in state["parts"]] == [1, 1, 1, 1]


def test_a_new_part_is_checked_every_30_seconds_then_every_2_minutes(client):
    """Owner: "can we make this process any faster? the answers coming". Google answered his parts 1-4
    minutes after they were sent: a part is asked about every 30 s for its first half hour, then every 2 minutes."""
    import agent.ai_batches as batches

    manager = client.app.state.ai_batches
    manager._check_every = 120.0
    assert manager._check_interval({"submittedAt": time.time() - 60}) == batches.CHECK_FAST == 30.0
    assert manager._check_interval({"submittedAt": time.time() - batches.FAST_FOR - 1}) == 120.0


def test_the_screens_are_told_where_the_sheets_are():
    """How much is done and how much is left: sheets sent, read by Google (its own count of a part it is
    reading), in (laid over the readings), and the parts at each step."""
    from agent.ai_batches import brief

    state = {"state": "waiting", "sheets": 1000, "parts": [
        {"part": 1, "sheets": 250, "step": "merged"},
        {"part": 2, "sheets": 250, "step": "submitted", "googleCounts": {"requests": 250, "done": 100}},
        {"part": 3, "sheets": 250, "step": "submitted", "googleCounts": {"requests": 250, "done": 999}},
        {"part": 4, "sheets": 250, "step": "ready"},
    ]}
    assert brief(state)["stages"] == {"total": 1000, "sent": 750, "read": 600, "in": 250, "partsSent": 3, "partsAtGoogle": 2,
                                      "partsIn": 1, "partsToSend": 1}


def test_a_file_being_read_is_replaced_once_the_reader_lets_go(tmp_path, monkeypatch):
    """Windows refuses to replace a file another thread has open for reading at that instant (the list of
    waiting batches while the checking thread reads it; the readings while the Results screen reads them):
    the replace is tried again briefly instead of failing the step (seen in a test run, 9 November 2026)."""
    import os

    target = tmp_path / "list.json"
    target.write_text("old", encoding="utf-8")
    temp = tmp_path / "list.json.tmp"
    temp.write_text("new", encoding="utf-8")
    real = os.replace
    refusals = {"left": 3}

    def busy(source, destination):
        if refusals["left"]:
            refusals["left"] -= 1
            raise PermissionError(5, "Access is denied")
        return real(source, destination)

    monkeypatch.setattr(os, "replace", busy)
    ai_batch.replace_file(temp, target)
    assert target.read_text(encoding="utf-8") == "new" and not temp.exists()
    refusals["left"] = 99
    temp.write_text("newer", encoding="utf-8")
    with pytest.raises(PermissionError):
        ai_batch.replace_file(temp, target, attempts=3)
    assert target.read_text(encoding="utf-8") == "new" and not temp.exists()
