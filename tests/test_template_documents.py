"""One template codec seam, real runner snapshots, library safety and image hashes."""

import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import zipfile

import cv2
import numpy as np
import pytest

from src.engine import SheetTemplate, TemplateError, default_settings
from src.engine import template_documents as documents
from src.generic.library import TemplateLibrary
from src.generic.runner import GenericRun, SheetProcessor, image_sha256
from src.generic import runstore
from tests.test_sheet_engine import BASE

ROOT = Path(__file__).resolve().parents[1]


class XorCodec:
    def __init__(self, protect=True):
        self.protect = protect

    def encode(self, data):
        return bytes(value ^ 0xA5 for value in data)

    decode = encode

    def protect_new(self):
        return self.protect


@pytest.fixture(autouse=True)
def reset_codec():
    documents.register_codec(None)
    yield
    documents.register_codec(None)


@pytest.mark.parametrize("indent,ascii", [(2, False), (2, True), (None, False), (None, True)])
def test_plain_round_trip_and_existing_format(tmp_path, indent, ascii):
    document = {"name": "परीक्षा", "nested": {"x": [1, 2]}}
    path = documents.write_template(tmp_path, document, indent=indent, ensure_ascii=ascii)
    expected = json.dumps(document, indent=indent, ensure_ascii=ascii).replace("\n", os.linesep).encode("utf-8")
    assert path.name == documents.PLAIN_NAME and path.read_bytes() == expected
    assert documents.template_file(tmp_path) == documents.template_file(path) == path
    assert documents.read_template(path) == documents.read_template(tmp_path) == document
    assert list(tmp_path.iterdir()) == [path]


def test_bom_and_legacy_whitespace(tmp_path):
    text = '{\n  "name": "Exam",\n\n  "page": 1\n}\n'
    path = documents.write_template(tmp_path, json.loads(text), serialized=text, newline="\n")
    assert path.read_bytes() == text.encode("utf-8")
    path.write_bytes(b"\xef\xbb\xbf" + text.replace("\n", "\r\n").encode("utf-8"))
    assert documents.read_template_text(tmp_path) == text
    assert documents.read_template(path) == json.loads(text)


@pytest.mark.parametrize("newline", [None, "", "\n", "\r\n", "\r"])
def test_writer_newline_option_matches_path_write_text(tmp_path, newline):
    text = '{\n  "name": "परीक्षा"\n}\n'
    expected = tmp_path / "old.json"
    expected.write_text(text, encoding="utf-8", newline=newline)
    path = documents.write_template(tmp_path, json.loads(text), serialized=text, newline=newline)
    assert path.read_bytes() == expected.read_bytes()


@pytest.mark.parametrize("status", ["ok", "review", "error", "missing"])
def test_all_record_kinds_have_the_original_image_hash(tmp_path, status):
    source = tmp_path / "template"
    path = documents.write_template(source, BASE)
    sheet = tmp_path / "sheet.png"
    if status in ("ok", "review"):
        image = np.full((400, 300), 255, np.uint8)
        cv2.circle(image, (60, 30), 8, 0, -1)
        if status == "review":
            cv2.circle(image, (90, 30), 8, 0, -1)
        cv2.imwrite(str(sheet), image)
    elif status == "error":
        sheet.write_bytes(b"invalid image")
    processor = SheetProcessor(str(path), str(source), None, str(tmp_path), str(tmp_path / "out"))
    record = processor.process(0, sheet)
    assert record["status"] == ("error" if status == "missing" else status)
    assert record["sha256"] == (hashlib.sha256(sheet.read_bytes()).hexdigest() if sheet.exists() else "")


@pytest.mark.parametrize("direct", [None, documents.PLAIN_NAME, documents.LOCKED_NAME])
@pytest.mark.parametrize("newer", [documents.PLAIN_NAME, documents.LOCKED_NAME, "tie"])
def test_both_forms_choose_newest_and_writer_removes_other(tmp_path, direct, newer, caplog):
    documents.register_codec(XorCodec())
    plain = documents.write_template(tmp_path, {"form": "plain"}, protect=False)
    locked = tmp_path / documents.LOCKED_NAME
    locked.write_bytes(XorCodec().encode(b'{"form":"locked"}'))
    for path in (plain, locked):
        stamp = 2_000_000_000 if path.name == newer else 1_000_000_000
        os.utime(path, ns=(stamp, stamp))
    expected = documents.PLAIN_NAME if newer == documents.PLAIN_NAME else documents.LOCKED_NAME
    given = tmp_path / direct if direct else tmp_path
    assert documents.template_file(given).name == expected
    assert documents.read_template(given)["form"] == ("plain" if expected == documents.PLAIN_NAME else "locked")
    assert "Both template forms exist" in caplog.text and str(tmp_path) not in caplog.text
    result = documents.write_template(tmp_path, {"recovered": True}, protect=expected == documents.LOCKED_NAME)
    assert list(tmp_path.iterdir()) == [result]


