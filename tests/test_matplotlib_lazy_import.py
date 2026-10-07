"""Reading sheets must not load matplotlib (ADR-008: importing it is slow; only the evaluation PDF charts use it, lazily)."""

import subprocess
import sys
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


def test_engine_runner_and_command_imports_do_not_load_matplotlib():
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; import src.engine, src.generic.runner, main; "
            "loaded = [name for name in sys.modules if name.split('.')[0] == 'matplotlib']; "
            "assert not loaded, loaded",
        ],
        cwd=REPOSITORY_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
