import subprocess
import sys
from pathlib import Path

from src import core
from src.entry import processing_threads_for_diagnostics


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


def test_core_import_does_not_load_matplotlib_pyplot():
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import sys; "
                "import src.core; "
                "assert 'matplotlib.pyplot' not in sys.modules"
            ),
        ],
        cwd=REPOSITORY_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr


def test_diagnostic_pyplot_preserves_historical_figure_size(monkeypatch):
    fake_pyplot = type(
        "FakePyplot",
        (),
        {"rcParams": {"figure.figsize": [6.4, 4.8]}},
    )()
    fake_matplotlib = type("FakeMatplotlib", (), {"pyplot": fake_pyplot})()
    monkeypatch.setitem(sys.modules, "matplotlib", fake_matplotlib)
    monkeypatch.setitem(sys.modules, "matplotlib.pyplot", fake_pyplot)

    assert core._get_pyplot() is fake_pyplot
    assert fake_pyplot.rcParams["figure.figsize"] == (10.0, 8.0)


def test_macos_interactive_diagnostics_force_single_threaded_window_access():
    assert processing_threads_for_diagnostics(4, 0, "darwin") == 4
    assert processing_threads_for_diagnostics(4, 1, "darwin") == 4
    assert processing_threads_for_diagnostics(4, 2, "darwin") == 1
    assert processing_threads_for_diagnostics(8, 6, "darwin") == 1


def test_windows_diagnostic_thread_count_is_unchanged():
    assert processing_threads_for_diagnostics(4, 2, "win32") == 4
    assert processing_threads_for_diagnostics(8, 6, "win32") == 8