@pytest.mark.parametrize("original", [documents.PLAIN_NAME, documents.LOCKED_NAME])
def test_stored_direct_path_survives_conversion(tmp_path, original):
    documents.register_codec(XorCodec())
    old = documents.write_template(tmp_path, BASE, protect=original == documents.LOCKED_NAME)
    new = documents.write_template(tmp_path, BASE, protect=original != documents.LOCKED_NAME)
    assert not old.exists() and documents.template_file(old) == new
    assert documents.read_template(old) == BASE
    assert SheetTemplate(old, default_settings()).path == new
    with pytest.raises(FileNotFoundError) as error:
        documents.template_file(tmp_path / "other.json")
    assert error.value.filename == str(tmp_path / "other.json")


@pytest.mark.parametrize("name", [documents.PLAIN_NAME, documents.LOCKED_NAME, "other.json"])
def test_missing_direct_path_without_other_form_keeps_error(tmp_path, name):
    with pytest.raises(FileNotFoundError) as error:
        documents.template_file(tmp_path / name)
    assert (error.value.errno, error.value.filename) == (2, str(tmp_path / name))


def test_locked_codec_policy_and_form_switch(tmp_path):
    codec = XorCodec()
    documents.register_codec(codec)
    path = documents.write_template(tmp_path, BASE)
    assert path.name == documents.LOCKED_NAME
    assert documents.read_template(path) == documents.read_template(tmp_path) == BASE
    assert b"pageDimensions" not in path.read_bytes()
    assert SheetTemplate(path, default_settings()).page_size == BASE["pageDimensions"]
    codec.protect = False
    assert documents.write_template(tmp_path, BASE).name == documents.LOCKED_NAME
    plain = documents.write_template(tmp_path, BASE, protect=False)
    assert plain.name == documents.PLAIN_NAME and not path.exists()
    locked = documents.write_template(tmp_path, BASE, protect=True)
    assert locked.name == documents.LOCKED_NAME and not plain.exists()
    documents.write_template(tmp_path, BASE, protect=False)
    assert not locked.exists()


def test_locked_requires_codec_for_read_and_write(tmp_path):
    path = tmp_path / documents.LOCKED_NAME
    path.write_bytes(b"protected")
    message = "This template is protected and can only be opened by CRATOR on the PC where it was made."
    for read in (documents.read_template, lambda p: SheetTemplate(p, default_settings())):
        with pytest.raises(documents.TemplateLocked) as error:
            read(path)
        assert str(error.value) == message
    with pytest.raises(documents.TemplateLocked):
        documents.write_template(tmp_path, BASE, protect=True)
    assert path.read_bytes() == b"protected"
    assert not (tmp_path / documents.PLAIN_NAME).exists()


def test_failed_atomic_replace_keeps_both_previous_forms(tmp_path, monkeypatch):
    path = documents.write_template(tmp_path, BASE)
    original = path.read_bytes()
    documents.register_codec(XorCodec())
    def fail(*args):
        raise OSError("replace failed")
    monkeypatch.setattr(documents.os, "replace", fail)
    with pytest.raises(OSError, match="replace failed"):
        documents.write_template(tmp_path, {"changed": True})
    assert path.read_bytes() == original
    assert list(tmp_path.iterdir()) == [path]


def _library(tmp_path):
    return TemplateLibrary(ROOT / "templates/library", tmp_path / "user")


