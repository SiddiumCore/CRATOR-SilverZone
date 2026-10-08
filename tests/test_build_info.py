"""Source/frozen enforcement and release writer validation, without changing source metadata."""

import importlib.util
from pathlib import Path
import sys

import pytest

from src import build_info
from tools.write_build_info import main


@pytest.mark.parametrize("frozen", [False, True])
@pytest.mark.parametrize("constant", ["off", "enforce"])
@pytest.mark.parametrize("environment", [None, "off", "enforce", "ENFORCE"])
def test_enforcement(monkeypatch, frozen, constant, environment):
    monkeypatch.setattr(sys, "frozen", frozen, raising=False)
    monkeypatch.setattr(build_info, "LICENSING", constant)
    if environment is None:
        monkeypatch.delenv("CRATOR_LICENSING", raising=False)
    else:
        monkeypatch.setenv("CRATOR_LICENSING", environment)
    assert build_info.licensing_enforced() is (constant == "enforce" or (not frozen and environment == "enforce"))


def test_source_defaults():
    assert (build_info.LICENSING, build_info.CHANNEL, build_info.BUILD_ID,
            build_info.RELEASE_DATE, build_info.ENTITLEMENT) == ("off", "dev", "source", None, "free")


ARGS = ["--licensing", "enforce", "--channel", "stable", "--build-id", "v1.2.3-win64",
        "--release-date", "2026-10-09", "--entitlement", "paid"]


def test_writer_round_trip(tmp_path, monkeypatch):
    original = Path(build_info.__file__).read_bytes()
    target = tmp_path / "build_info.py"
    target.write_bytes(original)
    assert main(ARGS, target=target) == 0
    spec = importlib.util.spec_from_file_location("test_release_build", target)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert (module.LICENSING, module.CHANNEL, module.BUILD_ID, module.RELEASE_DATE, module.ENTITLEMENT) == (
        "enforce", "stable", "v1.2.3-win64", "2026-10-09", "paid")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setenv("CRATOR_LICENSING", "off")
    assert module.licensing_enforced()
    assert Path(build_info.__file__).read_bytes() == original
    assert b"\r\n" not in target.read_bytes()


@pytest.mark.parametrize("flag,value", [
    ("--licensing", "test"), ("--channel", ""), ("--channel", "stable\ncode"),
    ("--build-id", "'injection'"), ("--build-id", "x" * 129),
    ("--release-date", "2026-02-30"), ("--release-date", "2026-1-01"),
    ("--entitlement", "demo"),
])
def test_writer_rejects_invalid_values_before_writing(tmp_path, flag, value):
    target = tmp_path / "build_info.py"
    target.write_text("unchanged", encoding="utf-8")
    args = list(ARGS)
    args[args.index(flag) + 1] = value
    with pytest.raises(SystemExit, match="2"):
        main(args, target=target)
    assert target.read_text(encoding="utf-8") == "unchanged"
