from pathlib import Path

from src.standalone_contact import _find_images
from src.tools.file_match import analyze_folder_file_match
from src.tools.jpg_compressor import get_compression_tasks


def _relative_sources(tasks, source_dir):
    return {
        Path(source).relative_to(source_dir).as_posix()
        for source, _destination in tasks
    }


def test_standalone_and_jpg_scans_ignore_only_macos_metadata(tmp_path):
    source_dir = tmp_path / "images"
    destination_dir = tmp_path / "compressed"
    source_dir.mkdir()
    (source_dir / "photo.JPG").touch()
    (source_dir / ".hidden-user.jpeg").touch()
    (source_dir / ".DS_Store").touch()
    (source_dir / "._photo.JPG").touch()

    user_hidden_dir = source_dir / ".album"
    user_hidden_dir.mkdir()
    (user_hidden_dir / "scan.tif").touch()

    for system_dir_name in (".Spotlight-V100", ".Trashes", "__MACOSX"):
        system_dir = source_dir / system_dir_name
        system_dir.mkdir()
        (system_dir / "metadata-image.jpeg").touch()

    standalone_files = {
        path.relative_to(source_dir).as_posix() for path in _find_images(source_dir)
    }
    assert standalone_files == {
        ".album/scan.tif",
        ".hidden-user.jpeg",
        "photo.JPG",
    }

    compression_tasks = get_compression_tasks(source_dir, destination_dir)
    assert _relative_sources(compression_tasks, source_dir.resolve()) == {
        ".album/scan.tif",
        ".hidden-user.jpeg",
        "photo.JPG",
    }


def test_file_match_ignores_macos_metadata_but_keeps_user_hidden_content(tmp_path):
    input_dir = tmp_path / "batches"
    input_dir.mkdir()

    batch = input_dir / "ABC1234 batch"
    batch.mkdir()
    (batch / "ABC1234-page.jpg").touch()
    (batch / ".hidden-user.jpeg").touch()
    (batch / ".DS_Store").touch()
    (batch / "._ABC1234-page.jpg").touch()
    (batch / ".Trashes").mkdir()
    (batch / ".drafts").mkdir()

    user_hidden_batch = input_dir / ".cohort"
    user_hidden_batch.mkdir()
    (user_hidden_batch / ".cohort-page.tif").touch()

    system_batch = input_dir / ".Spotlight-V100"
    system_batch.mkdir()
    (system_batch / "metadata.jpg").touch()

    result = analyze_folder_file_match(input_dir)

    assert result["folderCount"] == 2
    assert result["fileCount"] == 3
    assert result["totalJpg"] == 2
    assert result["totalTif"] == 1
    assert result["mismatches"] == [
        {
            "folder": "ABC1234 batch",
            "mismatchCount": 1,
            "expectedPrefix": "ABC1234",
        }
    ]
    assert result["nestedFolders"] == [
        {"folder": "ABC1234 batch", "nestedFolders": [".drafts"]}
    ]