@pytest.mark.parametrize("archive", [False, True])
def test_locked_library_crud_import_and_export_refusal(tmp_path, archive):
    documents.register_codec(XorCodec())
    library = _library(tmp_path)
    first = library.duplicate("silverzone-olympiad", "Protected exam")
    first_id = first["id"]
    path = library.template_path(first_id)
    assert path.name == documents.LOCKED_NAME
    assert first_id in [item["id"] for item in library.list()]
    second = library.duplicate(first_id)
    assert library.template_path(second["id"]).name == documents.LOCKED_NAME
    document = library.load(second["id"])
    assert document["crator"]["name"] == "Protected exam (copy)"
    if archive:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as zipped:
            for asset in library.folder(first_id).iterdir():
                zipped.write(asset, asset.name)
        imported = library.import_file("test.zip", buffer.getvalue())
    else:
        imported = library.import_file(documents.LOCKED_NAME, path.read_bytes())
    assert library.template_path(imported["id"]).name == documents.LOCKED_NAME
    assert imported["questions"] == first["questions"]
    with pytest.raises(documents.TemplateLocked):
        library.export_zip(first_id)
    documents.register_codec(None)
    assert next(item for item in library.list() if item["id"] == first_id)["problem"].startswith("This template is protected")
    for template_id in (first_id, second["id"], imported["id"]):
        library.delete(template_id)
        assert not (library.user_root / template_id).exists()


def test_library_failed_save_restores_protected_file(tmp_path):
    documents.register_codec(XorCodec())
    library = _library(tmp_path)
    summary = library.duplicate("silverzone-olympiad")
    path = library.template_path(summary["id"])
    original = path.read_bytes()
    document = library.load(summary["id"])
    document["preProcessors"] = [{"name": "BogusProcessor", "options": {}}]
    documents.register_codec(XorCodec(protect=False))
    with pytest.raises(ValueError):
        library.save(document, summary["id"])
    assert path.read_bytes() == original
    assert not path.with_name(documents.PLAIN_NAME).exists()


def _records(output):
    return [json.loads(line) for line in (output / ".crator/sheets.jsonl").read_text().splitlines()]


@pytest.mark.parametrize("policy", [False, True])
@pytest.mark.parametrize("direct", [False, True])
def test_full_cli_batch_with_locked_snapshot_has_plain_results(tmp_path, policy, direct):
    from main import entry_point_for_args, parse_args
    builtin = ROOT / "templates/library/silverzone-olympiad"
    source = tmp_path / "source"
    shutil.copytree(builtin, source)
    document = documents.read_template(source)
    outputs = [tmp_path / form / "run" for form in ("plain", "locked")]
    def run(template, output):
        entry_point_for_args(parse_args(["--inputDir", str(ROOT / "inputs"), "--outputDir", str(output),
                                        "--template", str(template), "--generic", "--numThreads", "4",
                                        "--formats", "csv,xlsx", "--resourceConfig", str(ROOT / "templates/config.json")]))
    run(source / documents.PLAIN_NAME, outputs[0])
    documents.register_codec(XorCodec(protect=policy))
    documents.write_template(source, document, protect=True)
    run(source / documents.LOCKED_NAME if direct else source, outputs[1])
    assert documents.template_file(outputs[1] / ".crator/template").name == documents.LOCKED_NAME
    assert documents.read_template(outputs[1] / ".crator/template") == documents.read_template(outputs[0] / ".crator/template")
    assert _records(outputs[0]) == _records(outputs[1])
    assert (outputs[0] / "run.csv").read_bytes() == (outputs[1] / "run.csv").read_bytes()
    from openpyxl import load_workbook
    books = [load_workbook(output / "run.xlsx", read_only=True) for output in outputs]
    try:
        assert list(books[0].worksheets[0].values) == list(books[1].worksheets[0].values)
    finally:
        for book in books:
            book.close()
    summary, sheets = runstore.load_run(outputs[1])
    assert len(sheets) == 2 and all(len(sheet["sha256"]) == 64 for sheet in sheets)
    assert "sha256" not in summary["columns"]


