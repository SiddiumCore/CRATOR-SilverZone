from pathlib import Path
import shutil

from src import entry


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


def test_set_layout_is_a_successful_read_only_diagnostic(monkeypatch, tmp_path):
    input_dir = tmp_path / "input"
    output_dir = tmp_path / "output"
    input_dir.mkdir()
    source_image = REPOSITORY_ROOT / "inputs" / "Input_1.jpeg"
    test_image = input_dir / source_image.name
    shutil.copyfile(source_image, test_image)

    calls = []
    monkeypatch.setattr(
        entry,
        "show_template_layouts",
        lambda images, template, config: calls.append((list(images), template.path)),
    )

    result = entry.entry_point(
        input_dir,
        {
            "autoAlign": False,
            "output_dir": str(output_dir),
            "setLayout": True,
            "template_path": str(REPOSITORY_ROOT / "templates" / "main" / "template.json"),
            "template_path_default": str(
                REPOSITORY_ROOT / "templates" / "default" / "template.json"
            ),
            "template_name": "Main",
        },
        num_threads=4,
    )

    assert result is None
    assert calls == [([test_image], REPOSITORY_ROOT / "templates" / "main" / "template.json")]
    assert not output_dir.exists()
