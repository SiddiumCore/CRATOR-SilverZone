"""The release lock and the graphics-card part (onnxruntime-directml, ADR-059): what crator_build must hold, how an
existing one is brought to the lock, the notices that go with it, and Nuitka's configuration for DirectML.dll.
No environment is read or changed here except through injected values."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

from tools.notices.build_notices import notice_file
from tools.nuitka import release_build as build
from tools.nuitka import verify_build_env as lock

ROOT = Path(__file__).resolve().parents[1]
PYTHON = ("3.10.22", "hc20f281_0_cpython")


def _pins():
    return lock.lock_pins((ROOT / "build/nuitka/requirements-build.txt").read_text())


def test_the_lock_pins_onnxruntime_directml_and_not_plain_onnxruntime():
    pins = _pins()
    assert pins["onnxruntime-directml"] == "1.23.0"
    assert "onnxruntime" not in pins and "onnxruntime-gpu" not in pins


@pytest.mark.skipif(sys.platform != "win32", reason="requirements.txt asks for onnxruntime-directml on Windows only")
def test_requirements_ask_for_directml_on_windows_and_plain_onnxruntime_elsewhere():
    text = (ROOT / "requirements.txt").read_text()
    names = lock.runtime_names(text)
    assert "onnxruntime-directml" in names and "onnxruntime" not in names and "pywin32" in names
    assert "onnxruntime>=1.20.0; platform_system != \"Windows\"" in text.splitlines()


def test_runtime_names_leave_out_a_line_for_another_platform():
    text = 'a>=1\nb==2; platform_system == "Windows"\nc>=3; platform_system != "Windows"\n# d\n\ne[x]>=1\n'
    windows = sys.platform == "win32"
    assert lock.runtime_names(text) == (["a", "b", "e"] if windows else ["a", "c", "e"])


def test_the_lock_itself_has_no_problem():
    pins = _pins()
    needed = ["onnxruntime-directml", "numpy"]
    runtime = {name: pins[name] for name in needed}
    assert lock.problems(pins, dict(pins), PYTHON, runtime, needed) == []


def test_two_onnx_runtimes_or_a_package_outside_the_lock_are_refused():
    pins = _pins()
    installed = dict(pins, onnxruntime="1.23.2")  # the state after installing onnxruntime-directml over onnxruntime
    failures = lock.problems(pins, installed, PYTHON, {}, [])
    assert "onnxruntime 1.23.2 is installed but not in the lock" in failures
    assert any(line.startswith("Exactly one ONNX Runtime distribution (onnxruntime-directml)") for line in failures)
    # crator_build as it was before 2.4.0: plain onnxruntime only.
    before = {name: version for name, version in installed.items() if name != "onnxruntime-directml"}
    failures = lock.problems(pins, before, PYTHON, {}, [])
    assert "onnxruntime-directml: expected 1.23.0, found None" in failures
    assert any("installed: onnxruntime" in line for line in failures)
    extra_opencv = dict(pins, **{"opencv-contrib-python": "4.10.0.84"})
    assert any(line.startswith("Exactly one OpenCV distribution (opencv-python)") for line in
               lock.problems(pins, extra_opencv, PYTHON, {}, []))


def test_another_python_and_runtime_drift_are_refused():
    pins = _pins()
    failures = lock.problems(pins, dict(pins), ("3.10.21", "other"), {"onnxruntime-directml": "1.22.0"}, ["onnxruntime-directml"])
    assert "Python must be conda-forge 3.10.22 hc20f281_0_cpython" in failures
    assert "Runtime version drift for onnxruntime-directml: lock 1.23.0, omr 1.22.0" in failures


def test_the_update_removes_what_the_lock_does_not_name_and_installs_the_pins():
    pins = _pins()
    before = {name: version for name, version in pins.items() if name != "onnxruntime-directml"}
    before["onnxruntime"] = "1.23.2"
    assert lock.update_plan(pins, before) == {"remove": ["onnxruntime"], "install": ["onnxruntime-directml==1.23.0"]}
    assert lock.update_plan(pins, dict(pins)) == {"remove": [], "install": []}


def test_the_update_refuses_another_conda_python(tmp_path, monkeypatch):
    meta = tmp_path / "conda-meta"
    meta.mkdir()
    (meta / "python-3.10.21-x.json").write_text(json.dumps({"version": "3.10.21", "build": "x"}))
    with pytest.raises(ValueError, match="conda's part is not changed"):
        lock.plan(tmp_path)
    (meta / "python-3.10.21-x.json").unlink()
    (meta / "python-3.10.22-h.json").write_text(json.dumps({"version": PYTHON[0], "build": PYTHON[1]}))
    monkeypatch.setattr(lock, "installed_here", lambda: dict(_pins()))
    assert lock.plan(tmp_path) == {"remove": [], "install": []}


def test_make_build_env_removes_before_it_installs_and_never_creates_over_an_existing_environment():
    script = (ROOT / "build/nuitka/make_build_env.ps1").read_text()
    update = script[script.index("} elseif ($Update) {"):]
    assert update.index("pip uninstall") < update.index("pip install --no-deps --only-binary=:all:")
    assert "conda create" not in update and "--prefix $prefix --plan" in update
    assert script.count("& conda create") == 1 and "& conda create --yes --prefix $prefix --file" in script


def test_the_committed_notices_are_onnxruntime_directml_with_directml_terms():
    third = ROOT / "legal/third_party"
    index = json.loads((third / "index.json").read_text(encoding="utf-8"))["components"]
    names = {component["name"]: component for component in index}
    assert "onnxruntime" not in names and not (third / "onnxruntime-1.23.2").exists()
    component = names["onnxruntime-directml"]
    assert component["version"] == _pins()["onnxruntime-directml"]
    assert "onnxruntime/capi/DirectML.dll" in component["shippedPaths"]
    for name in component["files"]:
        data = notice_file(third, component, name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == component["sources"][name]["sha256"], name
    assert b"MICROSOFT DIRECTX MACHINE LEARNING (DIRECTML)" in notice_file(third, component, "upstream/DirectML-LICENSE.txt").read_bytes()
    pinned = json.loads((ROOT / "tools/notices/sources.json").read_text(encoding="utf-8"))["upstream"][component["id"]]
    assert {entry["file"]: entry["sha256"] for entry in pinned} == {
        name: source["sha256"] for name, source in component["sources"].items() if source.get("outsideEnvironment")}


def test_nuitka_takes_directml_beside_the_runtime_from_crator_s_own_configuration():
    text = build.PACKAGE_CONFIG.read_text(encoding="utf-8")
    lines = [line for line in text.splitlines() if line.startswith("- module-name:")]
    # One entry, for a module Nuitka's own configuration does not have (a duplicate stops the compile), with Nuitka's
    # checksum (checked with Nuitka 4.2.2's getYamlDataHash: without it Nuitka would fetch a schema checker).
    assert lines == ["- module-name: 'onnxruntime.capi' # checksum: 5e5f4552"]
    assert "          - 'DirectML'" in text.splitlines() and "      when: 'win32'" in text.splitlines()
    args = build.nuitka_arguments(Path("R:/src"), Path("R:/assets"), Path("R:/out"), Path("R:/report.xml"), "2.4.0", "sha-TEST")
    assert f"--user-package-configuration-file={build.PACKAGE_CONFIG}" in args
    assert "--include-package=onnxruntime.capi" in args


def _payload(tmp_path, dll=b"DirectML TEST bytes"):
    site = tmp_path / "site"
    (site / "onnxruntime/capi").mkdir(parents=True)
    (site / build.DIRECTML).write_bytes(b"DirectML TEST bytes")
    payload = tmp_path / "payload"
    capi = payload / "onnxruntime/capi"
    capi.mkdir(parents=True)
    (capi / "onnxruntime_pybind11_state.pyd").write_bytes(b"TEST")
    if dll is not None:
        (capi / "DirectML.dll").write_bytes(dll)
    return site, payload


def test_the_payload_must_hold_the_environment_s_directml_beside_the_runtime(tmp_path):
    site, payload = _payload(tmp_path)
    build.check_directml(payload, site)
    (payload / "DirectML.dll").write_bytes(b"DirectML TEST bytes")  # a second copy, the same file: allowed
    build.check_directml(payload, site)
    (payload / "DirectML.dll").write_bytes(b"another DirectML")
    with pytest.raises(ValueError, match="is not the build environment's DirectML.dll"):
        build.check_directml(payload, site)


def test_a_payload_without_directml_or_an_environment_without_it_is_refused(tmp_path):
    site, payload = _payload(tmp_path, dll=None)
    with pytest.raises(ValueError, match="missing beside onnxruntime's extension module"):
        build.check_directml(payload, site)
    (site / build.DIRECTML).unlink()
    with pytest.raises(ValueError, match="make_build_env.ps1 -Update"):
        build.check_directml(payload, site)
    site, payload = _payload(tmp_path / "other", dll=b"DirectML TEST bytes")
    (payload / "onnxruntime/capi/onnxruntime_pybind11_state.pyd").unlink()
    with pytest.raises(ValueError, match="missing beside"):
        build.check_directml(payload, site)
