"""The one listing of a scans folder (ADR-056): the same sheets in the same order as the listing it replaces, without
resolving every file; folders left out with skip_dir; the quick top-level look; the list handed to the readers."""

import os
from pathlib import Path

import pytest

from src.generic import runner, sheet_list
from src.utils.macos_metadata import is_macos_metadata_file_name, is_macos_system_directory_name


def launch_listing(input_dir, exclude=()):
    """runner.discover_sheets as launch (97f0290) had it: the oracle."""
    input_dir = Path(input_dir)
    excluded = {os.path.normcase(str(Path(path).resolve())) for path in exclude}
    found = []
    for root, directories, files in os.walk(input_dir):
        directories[:] = sorted(name for name in directories if not is_macos_system_directory_name(name) and not name.startswith(".crator"))
        for name in sorted(files):
            if is_macos_metadata_file_name(name) or name.lower() == "omr_marker.jpg":
                continue
            path = Path(root) / name
            if path.suffix.lower() not in runner.IMAGE_SUFFIXES:
                continue
            if os.path.normcase(str(path.resolve())) in excluded:
                continue
            found.append(path)
    found.sort(key=lambda path: [part.lower() for part in path.relative_to(input_dir).parts])
    return found


NAMES = [
    "b.JPG", "a.jpeg", "C.tif", "d.TIFF", "e.png", "f.bmp", "g.webp", "notes.txt", "._h.jpg", ".DS_Store", "omr_marker.jpg",
    ".jpg", "x.", "two.dots.Jpg", "Part 1/i.jpg", "Part 1/J.JPG", "part 2/k.jpg", "Part 1/OMR_Marker.JPG", ".crator/l.jpg",
    ".crator.prev/m.jpg", "__MACOSX/n.jpg", ".Trashes/o.jpg", "Z/deep/er/p.jpg", "z/q.jpg", "MBDL002/MBDL0020001.jpg",
    "MBDL002/MBDL0020002.jpg", "मराठी/r.jpg", "reference.jpg",
]


@pytest.fixture()
def scans(tmp_path):
    root = tmp_path / "MBDL001"
    for name in NAMES:
        target = root / name
        if target.parent.exists() and any(p.name.lower() == target.name.lower() for p in target.parent.iterdir()):
            continue  # a name that differs only in case: one file on Windows
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"scan")
    return root


def test_the_same_sheets_in_the_same_order_as_before(scans):
    assert [str(p) for p in sheet_list.list_sheets(scans)] == [str(p) for p in launch_listing(scans)]
    assert runner.discover_sheets(scans) == launch_listing(scans)
    assert sheet_list.IMAGE_SUFFIXES == runner.IMAGE_SUFFIXES


def test_excluded_files_are_left_out_as_before(scans):
    exclude = [scans / "reference.jpg", scans / "Part 1" / "i.jpg"]
    assert sheet_list.list_sheets(scans, exclude) == launch_listing(scans, exclude)
    assert scans / "reference.jpg" not in sheet_list.list_sheets(scans, exclude)
    listed = sheet_list.list_sheets(scans)
    assert sheet_list.drop_excluded(listed, exclude) == launch_listing(scans, exclude)


def test_a_relative_or_trailing_slash_folder_lists_the_same(scans, monkeypatch):
    monkeypatch.chdir(scans.parent)
    assert sheet_list.list_sheets(Path("MBDL001")) == launch_listing(Path("MBDL001"))
    assert [p.name for p in sheet_list.list_sheets(str(scans) + os.sep)] == [p.name for p in launch_listing(scans)]


def test_no_file_is_resolved_unless_its_name_is_an_excluded_one(scans, monkeypatch):
    resolved = []
    original = Path.resolve

    def counting(self, *args, **kwargs):
        resolved.append(self.name)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "resolve", counting)
    sheet_list.list_sheets(scans)
    assert resolved == []
    sheet_list.list_sheets(scans, [scans / "reference.jpg"])
    assert set(resolved) == {"reference.jpg"}  # the excluded file itself and the one sheet of that name


def test_skip_dir_leaves_folders_out_everywhere(scans):
    skip = lambda path: path.name in ("Part 1", "MBDL002")  # noqa: E731
    listed = sheet_list.list_sheets(scans, skip_dir=skip)
    assert listed == [p for p in launch_listing(scans) if p.parent.name not in ("Part 1", "MBDL002")]
    assert runner.discover_sheets(scans, skip_dir=skip) == listed
    folders, loose = sheet_list.top_level(scans, skip_dir=skip)
    assert "Part 1" not in folders and "MBDL002" not in folders


