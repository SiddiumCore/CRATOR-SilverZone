"""A corrections-only template through the Process run (ADR-070): what each choice does with its correction window.

The bubble reading runs for real on the olympiad samples with a copy of the olympiad template whose handwriting boxes are
taken out and a correction window set "Check with AI" put in; the Google batch is recorded, not sent
(``after_batch_google``): no request leaves this computer."""

from __future__ import annotations

import json

from tests.test_generic_api import _wait_done
from tests.test_handwriting_choice import AI_ONE, LOCAL_ONE, _mixed_template, _run, _run_json, after_batch_google, fake_handwriting_worker, no_ai_key  # noqa: F401  (fixtures)
from tests.test_results_round3 import ORIGIN, client  # noqa: F401  (fixture)


def _plain_template(client, name="Plain bubbles") -> str:
    """The olympiad template with no handwriting or ICR box and no correction window: bubbles and barcodes only."""
    duplicated = client.post("/api/templates/olympiad-50/duplicate", json={"name": name}, headers=ORIGIN)
    assert duplicated.status_code == 200, duplicated.text
    template_id = duplicated.json()["template"]["id"]
    document = client.get(f"/api/templates/{template_id}").json()["document"]
    document["crator"]["zones"] = [zone for zone in document["crator"]["zones"] if zone["kind"] not in ("handwriting", "icr", "correction")]
    saved = client.post("/api/templates", json={"document": document, "id": template_id}, headers=ORIGIN)
    assert saved.status_code == 200, saved.text
    summary = saved.json()["template"]
    assert summary["zones"]["handwriting"] == 0 and not summary.get("correctionAi")
    return template_id


def _corrections_template(client, name="Corrections only") -> str:
    duplicated = client.post("/api/templates/olympiad-50/duplicate", json={"name": name}, headers=ORIGIN)
    assert duplicated.status_code == 200, duplicated.text
    template_id = duplicated.json()["template"]["id"]
    document = client.get(f"/api/templates/{template_id}").json()["document"]
    width = int(document["pageDimensions"][0])
    window = {"id": "z_window", "kind": "correction", "name": "Printed details", "rect": [20, 20, width - 40, 160], "ai": True,
              "printBoxes": [{"name": "Name", "rect": [40, 40, 400, 50], "detail": "name", "column": "Name_Corrected"}]}
    document["crator"]["zones"] = [zone for zone in document["crator"]["zones"] if zone["kind"] not in ("handwriting", "icr")] + [window]
    saved = client.post("/api/templates", json={"document": document, "id": template_id}, headers=ORIGIN)
    assert saved.status_code == 200, saved.text
    summary = saved.json()["template"]
    assert summary["zones"]["handwriting"] == 0 and summary["correctionAi"] is True
    return template_id


def test_with_ai_check_its_windows_go_to_a_google_batch_after_the_reading(after_batch_google, client, tmp_path, fake_handwriting_worker, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-not-a-real-key-0000")
    template_id = _corrections_template(client)
    session_id, started = _run(client, tmp_path, "b", handwritingEngine="template", templateId=template_id, aiAfter="batch")
    assert started.status_code == 200, started.text
    status = _wait_done(client, session_id)
    assert status["state"] == "done", status
    assert fake_handwriting_worker == []  # no box: no handwriting reading
    results = tmp_path / "b" / "results"
    assert after_batch_google == [(results, ["csv"], "process", "batch")]
    assert status["aiBatch"]["started"] is True and status["outputs"] == []  # the files wait for AI's answers
    record = _run_json(results)
    assert record["handwriting"]["ai"] == [] and record["handwriting"]["offline"] == []


def test_with_ai_during_the_reading_its_windows_are_read_at_once_after_it(after_batch_google, client, tmp_path, fake_handwriting_worker, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-not-a-real-key-0000")
    template_id = _corrections_template(client)
    session_id, _started = _run(client, tmp_path, "n", handwritingEngine="template", templateId=template_id, aiAfter="off")
    status = _wait_done(client, session_id)
    assert status["state"] == "done", status
    assert after_batch_google == [(tmp_path / "n" / "results", ["csv"], "process", "now")]


def test_without_ai_or_without_a_key_the_check_on_this_computer_decides(after_batch_google, client, tmp_path, fake_handwriting_worker, no_ai_key):
    template_id = _corrections_template(client)
    for name, engine, after in (("off", "off", "off"), ("local", "local", "off"), ("nokey", "template", "batch")):
        session_id, _started = _run(client, tmp_path, name, handwritingEngine=engine, templateId=template_id, aiAfter=after)
        status = _wait_done(client, session_id)
        assert status["state"] == "done", status
        assert status["outputs"], status  # written at once
        header = (tmp_path / name / "results" / "results.csv").read_text(encoding="utf-8-sig").splitlines()[0]
        assert "Correction" in header and "Handwriting To Check" in header and "Name_Corrected" in header
    assert after_batch_google == []  # nothing for AI


def test_a_template_with_a_box_or_a_plain_one_asking_for_a_batch_with_nothing_read_is_as_in_2_6_1(after_batch_google, client, tmp_path, fake_handwriting_worker, monkeypatch):
    """Review B1: a request no Process screen sends (a Google batch asked for, nothing read for it: handwriting off on a
    template with a box, or a plain template) on 2.6.2 is what it was on 2.6.1: the result files wait for a batch
    (``--noFiles``) and none starts. Only a corrections-only template writes its files at once (the test above)."""
    monkeypatch.setenv("GEMINI_API_KEY", "test-not-a-real-key-0000")
    box = _mixed_template(client, (LOCAL_ONE, AI_ONE), name="A box, a batch asked")
    plain = _plain_template(client)
    for name, template_id, engine in (("box", box, "off"), ("plain", plain, "template"), ("plain-off", plain, "off")):
        session_id, started = _run(client, tmp_path, name, handwritingEngine=engine, templateId=template_id, aiAfter="batch")
        assert started.status_code == 200, started.text
        status = _wait_done(client, session_id)
        assert status["state"] == "done", status
        assert status["outputs"] == [] and not (tmp_path / name / "results" / "results.csv").exists(), (name, status["outputs"])
        assert "aiBatch" not in status, name
    assert after_batch_google == [] and fake_handwriting_worker == []
