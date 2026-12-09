"""Paying twice for AI's answers (ADR-071): the 8 December 2026 state, the words, the agent's guard and what stays as before.

Office PC, 8 December 2026: a bundle read offline went to Google in one batch; Results then still showed its unsure values
with "Google batch" and "Read with AI" beside the error count, and the unsure sheets were read at once, then the whole run
was sent to Google again. Here: a run in that state (the batch done, 1 sheet AI could not read, 3 error sheets, the
contact box read offline), what the agent tells Results, the refusals of a re-send without ``resend: true``, a confirmed
re-send, the sheets AI could not read read on their own, and first sends exactly as before.

Google is the suite's stand-in (``test_ai_batch.FakeGoogle``) and the unsure reading the stand-in worker of
``test_ai_unsure``: no request leaves this computer.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Dict

import pytest

from src.generic import ai_batch, handwriting
from src.generic.ai_batch import about_rupees, estimate_usd, spent_rupees
from src.generic.ai_resend import answers_in, done_words, local_time, partly_answered, refusal
from src.generic.assemble import issue
from src.generic.fields import normalize_crator
from test_ai_batch import (  # noqa: F401  (fixtures: the agent, the stand-in Google, the pack worker)
    BAND, CONTACT, NAME, ORIGIN, PAGE, _batch, _open, _until, client, fake_pack_worker, google, now_requests,
)
from test_ai_unsure import fake_ai_worker  # noqa: F401  (fixture: the unsure reading's stand-in worker)

TOTAL = 30
ERRORS = (27, 28, 29)  # markers not found: never sent to AI, never a reason to read with AI
FIRST = ["ZORVIK", "TELMAR", "QUANEL", "VORANE"]
NOT_IN_FORM = (3, 9, 15, 21)  # AI reads a mobile number that is not one: AI's own doubt, still flagged after the batch


@pytest.fixture()
def failing_now(monkeypatch):
    """Reads at once (full price): refused while ``state["fail"]``; else answered. Each call is counted."""
    state = {"fail": True, "calls": 0}

    def post_generate(api_key, model, body, timeout_seconds=45.0, max_retries=2):
        state["calls"] += 1
        if state["fail"]:
            raise handwriting.HandwritingError("The AI reader returned no answer (stand-in)")
        request = json.loads(body.decode("utf-8"))
        keys = [name for name in request["generationConfig"]["responseJsonSchema"]["properties"] if name != "uncertain_fields"]
        values = {"parent_name": "VORANE K", "mobile_number": "9876543205", "email_id": "vorane5@gmail.com"}
        payload = dict({name: values.get(name, "") for name in keys}, uncertain_fields=[])
        return json.dumps({"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": json.dumps(payload)}]}}],
                           "usageMetadata": {"promptTokenCount": 100, "candidatesTokenCount": 10}}).encode("utf-8")

    monkeypatch.setattr(handwriting, "post_generate", post_generate)
    return state


def _seed(root: Path) -> Path:
    """30 sheets read offline (the contact box set to AI, read offline while reading), 3 with markers not found."""
    from src.generic import export

    out = root / "results"
    record = out / ".crator"
    (record / "template").mkdir(parents=True)
    inputs = root / "inputs"
    inputs.mkdir(exist_ok=True)
    meta = normalize_crator({"fields": [], "zones": [dict(BAND), dict(NAME)]}, PAGE)
    columns = CONTACT + ["Participant_Name"]
    summary = {
        "format": 1, "app": "CRATOR", "created": "2026-12-08T05:55:47+00:00", "finished": "2026-12-08T07:06:35+00:00",
        "templateName": "Contact", "templateId": "contact", "inputDir": str(inputs), "outputDir": str(out), "columns": columns,
        "pageDimensions": PAGE, "counts": {"total": TOTAL, "ok": TOTAL - len(ERRORS), "review": 0, "error": len(ERRORS)},
        "handwriting": {"choice": "local", "engine": "local", "offline": ["Contact details", "Participant_Name"], "ai": [], "skipped": [],
                        "aiReadOffline": ["Contact details"]},
    }
    (record / "run.json").write_text(json.dumps(summary), encoding="utf-8")
    (record / "template" / "template.json").write_text(json.dumps({"pageDimensions": PAGE, "crator": meta}), encoding="utf-8")
    sheets, rows = [], []
    for index in range(TOTAL):
        path = inputs / f"S{index}.jpg"
        path.write_bytes(b"not an image")
        name = FIRST[index % 4]
        error = index in ERRORS
        sheets.append({"i": index, "file": path.name, "rel": path.name, "path": str(path), "folder": "inputs",
                       "status": "error" if error else "ok", "issues": [issue("", "no_markers")] if error else [],
                       "values": {column: "" for column in columns}, "M": [[1, 0, 0], [0, 1, 0], [0, 0, 1]]})
        values = {} if error else {"Parent_Name": name, "Mobile_Number": f"98765432{index:02d}", "Email_ID": f"{name.lower()}{index}@gmail.com",
                                   "Participant_Name": "TORVESKA"}
        unsure = ["Mobile_Number"] if index % 3 == 0 and not error else []
        rows.append({"path": str(path), "rel": path.name, "values": values, "uncertain": unsure, "crossed": [], "error": ""})
    (record / "sheets.jsonl").write_text("".join(json.dumps(row) + "\n" for row in sheets), encoding="utf-8")
    (record / "handwriting.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    export.build_outputs(out, formats=["csv"])
    return out


def _answers(google) -> None:
    for index in range(TOTAL):
        name = FIRST[index % 4]
        mobile = "98765" if index in NOT_IN_FORM else f"98765432{index:02d}"
        google.answers[f"s{index}"] = {"parent_name": f"{name} K", "mobile_number": mobile, "email_id": f"{name.lower()}{index}@gmail.com"}
    google.fail = ["s5"]


def _eight_december(client, tmp_path, google) -> tuple:
    """The office PC's state of 8 December 2026: the run's Google batch done, S5 not read by Google nor at once."""
    out = _seed(tmp_path)
    run = _open(client, out)
    _answers(google)
    google.finished = True
    started = client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"], "infoThreads": 1}, headers=ORIGIN)
    assert started.status_code == 200, started.text
    batch = _done(client, run)
    return out, run, batch


def _done(client, run: str, seconds: float = 30.0) -> Dict[str, Any]:
    """Wait for the batch to be done, asking for a check while it is not. A check asked in the instant it finishes can leave
    the finished batch "checking" in memory (the waiting list has dropped it; nothing shows it): only its state counts."""
    deadline = time.time() + seconds
    batch = None
    while time.time() < deadline:
        batch = _batch(client, run)
        if batch and batch["state"] == "done":
            return batch
        if batch and batch["state"] != "packing" and not batch.get("checking"):
            client.post("/api/runs/ai-batch/check", json={"dir": run}, headers=ORIGIN)
        time.sleep(0.1)
    raise AssertionError(f"the batch was not done: {batch}")


def _summary(client, run: str) -> Dict[str, Any]:
    return client.get("/api/runs/summary", params={"dir": run}).json()


def _plan(client, run: str, what: str) -> Dict[str, Any]:
    answer = client.get("/api/runs/ai-resend", params={"dir": run, "what": what})
    assert answer.status_code == 200, answer.text
    return answer.json()


def _record(out: Path) -> Dict[str, Any]:
    return json.loads((out / ".crator" / "run.json").read_text(encoding="utf-8"))["handwriting"]


# ---------------------------------------------------------------- the 8 December state


def test_the_8_december_state_says_what_ai_read_when_and_at_what_cost(client, tmp_path, google, failing_now, fake_pack_worker):
    """The batch is done: Results is told what AI read, when, for how many sheets, at what cost, and the 1 sheet AI could
    not read on its own (with what reading it costs). The 3 error sheets were never sent and are counted nowhere."""
    out, run, batch = _eight_december(client, tmp_path, google)
    assert (batch["result"]["sheets"], batch["result"]["now"], batch["result"]["failed"]) == (26, 1, 1)
    assert failing_now["calls"] == 1  # S5, at once, after Google's error line
    assert sorted(google.keys_seen, key=lambda key: int(key[1:])) == [f"s{i}" for i in range(TOTAL) if i not in ERRORS]
    assert batch["failedRead"] == {"sheets": 1, "costUsd": round(estimate_usd(1, batch=False), 4), "costInr": 1}

    summary = _summary(client, run)
    done = summary["aiDone"]
    assert done["batch"]["sheets"] == 26 and done["batch"]["failed"] == 1 and done["batch"]["mode"] == "batch"
    assert done["batch"]["costInr"] == spent_rupees(batch["result"]["costUsd"])
    assert done["words"].startswith("a Google batch on ") and "read 26 sheets" in done["words"]
    assert "unsure" not in done and "reading" not in done
    # AI's own doubts are what is still unsure (4 mobile numbers not in their form): never an error sheet.
    assert (summary["handwriting"]["unsureBoxes"], summary["handwriting"]["unsureSheets"]) == (4, 4)
    assert summary["statusCounts"]["error"] == 3

    batch_plan = _plan(client, run, "batch")
    assert batch_plan["already"]["batch"]["sheets"] == 26
    assert batch_plan["sheets"] == TOTAL - len(ERRORS) and batch_plan["windows"] == 0  # error sheets are never sent
    assert batch_plan["costInr"] == about_rupees(estimate_usd(27, batch=True))
    assert _plan(client, run, "unsure")["sheets"] == 4
    assert _plan(client, run, "template")["sheets"] == 27
    assert client.get("/api/runs/ai-resend", params={"dir": run, "what": "everything"}).status_code == 400


def test_a_resend_without_resend_true_is_refused_with_why_how_many_and_the_cost(client, tmp_path, google, failing_now, fake_pack_worker,
                                                                               fake_ai_worker):
    """A stale screen or a script: the Google batch again, the unsure sheets at once, every sheet read again with AI are each
    refused, in words that say why, how many sheets and about what cost; nothing is sent and nothing changes."""
    out, run, batch = _eight_december(client, tmp_path, google)
    record = _record(out)
    sent, created, calls = list(google.keys_seen), len(google.batches), failing_now["calls"]

    again = client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"]}, headers=ORIGIN)
    assert again.status_code == 409
    words = again.json()["detail"]
    assert words.startswith("Not sent. AI has already read this batch: a Google batch on ")
    assert "read 26 sheets" in words and "These sheets already have AI's answers" in words
    assert f"this would send 27 sheets to AI again, about ₹{about_rupees(estimate_usd(27, batch=True))}" in words
    assert words.endswith("(a request must say resend: true).")

    unsure = client.post("/api/runs/handwriting", json={"dir": run, "engine": "ai-unsure", "formats": ["csv"]}, headers=ORIGIN)
    assert unsure.status_code == 409 and "this would send 4 sheets to AI again" in unsure.json()["detail"]
    template = client.post("/api/runs/handwriting", json={"dir": run, "engine": "template", "again": True}, headers=ORIGIN)
    assert template.status_code == 409 and "this would send 27 sheets to AI again" in template.json()["detail"]
    for body in ({"resend": "yes"}, {"resend": 1}):
        assert client.post("/api/runs/ai-batch", json={"dir": run, **body}, headers=ORIGIN).status_code == 400
        assert client.post("/api/runs/handwriting", json={"dir": run, "engine": "ai-unsure", **body}, headers=ORIGIN).status_code == 400

    assert google.keys_seen == sent and len(google.batches) == created and failing_now["calls"] == calls
    assert _batch(client, run)["id"] == batch["id"] and _record(out) == record
    assert not (out / ".crator" / "ai-unsure-calls.json").exists()


def test_a_confirmed_resend_is_sent_and_the_earlier_batch_stays_in_the_record(client, tmp_path, google, failing_now, fake_pack_worker):
    """resend: true (the person said yes to the question): the whole run goes to Google again, as before ADR-071; the run's
    record keeps what the earlier batch read and cost (8 December: the second batch's record replaced the first's)."""
    out, run, first = _eight_december(client, tmp_path, google)
    before = len(google.keys_seen)
    started = client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"], "infoThreads": 1, "resend": True}, headers=ORIGIN)
    assert started.status_code == 200, started.text
    second = _done(client, run)
    assert second["id"] != first["id"] and len(google.keys_seen) - before == 27
    record = _record(out)["aiBatch"]
    assert record["id"] == second["id"] and record["sheetsRead"] == 26
    assert [item["id"] for item in record["earlier"]] == [first["id"]] and record["earlier"][0]["costUsd"] == first["result"]["costUsd"]
    done = _summary(client, run)["aiDone"]  # Results names both batches: the earlier one's money was spent too
    assert done["batch"]["earlier"] == [{"when": record["earlier"][0]["when"], "sheets": 26, "windows": 0, "costUsd": first["result"]["costUsd"],
                                         "costInr": spent_rupees(first["result"]["costUsd"]), "mode": "batch", "cancelled": False}]
    assert "; an earlier Google batch on " in done["words"]



def test_a_confirmed_resend_cancelled_before_any_answer_keeps_the_earlier_answers_in(client, tmp_path, google, failing_now, fake_pack_worker,
                                                                                    fake_ai_worker):
    """Review of 9 December 2026: a confirmed re-send cancelled before Google answered wrote a record that read nothing (the
    earlier batch under ``earlier``). The earlier batch's answers are still in: Results says so (and that the batch sent
    again was cancelled), and a send without resend: true is still refused, nothing sent."""
    out, run, first = _eight_december(client, tmp_path, google)
    google.finished = False  # the batch sent again waits at Google
    started = client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"], "infoThreads": 1, "resend": True}, headers=ORIGIN)
    assert started.status_code == 200, started.text
    _until(client, run, ("waiting",), check=True)
    assert client.post("/api/runs/ai-batch/cancel", json={"dir": run}, headers=ORIGIN).status_code == 200
    second = _until(client, run, ("cancelled",))
    assert second["id"] != first["id"]
    record = _record(out)["aiBatch"]
    assert (record["id"], record["sheetsRead"], record["cancelled"]) == (second["id"], 0, True)
    assert [item["id"] for item in record["earlier"]] == [first["id"]]

    done = _summary(client, run)["aiDone"]
    assert done is not None and done["batch"]["sheets"] == 26 and done["batch"]["cancelled"] is False
    assert done["batch"]["noAnswer"] == {"when": record["when"], "cancelled": True} and "earlier" not in done["batch"]
    assert done["words"].startswith("a Google batch on ") and "read 26 sheets" in done["words"]
    assert done["words"].endswith(f"; the Google batch sent again on {local_time(record['when'])} was cancelled before any answer")
    assert _plan(client, run, "batch")["already"]["batch"]["sheets"] == 26

    sent, created, calls = list(google.keys_seen), len(google.batches), failing_now["calls"]
    again = client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"]}, headers=ORIGIN)
    assert again.status_code == 409
    words = again.json()["detail"]
    assert words.startswith("Not sent. AI has already read this batch: a Google batch on ") and "These sheets already have AI's answers" in words
    assert "this would send 27 sheets to AI again" in words and "was cancelled before any answer" in words
    unsure = client.post("/api/runs/handwriting", json={"dir": run, "engine": "ai-unsure", "formats": ["csv"]}, headers=ORIGIN)
    assert unsure.status_code == 409 and "this would send 4 sheets to AI again" in unsure.json()["detail"]
    assert google.keys_seen == sent and len(google.batches) == created and failing_now["calls"] == calls
    assert _record(out)["aiBatch"] == record and not (out / ".crator" / "ai-unsure-calls.json").exists()


def test_the_unsure_sheets_go_again_only_when_confirmed(client, tmp_path, google, failing_now, fake_pack_worker, fake_ai_worker):
    out, run, _batch_done = _eight_december(client, tmp_path, google)
    started = client.post("/api/runs/handwriting", json={"dir": run, "engine": "ai-unsure", "formats": ["csv"], "infoThreads": 1, "resend": True},
                          headers=ORIGIN)
    assert started.status_code == 200, started.text
    job = _job(client, started.json()["id"])
    assert job["state"] == "done", job
    calls = json.loads((out / ".crator" / "ai-unsure-calls.json").read_text(encoding="utf-8"))
    assert len(calls) == 4  # the 4 sheets still unsure after AI read them; never an error sheet
    assert _record(out)["aiUnsure"]["sheetsRead"] == 4
    done = _summary(client, run)["aiDone"]
    assert done["unsure"]["sheets"] == 4 and done["unsure"]["estimated"] is True and "the unsure sheets were read at once" in done["words"]


def _job(client, job_id: str, seconds: float = 60.0) -> Dict[str, Any]:
    deadline = time.time() + seconds
    while time.time() < deadline:
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["state"] in ("done", "error", "cancelled"):
            return job
        time.sleep(0.1)
    raise AssertionError("the reading did not end")


def test_the_sheets_the_batch_could_not_read_are_read_on_their_own(client, tmp_path, google, failing_now, fake_pack_worker):
    """failed: true: only S5 (no AI answer), read at once; nothing goes to Google; the run's record of its batch grows by
    it (the cost too), and no sheet is left to offer."""
    out, run, first = _eight_december(client, tmp_path, google)
    failing_now["fail"] = False
    created, sent = len(google.batches), len(google.keys_seen)
    started = client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"], "infoThreads": 1, "failed": True}, headers=ORIGIN)
    assert started.status_code == 200, started.text
    batch = _done(client, run)
    assert batch["mode"] == "failed" and (batch["result"]["sheets"], batch["result"]["failed"]) == (1, 0)
    assert failing_now["calls"] == 2  # the first batch's at-once try, and this one: S5 only
    assert len(google.batches) == created and len(google.keys_seen) == sent
    assert "failedRead" not in batch
    record = _record(out)["aiBatch"]
    assert record["id"] == first["id"] and (record["sheetsRead"], record["failed"], record["readNow"]) == (27, 0, 2)
    assert record["costUsd"] == round(first["result"]["costUsd"] + batch["result"]["costUsd"], 4)
    assert record["failedRead"]["boxes"] == 1 and record["failedRead"]["sheets"] == 1
    rows = {row["i"]: row for row in client.get("/api/runs/sheets", params={"dir": run}).json()["sheets"]}
    assert rows[5]["values"]["Parent_Name"] == "VORANE K"
    assert _summary(client, run)["aiDone"]["batch"]["sheets"] == 27
    again = client.post("/api/runs/ai-batch", json={"dir": run, "failed": True}, headers=ORIGIN)
    assert again.status_code == 409 and "No sheet" in again.json()["detail"]


# ---------------------------------------------------------------- first sends: as before


def test_a_first_send_is_not_asked_about_and_goes_as_before(client, tmp_path, google, failing_now, fake_pack_worker, fake_ai_worker):
    """A run without AI's answers: no question, no refusal; the request needs no resend field."""
    out = _seed(tmp_path)
    run = _open(client, out)
    assert _summary(client, run)["aiDone"] is None
    assert _plan(client, run, "batch")["already"] is None
    started = client.post("/api/runs/handwriting", json={"dir": run, "engine": "ai-unsure", "formats": ["csv"], "infoThreads": 1}, headers=ORIGIN)
    assert started.status_code == 200, started.text
    assert _job(client, started.json()["id"])["state"] == "done"


