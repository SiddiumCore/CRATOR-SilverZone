"""The record written as it is read (src/generic/record_sink.py, ADR-056): sheets.jsonl is the same lines in sheet order
whatever order the readers finish in, with threads or worker processes; run.json gains runId; the sheet list the agent
made is read instead of the folder; nothing of a stopped run is committed."""

import json
import random

from src.generic import record_sink, runner, sheet_list


def test_the_final_file_holds_each_record_once_in_sheet_order(tmp_path):
    sink = record_sink.RecordSink(tmp_path, intelligence=True)
    records = [{"i": index, "file": f"s{index}.jpg", "status": "review", "ai": {"status": "ok"}, "values": {"Name": "Ā" * index}} for index in range(40)]
    shuffled = records[:]
    random.Random(3).shuffle(shuffled)
    for record in shuffled:
        sink.add(record)
    sink.add(dict(records[5], status="error", ai={"status": "error"}))  # a sheet read again: the later record counts
    assert len(sink) == 40 and 5 in sink and 40 not in sink
    assert sink.counts == {"ok": 39, "review": 0, "error": 1}
    assert sink.read(7) == records[7]
    sink.write_ordered(tmp_path / "sheets.jsonl")
    expected = b"".join(record_sink.record_line(record) for record in records[:5] + [dict(records[5], status="error", ai={"status": "error"})] + records[6:])
    assert (tmp_path / "sheets.jsonl").read_bytes() == expected
    sink.close(remove=True)
    assert not sink.path.exists()


def _batch(tmp_path, count):
    from src.engine import template_documents as documents
    from tests.test_sheet_engine import BASE

    template = documents.write_template(tmp_path / "template", BASE)
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    for index in range(count):
        (inputs / f"sheet_{index:03d}.png").write_bytes(f"unreadable scan {index}".encode())
    return template, inputs


def test_threads_and_processes_write_the_same_record(tmp_path, monkeypatch):
    template, inputs = _batch(tmp_path, 60)
    files = {}
    for plan in ("1", "2"):
        monkeypatch.setenv("CRATOR_RUNNER_PROCESSES", plan)
        out = tmp_path / f"out{plan}"
        summary = runner.GenericRun(inputs, out, template, num_threads=4, progress=lambda *_: None).run()
        assert summary["counts"]["total"] == 60 and len(summary["runId"]) == 32
        lines = (out / ".crator" / "sheets.jsonl").read_bytes().splitlines(keepends=True)
        assert [json.loads(line)["i"] for line in lines] == list(range(60))
        assert all(line == record_sink.record_line(json.loads(line)) for line in lines)
        assert not (out / ".crator" / record_sink.PARTIAL_NAME).exists()
        files[plan] = [{k: v for k, v in json.loads(line).items() if k != "path"} for line in lines]
    assert files["1"] == files["2"]


def test_the_sheet_list_is_read_instead_of_the_folder(tmp_path, monkeypatch):
    template, inputs = _batch(tmp_path, 6)
    listed = sheet_list.list_sheets(inputs)[:4]  # the folder as it was when the run started
    (inputs / "sheet_999.png").write_bytes(b"added later")
    path = sheet_list.write_sheet_list(tmp_path / "sheets.txt", listed)
    monkeypatch.setattr(runner, "discover_sheets", lambda *a, **k: (_ for _ in ()).throw(AssertionError("listed again")))
    summary = runner.GenericRun(inputs, tmp_path / "out", template, num_threads=1, progress=lambda *_: None,
                                sheet_list=path, run_id="run-1").run()
    assert summary["counts"]["total"] == 4 and summary["runId"] == "run-1"
    assert json.loads((tmp_path / "out" / ".crator" / "run.json").read_text(encoding="utf-8"))["runId"] == "run-1"


def test_a_failed_run_commits_nothing_and_keeps_what_it_read(tmp_path, monkeypatch):
    template, inputs = _batch(tmp_path, 5)
    out = tmp_path / "out"
    original = runner.SheetProcessor.process
    calls = []

    def dies(self, index, path, *, image_hash=None):
        calls.append(index)
        if len(calls) == 4:
            raise KeyboardInterrupt  # a Stop (the process is killed) in the middle of the batch
        return original(self, index, path, image_hash=image_hash)

    monkeypatch.setattr(runner.SheetProcessor, "process", dies)
    try:
        runner.GenericRun(inputs, out, template, num_threads=1, progress=lambda *_: None).run()
    except KeyboardInterrupt:
        pass
    assert not (out / ".crator").exists()
    partial = (out / ".crator.new" / record_sink.PARTIAL_NAME).read_text(encoding="utf-8").splitlines()
    assert len(partial) == 3
