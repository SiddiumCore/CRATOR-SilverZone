import threading
import unicodedata
from pathlib import Path

import pytest
from PIL import Image

from src.tools.jpg_compressor import (
    _reserve_destination_path,
    compress_image_file,
    get_compression_tasks,
)


def _destination_names_by_source(tasks):
    return {
        Path(source).name: Path(destination).name
        for source, destination in tasks
    }


def test_destination_collisions_are_casefolded_within_one_run(tmp_path):
    dest_dir = tmp_path / "destination"
    used = set()

    destinations = [
        _reserve_destination_path(dest_dir / "Report.jpg", dest_dir, used),
        _reserve_destination_path(dest_dir / "report.jpg", dest_dir, used),
        _reserve_destination_path(dest_dir / "REPORT.jpg", dest_dir, used),
    ]

    assert [path.name for path in destinations] == [
        "Report.jpg",
        "report_2.jpg",
        "REPORT_3.jpg",
    ]


def test_destination_collisions_use_unicode_nfc_within_one_run(tmp_path):
    dest_dir = tmp_path / "destination"
    used = set()
    decomposed_stem = unicodedata.normalize("NFD", "Café")

    first = _reserve_destination_path(dest_dir / "Café.jpg", dest_dir, used)
    second = _reserve_destination_path(
        dest_dir / f"{decomposed_stem}.jpg",
        dest_dir,
        used,
    )

    assert first.name == "Café.jpg"
    assert second.name == f"{decomposed_stem}_2.jpg"
    assert unicodedata.normalize("NFC", second.name) == "Café_2.jpg"


def test_multiple_source_formats_with_same_stem_are_suffixed_deterministically(tmp_path):
    source_dir = tmp_path / "source"
    dest_dir = tmp_path / "destination"
    source_dir.mkdir()
    (source_dir / "report.jpeg").touch()
    (source_dir / "report.tif").touch()

    tasks = get_compression_tasks(source_dir, dest_dir)

    assert _destination_names_by_source(tasks) == {
        "report.jpeg": "report.jpg",
        "report.tif": "report_2.jpg",
    }


def test_existing_destination_remains_the_rerun_target(tmp_path):
    source_dir = tmp_path / "source"
    dest_dir = tmp_path / "destination"
    source_dir.mkdir()
    dest_dir.mkdir()
    (source_dir / "report.tif").touch()
    existing = dest_dir / "report.jpg"
    existing.write_bytes(b"previous run")

    tasks = get_compression_tasks(source_dir, dest_dir)

    assert len(tasks) == 1
    assert Path(tasks[0][1]) == existing.resolve()
    assert existing.read_bytes() == b"previous run"


def test_failed_compression_preserves_existing_output_and_removes_temp(
    monkeypatch,
    tmp_path,
):
    source = tmp_path / "source.png"
    destination = tmp_path / "output" / "source.jpg"
    Image.new("RGB", (12, 12), "white").save(source)
    destination.parent.mkdir()
    destination.write_bytes(b"known-good-jpeg")

    def fail_after_partial_write(self, target, *args, **kwargs):
        Path(target).write_bytes(b"partial")
        raise OSError("simulated encoder failure")

    monkeypatch.setattr(Image.Image, "save", fail_after_partial_write)

    with pytest.raises(OSError, match="simulated encoder failure"):
        compress_image_file(str(source), str(destination))

    assert destination.read_bytes() == b"known-good-jpeg"
    assert list(destination.parent.glob(f".{destination.name}.*.tmp")) == []


def test_successful_compression_atomically_publishes_a_valid_jpeg(tmp_path):
    source = tmp_path / "source.png"
    destination = tmp_path / "output" / "source.jpg"
    Image.new("RGB", (24, 12), "navy").save(source)

    compress_image_file(str(source), str(destination))

    with Image.open(destination) as compressed:
        assert compressed.format == "JPEG"
        assert compressed.size == (24, 12)
    assert list(destination.parent.glob(f".{destination.name}.*.tmp")) == []


def test_cancelled_compression_preserves_existing_output_and_removes_temp(
    monkeypatch,
    tmp_path,
):
    source = tmp_path / "source.png"
    destination = tmp_path / "output" / "source.jpg"
    Image.new("RGB", (12, 12), "white").save(source)
    destination.parent.mkdir()
    destination.write_bytes(b"known-good-jpeg")
    cancel_event = threading.Event()
    original_save = Image.Image.save

    def save_then_cancel(self, target, *args, **kwargs):
        original_save(self, target, *args, **kwargs)
        cancel_event.set()

    monkeypatch.setattr(Image.Image, "save", save_then_cancel)

    with pytest.raises(InterruptedError, match="cancelled"):
        compress_image_file(str(source), str(destination), cancel_event)

    assert destination.read_bytes() == b"known-good-jpeg"
    assert list(destination.parent.glob(f".{destination.name}.*.tmp")) == []