def test_a_first_google_batch_needs_no_resend_field(client, tmp_path, google, failing_now, fake_pack_worker):
    out = _seed(tmp_path)
    run = _open(client, out)
    _answers(google)
    started = client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"], "infoThreads": 1}, headers=ORIGIN)
    assert started.status_code == 200, started.text


# ---------------------------------------------------------------- the words and the numbers


def test_an_estimate_is_rounded_up_and_a_spent_cost_is_not():
    assert ai_batch.INR_PER_USD == 94
    assert about_rupees(27.93) == 2700  # 2,625.4 -> 2,700 (Google billed about 2,765)
    assert about_rupees(0.5032) == 48  # 47.3 -> 48
    assert about_rupees(3.41) == 330 and about_rupees(0.0005) == 1 and about_rupees(0) == 1
    assert about_rupees(2600 / 94) == 2600  # exact: not one step up
    assert spent_rupees(28.3163) == 2662
    assert estimate_usd(1000, batch=True) == pytest.approx((1000 * 1600 * 0.25 + 1000 * 80 * 1.5) / 1e6 * 0.5)
    assert estimate_usd(1000, batch=False) == pytest.approx(2 * estimate_usd(1000, batch=True))


def test_what_ai_already_read_comes_from_the_run_record_only():
    assert answers_in({}) is None
    assert answers_in({"handwriting": {"choice": "local", "engine": "local", "ai": []}}) is None
    # A batch cancelled before any answer is no answer.
    assert answers_in({"handwriting": {"aiBatch": {"sheetsRead": 0, "cancelled": True}}}) is None
    done = answers_in({
        "counts": {"total": 100, "error": 4}, "finished": "2026-12-08T07:06:35+00:00",
        "handwriting": {"engine": "template", "ai": ["Contact details"],
                        "aiBatch": {"sheetsRead": 90779, "costUsd": 28.3163, "failed": 1, "when": "2026-12-08T08:56:22+00:00", "correctionChecks": 17532},
                        "aiUnsure": {"sheetsRead": 6930, "when": "2026-12-08T09:36:34+00:00"}},
    })
    assert done["batch"]["sheets"] == 90779 and done["batch"]["costInr"] == 2662 and done["batch"]["windows"] == 17532
    assert done["unsure"]["sheets"] == 6930 and done["unsure"]["costInr"] == about_rupees(estimate_usd(6930, batch=False))
    assert done["reading"]["sheets"] == 96  # the boxes set to AI read with AI: every sheet read, never an error sheet
    words = done_words(done)
    assert words.startswith(f"a Google batch on {local_time('2026-12-08T08:56:22+00:00')} read 90,779 sheets (₹2,662)")
    assert "; the unsure sheets were read at once on " in words and ": 6,930 sheets (about ₹" in words