def test_top_level_names_the_folders_and_counts_the_loose_sheets(scans):
    folders, loose = sheet_list.top_level(scans)
    assert folders == sorted(p.name for p in scans.iterdir() if p.is_dir() and p.name not in (".crator", ".crator.prev", "__MACOSX", ".Trashes"))
    assert "MBDL002" in folders and "Part 1" in folders
    assert loose == len([p for p in launch_listing(scans) if p.parent == scans])


def test_progress_and_stop(scans):
    seen = []
    sheet_list.list_sheets(scans, progress=seen.append)
    assert seen and seen == sorted(seen) and seen[-1] == len(launch_listing(scans))
    with pytest.raises(sheet_list.ListingStopped):
        sheet_list.list_sheets(scans, stop=lambda: True)


def test_the_list_handed_to_the_readers_reads_back_the_same(scans, tmp_path):
    listed = sheet_list.list_sheets(scans)
    path = sheet_list.write_sheet_list(tmp_path / "sheets.txt", listed)
    assert sheet_list.read_sheet_list(path) == listed
    assert path.read_bytes().startswith(b"# CRATOR sheet list 1\n") and b"\r" not in path.read_bytes()
    odd = [Path(tmp_path.anchor) / "at the root.jpg", tmp_path / "a" / ".." / "b.jpg", Path("relative") / "c.jpg", tmp_path / "ünï" / "d.jpg"]
    path = sheet_list.write_sheet_list(tmp_path / "odd.txt", odd)
    assert [str(p) for p in sheet_list.read_sheet_list(path)] == [str(p) for p in odd]
    assert sheet_list.read_sheet_list(path) == [Path(str(p)) for p in odd]
    (tmp_path / "other.txt").write_text("not a list\n", encoding="utf-8")
    with pytest.raises(ValueError):
        sheet_list.read_sheet_list(tmp_path / "other.txt")


@pytest.mark.skipif(os.name != "nt", reason="a folder this account cannot read (Windows ACL)")
def test_a_folder_that_cannot_be_read_is_left_out_everywhere_and_never_answers_500(tmp_path):
    """Review F6: a drive root holds "System Volume Information", which this account cannot read. The quick plan
    (the batch's name) raised PermissionError: both of its calls answered 500, the Process screen stayed at "Checking
    the bundle folders..." and Start stayed off. launch named the batch (os.walk leaves the folder out); so does every
    listing now, and the plan endpoint answers."""
    import getpass
    import subprocess

    from fastapi.testclient import TestClient

    from agent.app import create_app
    from src.generic import bundles
    from src.generic.run_hooks import skip_dir_for

    scans = tmp_path / "drive"
    (scans / "MBDL001").mkdir(parents=True)
    (scans / "MBDL001" / "MBDL0010001.jpg").write_bytes(b"scan")
    locked = scans / "System Volume Information"
    locked.mkdir()
    (locked / "inside.jpg").write_bytes(b"x")
    user = getpass.getuser()
    flags = dict(capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    assert subprocess.run(["icacls", str(locked), "/deny", f"{user}:(OI)(CI)(RD,X)"], **flags).returncode == 0
    try:
        with pytest.raises(PermissionError):
            list(os.scandir(locked))  # the account really cannot read it
        assert [p.name for p in sheet_list.list_sheets(scans)] == ["MBDL0010001.jpg"] == [p.name for p in launch_listing(scans)]
        assert not sheet_list.has_sheet(locked)
        plan = bundles.plan_batch_quick(scans, skip_dir_for(scans))
        assert (plan.name, plan.problem) == ("M1", None)
        assert bundles.plan_batch(scans).name == "M1"
        with TestClient(create_app()) as client:
            answer = client.get("/api/batches/plan", params={"input": str(scans)}, headers={"Origin": "http://127.0.0.1:5757"})
        assert answer.status_code == 200 and answer.json()["name"] == "M1", answer.text
        # The scans folder itself unreadable: said in words, not a 500.
        assert subprocess.run(["icacls", str(scans), "/deny", f"{user}:(RD)"], **flags).returncode == 0
        try:
            unreadable = bundles.plan_batch_quick(scans, skip_dir_for(scans))
            assert unreadable.name is None and "could not be read" in unreadable.problem
        finally:
            subprocess.run(["icacls", str(scans), "/remove:d", user], **flags)
    finally:
        subprocess.run(["icacls", str(locked), "/remove:d", user], **flags)
