"""Hash prefetch never holds up readers and ends with the thread-mode batch."""

import hashlib
import threading
import weakref

import pytest

from src.engine import template_documents as documents
from src.generic import runner
from tests.test_sheet_engine import BASE


@pytest.fixture
def batch(tmp_path):
    source = tmp_path / "template"
    template = documents.write_template(source, BASE)
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    sheets = [inputs / f"sheet_{index}.png" for index in range(4)]
    for index, path in enumerate(sheets):
        path.write_bytes(f"unreadable scan {index}".encode())
    run = runner.GenericRun(inputs, tmp_path / "output", template, allow_processes=False)
    processor = runner.SheetProcessor(str(template), str(source), None, str(inputs), str(run.output_dir))
    return run, processor, sheets


@pytest.mark.parametrize("threads", [1, 3])
def test_first_reader_and_progress_do_not_wait_for_hashing(batch, monkeypatch, threads):
    run, processor, sheets = batch
    entered = threading.Event()
    first_started = threading.Event()
    release = threading.Event()
    finished = threading.Event()
    hasher_threads = []
    prepare = runner._prepare_image_hash
    process = processor.process

    def slow_hash(path):
        hasher_threads.append(threading.current_thread())
        entered.set()
        assert release.wait(5), "reader progress waited for the hasher"
        prepared = prepare(path)
        finished.set()
        return prepared

    def read(index, path, *, image_hash=None):
        if index == 0:
            assert entered.wait(5)
            assert not finished.is_set()
            assert image_hash is None
            first_started.set()
        else:
            assert first_started.wait(5)
        return process(index, path, image_hash=image_hash)

    progress = []

    def emit(line):
        progress.append(line)
        release.set()

    monkeypatch.setattr(runner, "_prepare_image_hash", slow_hash)
    monkeypatch.setattr(processor, "process", read)
    run.progress = emit
    try:
        records = run._run_threads(processor, sheets, threads)
    finally:
        release.set()
    assert progress[0].startswith("CRATOR_PROGRESS processed=1 ")
    assert [record["sha256"] for record in records] == [hashlib.sha256(path.read_bytes()).hexdigest() for path in sheets]
    assert hasher_threads and all(thread.daemon and not thread.is_alive() for thread in hasher_threads)


def test_batch_end_stops_hasher_before_remaining_sheets(batch, monkeypatch):
    run, processor, sheets = batch
    entered = threading.Event()
    hashers = []
    hashed_paths = []
    prepare = runner._prepare_image_hash
    init = runner._ImageHashAhead.__init__

    def capture(self, paths):
        hashers.append(self)
        init(self, paths)

    def slow_hash(path):
        hashed_paths.append(path)
        entered.set()
        assert hashers[0]._stopped.wait(5), "batch completion did not stop prefetch"
        return prepare(path)

    def progress(_line):
        assert entered.wait(5)

    monkeypatch.setattr(runner._ImageHashAhead, "__init__", capture)
    monkeypatch.setattr(runner, "_prepare_image_hash", slow_hash)
    run.progress = progress
    records = run._run_threads(processor, sheets, 3)
    assert len(records) == len(sheets)
    assert hashed_paths == [sheets[0]]
    assert not hashers[0]._thread.is_alive() and not hashers[0]._hashes


@pytest.mark.parametrize("changed", [False, True])
def test_ready_hash_is_reused_only_while_the_scan_matches(batch, monkeypatch, changed):
    run, processor, sheets = batch
    take = runner._ImageHashAhead.take
    digest = runner.image_sha256
    reader_hashes = []
    prepared_hashes = []

    def ready(self, index):
        # A deterministic handoff: the fake reader begins after publication.
        self._thread.join(5)
        assert not self._thread.is_alive()
        prepared = take(self, index)
        assert prepared is not None
        prepared_hashes.append(prepared)
        if changed:
            sheets[index].write_bytes(b"a changed scan with a different size")
        return prepared

    def observed_hash(path):
        if threading.current_thread().name != "crator-hash":
            reader_hashes.append(path)
        return digest(path)

    monkeypatch.setattr(runner._ImageHashAhead, "take", ready)
    monkeypatch.setattr(runner, "image_sha256", observed_hash)
    run.progress = lambda *_: None
    records = run._run_threads(processor, sheets, 3)
    assert len(prepared_hashes) == len(sheets)
    assert [record["sha256"] for record in records] == [hashlib.sha256(path.read_bytes()).hexdigest() for path in sheets]
    assert [record["scan"] for record in records] == [runner.scan_fingerprint(path) for path in sheets]
    assert len(reader_hashes) == (len(sheets) if changed else 0)


def test_prefetch_errors_are_optional_and_missing_files_have_empty_hashes(batch, monkeypatch):
    run, processor, sheets = batch
    sheets[-1].unlink()
    prepare = runner._prepare_image_hash

    def fail_first(path):
        if path == sheets[0]:
            raise RuntimeError("optional hasher failed")
        return prepare(path)

    monkeypatch.setattr(runner, "_prepare_image_hash", fail_first)
    run.progress = lambda *_: None
    records = run._run_threads(processor, sheets, 3)
    assert [record["sha256"] for record in records] == [
        hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else "" for path in sheets
    ]
    assert all(record["status"] == "error" for record in records)


@pytest.mark.parametrize("threads", [1, 3])
def test_cancelled_rerun_keeps_previous_results_and_stops_hasher(batch, monkeypatch, threads):
    run, processor, sheets = batch
    run.num_threads = threads
    run.final_dir.mkdir(parents=True)
    previous = run.final_dir / "sheets.jsonl"
    previous.write_bytes(b"previous reviewed results\n")
    entered = threading.Event()
    hashers = []
    hashed_paths = []
    prepare = runner._prepare_image_hash
    init = runner._ImageHashAhead.__init__

    def capture(self, paths):
        hashers.append(self)
        init(self, paths)

    def slow_hash(path):
        hashed_paths.append(path)
        entered.set()
        assert hashers[0]._stopped.wait(5), "cancellation did not stop prefetch"
        return prepare(path)

    def cancel(line):
        if "status=start" not in line:
            assert entered.wait(5)
            raise KeyboardInterrupt("cancelled")

    monkeypatch.setattr(runner._ImageHashAhead, "__init__", capture)
    monkeypatch.setattr(runner, "_prepare_image_hash", slow_hash)
    run.progress = cancel
    with pytest.raises(KeyboardInterrupt, match="cancelled"):
        run.run()
    assert previous.read_bytes() == b"previous reviewed results\n"
    assert not (run.output_dir / ".crator.prev").exists()
    assert hashers and all(not hasher._thread.is_alive() and not hasher._hashes for hasher in hashers)
    assert hashed_paths == [sheets[0]]


def test_stopped_hasher_releases_batch_and_hashes_in_submission_order(batch):
    run, processor, sheets = batch

    class Sheets(list):
        pass

    paths = Sheets(sheets)
    reference = weakref.ref(paths)
    hasher = runner._ImageHashAhead(paths)
    hasher._thread.join(5)
    assert not hasher._thread.is_alive()
    assert list(hasher._hashes) == list(range(len(paths)))
    assert [hasher.take(index) for index in range(len(paths))] == [runner._prepare_image_hash(path) for path in paths]
    hasher.stop()
    del paths
    assert reference() is None
    assert not hasher._hashes