def test_the_refusal_names_windows_alone_for_a_corrections_only_run():
    done = {"batch": {"when": None, "sheets": 0, "windows": 1200, "costInr": 21, "mode": "batch"}}
    words = refusal(done, 0, 22, 1200)
    assert "a Google batch checked 1,200 correction windows (₹21)" in words
    assert "this would send about 1,200 correction windows to AI again, about ₹22." in words
    assert "1 sheet to AI" in refusal({"unsure": {"when": None, "sheets": 1, "costInr": 1}}, 1, 1)
    assert local_time("not a time") == "" and local_time("2026-12-08T08:56:22") == "8 Dec 2026, 08:56"


def test_a_batch_cancelled_part_way_says_how_many_sheets_have_answers():
    """Review of 9 December 2026: after a batch cancelled part-way only some sheets have AI's answers: the refusal says how
    many, never "These sheets already have AI's answers"; the unsure sheets' overlap is not known, so it says which."""
    done = answers_in({"handwriting": {"aiBatch": {"sheetsRead": 90779, "costUsd": 28.3163, "cancelled": True, "when": None}}})
    assert partly_answered(done) == 90779
    words = refusal(done, 90780, 2800)
    assert "90,779 of these sheets already have AI's answers; this would send 90,780 sheets to AI again, about ₹2,800." in words
    assert "These sheets already" not in words
    unsure = refusal(done, 6930, 330, what="unsure")
    assert "The batch was cancelled after AI read 90,779 sheets: those of these sheets it read already have AI's answers;" in unsure
    # A batch that finished, a reading of every sheet, or an earlier batch that finished: the sheets have their answers.
    assert partly_answered(answers_in({"handwriting": {"aiBatch": {"sheetsRead": 26, "costUsd": 0.01}}})) is None
    assert partly_answered({**done, "reading": {"sheets": 96}}) is None
    finished_first = answers_in({"handwriting": {"aiBatch": {"sheetsRead": 10, "cancelled": True, "earlier": [{"sheetsRead": 26}]}}})
    assert partly_answered(finished_first) is None