def test_synthetic_sheet_and_error_records_have_content_hashes(tmp_path):
    source = tmp_path / "template"
    path = documents.write_template(source, BASE)
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    image = np.full((400, 300), 255, dtype=np.uint8)
    cv2.circle(image, (60, 30), 8, 0, -1)
    sheet = inputs / "sheet.png"
    cv2.imwrite(str(sheet), image)
    broken = inputs / "broken.png"
    broken.write_bytes(b"not an image")
    output = tmp_path / "output"
    GenericRun(inputs, output, path, num_threads=1, progress=lambda *_: None).run()
    records = {record["file"]: record for record in _records(output)}
    assert records["sheet.png"]["sha256"] == hashlib.sha256(sheet.read_bytes()).hexdigest()
    assert records["broken.png"]["status"] == "error"
    # Decoding failure does not prevent reading the bytes, so this error sheet has a real hash.
    assert records["broken.png"]["sha256"] == hashlib.sha256(broken.read_bytes()).hexdigest()
    processor = SheetProcessor(str(path), str(source), None, str(inputs), str(output))
    missing = processor.process(2, inputs / "missing.png")
    assert missing["status"] == "error" and missing["sha256"] == ""


def test_hash_reads_multiple_chunks_and_handles_io_failure(tmp_path, monkeypatch):
    path = tmp_path / "large.png"
    data = bytes(range(256)) * 10000
    path.write_bytes(data)
    assert image_sha256(path) == hashlib.sha256(data).hexdigest()
    def denied(*args, **kwargs):
        raise PermissionError("unreadable")
    monkeypatch.setattr(Path, "open", denied)
    assert image_sha256(path) == ""


def test_hash_reused_buffers_are_isolated_between_threads(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    paths = []
    expected = []
    for index in range(8):
        path = tmp_path / f"{index}.png"
        data = bytes([index]) * (1024 * 1024 + 37 + index)
        path.write_bytes(data)
        paths.append(path)
        expected.append(hashlib.sha256(data).hexdigest())
    with ThreadPoolExecutor(4) as pool:
        assert list(pool.map(image_sha256, paths * 3)) == expected * 3


def test_prepared_hash_is_recomputed_when_scan_changes_and_is_not_carried(tmp_path):
    from src.generic.runner import _prepare_image_hash
    source = tmp_path / "template"
    path = documents.write_template(source, BASE)
    image = tmp_path / "sheet.png"
    image.write_bytes(b"first version")
    prepared = _prepare_image_hash(image)
    image.write_bytes(b"a different version of the scan")
    processor = SheetProcessor(str(path), str(source), None, str(tmp_path), str(tmp_path / "out"))
    assert processor.process(0, image, image_hash=prepared)["sha256"] == hashlib.sha256(image.read_bytes()).hexdigest()
    image.write_bytes(b"another scan")
    assert processor.process(1, image)["sha256"] == hashlib.sha256(image.read_bytes()).hexdigest()


def test_locked_batch_works_in_spawned_workers(tmp_path):
    source = tmp_path / "template"
    documents.register_codec(XorCodec())
    path = documents.write_template(source, BASE)
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    image = np.full((400, 300), 255, dtype=np.uint8)
    cv2.circle(image, (60, 30), 8, 0, -1)
    ok, encoded = cv2.imencode(".png", image)
    assert ok
    for index in range(50):
        (inputs / f"sheet_{index:02d}.png").write_bytes(encoded.tobytes())
    output = tmp_path / "output"
    summary = GenericRun(inputs, output, path, num_threads=4, progress=lambda *_: None).run()
    assert summary["workers"] == {"processes": 2, "threadsPerProcess": 2}
    assert summary["counts"] == {"total": 50, "ok": 50, "review": 0, "error": 0}
    assert all(record["sha256"] == hashlib.sha256(encoded.tobytes()).hexdigest() for record in _records(output))
    assert documents.template_file(output / ".crator/template").name == documents.LOCKED_NAME


def test_legacy_contact_config_accepts_template_folder(tmp_path):
    from src.standalone_contact import _load_tuning_config
    folder = ROOT / "templates/main"
    with_file = _load_tuning_config(tmp_path, folder / documents.PLAIN_NAME)
    with_folder = _load_tuning_config(tmp_path, folder)
    assert with_file == with_folder


def test_self_test_checks_the_protected_shipped_template(tmp_path, monkeypatch):
    from src.utils import self_test
    documents.register_codec(XorCodec())
    folder = tmp_path / "templates/library/silverzone-olympiad"
    shutil.copytree(ROOT / "templates/library/silverzone-olympiad", folder)
    documents.write_template(folder, documents.read_template(folder), protect=True)
    monkeypatch.setattr(self_test, "resource_root", lambda: tmp_path)
    documents.register_codec(None)
    with pytest.raises(documents.TemplateLocked):
        self_test.check_processors("runner")