def test_a_latest_batch_that_read_nothing_leaves_the_earlier_answers_in_and_a_tiny_cost_is_under_one_rupee():
    done = answers_in({"handwriting": {"aiBatch": {
        "sheetsRead": 0, "cancelled": True, "when": None,
        "earlier": [{"sheetsRead": 0, "cancelled": True}, {"sheetsRead": 26, "costUsd": 0.0005, "when": None}, {"sheetsRead": 0, "correctionChecks": 12, "costUsd": 0.002, "mode": "now"}],
    }}})
    assert done["batch"]["sheets"] == 0 and done["batch"]["windows"] == 12 and done["batch"]["mode"] == "now"  # the last that read
    assert [item["sheets"] for item in done["batch"]["earlier"]] == [26]  # one that read nothing is not named
    # $0.002 and $0.0005 round to no rupee: "under Rs 1", never "Rs 0" (the screen shows Rs 0.19 and Rs 0.05).
    assert done_words(done) == ("AI checked the correction windows of 12 sheets (under ₹1); an earlier Google batch read 26 sheets (under ₹1); "
                                "the Google batch sent again was cancelled before any answer")
    assert answers_in({"handwriting": {"aiBatch": {"sheetsRead": 0, "cancelled": True, "earlier": [{"sheetsRead": 0}]}}}) is None
    assert done_words({"batch": {"when": None, "sheets": 3, "windows": 0, "costUsd": 0.0, "costInr": 0, "mode": "batch"}}) == "a Google batch read 3 sheets (₹0)"
