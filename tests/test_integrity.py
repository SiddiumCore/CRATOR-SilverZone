"""Signed synthetic payloads, startup scheduling and independent runner refusal."""

import base64
import json
import os
import threading
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives.serialization import load_der_private_key
from fastapi.testclient import TestClient

from licensing.tools.build_integrity import build_integrity
from src import build_info
from src.licensing.envelope import b64url
from src.licensing.integrity import INTEGRITY_PATH, IntegrityCheck, IntegrityResult, verify_payload, verify_runner
from src.runtime_paths import RuntimePaths
from tests.release_helpers import signed


def sign_inventory(root, transform=None):
    path = root / INTEGRITY_PATH
    data = json.loads(path.read_bytes())
    if transform:
        transform(data)
    raw, sig = signed(data)
    path.write_bytes(raw)
    path.with_name(path.name + ".sig").write_bytes(sig + b"\n")
    return data


@pytest.fixture
def payload(tmp_path, monkeypatch):
    monkeypatch.setenv("CRATOR_RELEASE_TEST_KEYS", "1")
    root = tmp_path / "payload"
    (root / "CRATOR_Files" / "ui").mkdir(parents=True)
    (root / "CRATOR_Files" / "ui/assets").mkdir()
    (root / "CRATOR.exe").write_bytes(b"TEST agent")
    (root / "CRATORRunner.exe").write_bytes(b"TEST runner")
    (root / "native.DLL").write_bytes(b"TEST native")
    (root / "CRATOR_Files" / "ui" / "index.html").write_bytes(b"TEST UI")
    from agent.version import APP_VERSION

    build_integrity(root, APP_VERSION, build_info.BUILD_ID, "test-rel-a")
    sign_inventory(root)
    return root


def test_payload_ok_and_sorted(payload):
    result = verify_payload(payload)
    assert result.ok and result.state == "ok" and result.reason == "ok"
    paths = [entry["path"] for entry in json.loads((payload / INTEGRITY_PATH).read_bytes())["files"]]
    assert paths == sorted(paths) and all("\\" not in name for name in paths)


def test_parallel_verification_rechecks_every_file_after_a_success(payload, monkeypatch):
    from src.licensing import integrity

    original = integrity._verify_entry
    checked = []
    def verify(root, entry):
        checked.append(entry["path"])
        return original(root, entry)
    monkeypatch.setattr(integrity, "_verify_entry", verify)
    entries = json.loads((payload / INTEGRITY_PATH).read_bytes())["files"]
    assert verify_payload(payload).ok
    assert sorted(checked) == [entry["path"] for entry in entries]
    checked.clear()
    (payload / "native.DLL").write_bytes(b"corrupt DLL")
    assert not verify_payload(payload).ok
    assert sorted(checked) == [entry["path"] for entry in entries]


@pytest.mark.parametrize("attack,reason", [
    ("byte", "hash_mismatch"), ("size", "size_mismatch"), ("missing", "missing_file"),
    ("dll", "extra_code"), ("exe", "extra_code"), ("pyd", "extra_code"), ("so", "extra_code"), ("dylib", "extra_code"),
    ("signature", "bad_signature"), ("missing_signature", "missing_file"),
])
def test_payload_tamper_is_read_only(payload, attack, reason):
    agent = payload / "CRATOR.exe"
    if attack == "byte":
        agent.write_bytes(b"test agent")
    elif attack == "size":
        agent.write_bytes(b"extra")
    elif attack == "missing":
        agent.unlink()
    elif attack in {"dll", "exe", "pyd", "so", "dylib"}:
        folder = payload / "unexpected" / "nested"
        folder.mkdir(parents=True)
        (folder / ("extra." + attack.upper())).write_bytes(b"TEST code")
    else:
        signature = payload / (INTEGRITY_PATH + ".sig")
        if attack == "signature":
            signature.write_bytes(b64url(bytes(64)).encode("ascii"))
        else:
            signature.unlink()
    before = {p.relative_to(payload).as_posix(): p.read_bytes() for p in payload.rglob("*") if p.is_file()}
    result = verify_payload(payload)
    assert result.state == "tampered" and result.reason == reason
    after = {p.relative_to(payload).as_posix(): p.read_bytes() for p in payload.rglob("*") if p.is_file()}
    assert after == before
    assert str(payload) not in repr(result)


def test_extra_non_code_is_allowed(payload):
    (payload / "notes.txt").write_text("TEST note")
    assert verify_payload(payload).ok


def test_licence_key_cannot_sign_integrity(payload, monkeypatch):
    monkeypatch.setenv("CRATOR_LICENCE_TEST_KEYS", "1")
    fixture = Path(__file__).parent / "fixtures/licensing/keys_TEST_licence.json"
    keys = json.loads(fixture.read_bytes())
    kid = next(iter(keys))
    path = payload / INTEGRITY_PATH
    data = json.loads(path.read_bytes())
    data["kid"] = kid
    raw = json.dumps(data).encode("utf-8")
    private = load_der_private_key(base64.b64decode(keys[kid]["private_pkcs8_b64"]), None)
    path.write_bytes(raw)
    path.with_name(path.name + ".sig").write_bytes(b64url(private.sign(raw)).encode("ascii"))
    assert verify_payload(payload).reason == "bad_signature"


@pytest.mark.parametrize("path", ["../escape", "/absolute", "C:/escape", "a\\b", "NUL.txt", "a:b", "dir./x", "x/../y"])
def test_signed_unsafe_paths_are_refused(payload, path):
    sign_inventory(payload, lambda data: data["files"][0].update(path=path))
    assert verify_payload(payload).reason == "bad_manifest"


def test_signed_case_alias_is_refused(payload):
    def duplicate(data):
        entry = dict(data["files"][0])
        entry["path"] = entry["path"].lower()
        data["files"].append(entry)
        data["files"].sort(key=lambda item: item["path"])

    sign_inventory(payload, duplicate)
    assert verify_payload(payload).reason == "bad_manifest"


def test_expected_build_and_version_are_checked(payload):
    assert verify_payload(payload, build="wrong").reason == "build_mismatch"
    assert verify_payload(payload, version="99.0.0").reason == "build_mismatch"


def test_duplicate_json_keys_refused(payload):
    path = payload / INTEGRITY_PATH
    data = json.loads(path.read_bytes())
    raw = path.read_bytes().replace(b'"v": 1', b'"v": 1, "v": 1')
    _, sig = signed(data, raw=raw)
    path.write_bytes(raw)
    path.with_name(path.name + ".sig").write_bytes(sig)
    assert verify_payload(payload).reason == "bad_signature"


def test_builder_excludes_runtime_state_without_excluding_assets(payload):
    for name in ("agent_work/job/run.log", "logs/CRATOR.log.1", "cache/matplotlib/fonts.json",
                 "licence/state.json", "usage/queue.json", "settings/gemini_config.json", "outputs/result.csv",
                 "current.json", "update-state.json", "install.json", "CRATOR_Files/gemini_config.json"):
        path = payload / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"TEST runtime")
    asset = payload / "CRATOR_Files/state.json"
    asset.write_bytes(b"TEST immutable")
    from agent.version import APP_VERSION

    path = build_integrity(payload, APP_VERSION, build_info.BUILD_ID, "test-rel-a")
    paths = {item["path"] for item in json.loads(path.read_bytes())["files"]}
    assert paths == {"CRATOR.exe", "CRATORRunner.exe", "native.DLL", "CRATOR_Files/ui/index.html", "CRATOR_Files/state.json"}


def test_runner_checks_actual_executable(payload):
    executable = payload / "CRATORRunner.exe"
    assert verify_runner(payload, executable).ok
    executable.write_bytes(b"test runner")
    assert verify_runner(payload, executable).reason == "hash_mismatch"
    assert verify_runner(payload, payload / "unlisted.exe").reason == "runner_unlisted"


def test_runner_normalizes_nuitka_short_directory_aliases(payload, monkeypatch):
    from src.licensing import integrity

    alias = payload.parent / "SHORTD~1" / "CRATORRunner.exe"
    original_resolve = Path.resolve
    def resolve(path, *args, **kwargs):
        return payload / "CRATORRunner.exe" if path == alias else original_resolve(path, *args, **kwargs)
    monkeypatch.setattr(Path, "resolve", resolve)
    monkeypatch.setattr(integrity, "is_link", lambda path: False)
    assert verify_runner(payload, alias).ok


@pytest.mark.skipif(os.name != "nt", reason="Windows case-insensitive command paths")
def test_runner_accepts_command_case_without_skipping_actual_hash(payload):
    executable = payload / "cratorrunner.EXE"
    assert verify_runner(payload, executable).ok
    executable.write_bytes(b"changed runner")
    assert not verify_runner(payload, executable).ok


def test_unlisted_code_case_alias_in_inventory_is_refused(payload, monkeypatch):
    from src.licensing import integrity

    files = list(integrity.payload_files(payload))
    monkeypatch.setattr(integrity, "payload_files", lambda root: iter(files + [payload / "crator.exe"]))
    assert verify_payload(payload).reason == "extra_code"


def test_runner_refuses_before_argument_parsing(payload, monkeypatch, capsys):
    import main

    monkeypatch.setattr(main, "parse_args", lambda: pytest.fail("must not parse inputs"))
    (payload / "CRATORRunner.exe").write_bytes(b"changed")
    paths = RuntimePaths(packaged=True, payload=payload, resources=payload / "CRATOR_Files", user_data=payload.parent / "user")
    with pytest.raises(SystemExit) as exit_info:
        main.runner_preflight(paths=paths, executable=payload / "CRATORRunner.exe", enforced=True)
    assert exit_info.value.code == 29
    assert str(payload) not in capsys.readouterr().err


def test_runner_checks_only_its_own_executable_not_the_whole_payload(payload, monkeypatch):
    # The agent checks the whole payload at start-up; repeating it per batch cost ~0.5 s (speed gate).
    import main
    from src.licensing import integrity

    monkeypatch.setattr(integrity, "verify_payload", lambda *a, **k: pytest.fail("runner must not hash the payload"))
    paths = RuntimePaths(packaged=True, payload=payload, resources=payload / "CRATOR_Files", user_data=payload.parent / "user")
    main.runner_preflight(paths=paths, executable=payload / "CRATORRunner.exe", enforced=True)


def test_source_runner_import_keeps_native_modules_lazy():
    result = subprocess.run(
        [sys.executable, "-c", "import main, sys; assert 'cv2' not in sys.modules; assert 'numpy' not in sys.modules"],
        cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr


def test_runner_defaults_follow_resources_only_when_packaged(tmp_path, monkeypatch):
    import main
    from src import runtime_paths

    relative = Path("templates/library/TEST")
    monkeypatch.setattr(runtime_paths, "is_packaged", lambda: False)
    assert main.runtime_template(relative) == relative
    monkeypatch.setattr(runtime_paths, "is_packaged", lambda: True)
    monkeypatch.setattr(runtime_paths, "resource_root", lambda: tmp_path)
    assert main.runtime_template(relative) == tmp_path / relative
    assert main.parse_args([])["template_path_default"] == str(tmp_path / "templates/default")
    assert main.parse_args(["--template-default", "user-relative"])["template_path_default"] == "user-relative"


@pytest.mark.parametrize("packaged,enforced", [(False, False), (False, True), (True, False)])
def test_runner_check_never_runs_in_source_or_unenforced(tmp_path, packaged, enforced):
    import main

    paths = RuntimePaths(packaged=packaged, payload=tmp_path, user_data=tmp_path / "user")
    main.runner_preflight(paths=paths, enforced=enforced, verifier=lambda *a, **k: pytest.fail("must not verify"))


def fake_manager():
    return SimpleNamespace(enforced=False, usage=None, start=lambda: None, close=lambda: None,
                           can_scan=lambda: (True, None), status=lambda: {"state": "dev", "reason": None, "features": {}})


def app_for(payload, monkeypatch, *, packaged=True, enforced=True, verify=None, timeout=60):
    from agent.app import create_app

    monkeypatch.setattr(build_info, "LICENSING", "enforce" if enforced else "off")
    monkeypatch.delenv("CRATOR_LICENSING", raising=False)
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    paths = RuntimePaths(packaged=packaged, payload=payload, resources=payload / "CRATOR_Files", user_data=payload.parent / "user")
    return create_app(runtime_paths=paths, licence_factory=fake_manager, integrity_verify=verify, integrity_timeout=timeout)


def test_batch_waits_without_delaying_health(payload, monkeypatch):
    entered, finish = threading.Event(), threading.Event()

    def verify(*args, **kwargs):
        entered.set()
        assert finish.wait(10)
        return IntegrityResult(True, "ok")

    app = app_for(payload, monkeypatch, verify=verify)
    with TestClient(app) as client, ThreadPoolExecutor(max_workers=1) as pool:
        assert entered.wait(2)
        started = threading.Event()

        def batch():
            started.set()
            return client.post("/session/missing/run")

        pending = pool.submit(batch)
        try:
            assert started.wait(2)
            assert client.get("/health").json()["integrity"] == "pending"
            assert not pending.done()
        finally:
            finish.set()
        assert pending.result(10).status_code == 404  # Passed integrity, then checked the session.
        assert client.get("/health").json()["integrity"] == "ok"


def test_pending_check_has_bounded_friendly_refusal(payload, monkeypatch):
    finish = threading.Event()
    app = app_for(payload, monkeypatch, verify=lambda *a, **k: (finish.wait(10), IntegrityResult(True, "ok"))[1], timeout=0)
    with TestClient(app) as client:
        try:
            response = client.post("/session/missing/run")
            assert response.status_code == 403
            assert response.json()["code"] == "licence_integrity_checking"
            assert "Try starting the batch again" in response.json()["message"]
        finally:
            finish.set()
            assert app.state.integrity.done.wait(2)


def test_failed_integrity_overrides_licence_state(payload, tmp_path):
    from src.licensing.manager import LicenceManager

    check = IntegrityCheck(payload, enabled=True, verify=lambda *a, **k: IntegrityResult(False, "hash_mismatch"))
    check.start()
    assert check.done.wait(2)
    manager = LicenceManager(tmp_path / "licence", enforced=True)
    manager.integrity = check
    assert manager.status()["state"] == "readonly"
    assert manager.status()["reason"] == "tampered"
    from src.licensing.client import LicenceError

    with pytest.raises(LicenceError) as error:
        manager.can_scan()
    assert error.value.code == "licence_tampered"


def test_tampered_api_refuses_new_work_with_safe_wording(payload, monkeypatch):
    app = app_for(payload, monkeypatch, verify=lambda *a, **k: IntegrityResult(False, "extra_code"))
    with TestClient(app) as client:
        assert app.state.integrity.done.wait(2)
        response = client.post("/session/missing/run")
        assert response.status_code == 403 and response.json()["code"] == "licence_tampered"
        assert "changed or damaged" in response.json()["message"]
        assert str(payload) not in response.text
        assert client.get("/health").status_code == 200


def test_model_damage_fails_before_batch_inputs(payload, monkeypatch):
    from src.generic import model_assets

    app = app_for(payload, monkeypatch, verify=lambda *a, **k: IntegrityResult(True, "ok"))

    def damaged():
        raise model_assets.ModelFileError()

    monkeypatch.setattr(model_assets, "validate_encrypted_models", damaged)
    with TestClient(app) as client:
        response = client.post("/session/missing/run")
        assert response.status_code == 400
        assert response.json()["detail"] == model_assets.DAMAGED_MODEL


@pytest.mark.parametrize("packaged,enforced", [(False, False), (False, True), (True, False)])
def test_agent_check_never_runs_in_source_or_unenforced(payload, monkeypatch, packaged, enforced):
    app = app_for(payload, monkeypatch, packaged=packaged, enforced=enforced,
                  verify=lambda *a, **k: pytest.fail("must not verify"))
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert not app.state.integrity.enabled
        assert app.state.integrity._thread is None


def test_test_keys_ignored_when_packaged(monkeypatch):
    from src.licensing import keys

    monkeypatch.setenv("CRATOR_RELEASE_TEST_KEYS", "1")
    monkeypatch.setenv("CRATOR_LICENCE_TEST_KEYS", "1")
    monkeypatch.setattr(keys, "is_packaged", lambda: True)
    assert keys.release_public_keys() == keys.RELEASE_PUBLIC_KEYS
    assert keys.public_keys() == keys.LICENCE_PUBLIC_KEYS


@pytest.mark.parametrize("site", [None, "https://TEST.invalid"])
def test_tamper_wording_with_and_without_site(monkeypatch, site):
    from src.licensing import config
    from src.licensing.messages import message

    monkeypatch.delenv("CRATOR_SITE", raising=False)
    monkeypatch.setattr(config, "SITE_BASE", site)
    monkeypatch.setattr(config, "is_packaged", lambda: True)  # the tamper message names the website in a packaged build
    text = message("tampered")
    assert text.startswith("This copy of CRATOR has been changed or damaged.")
    assert ("from https://TEST.invalid" in text) is bool(site)


def test_background_exception_refuses_without_exposing_paths(payload):
    def failed(*args, **kwargs):
        raise OSError(str(payload / "private-file"))

    check = IntegrityCheck(payload, enabled=True, verify=failed, retry_pause=0)
    check.start()
    assert check.done.wait(2)
    assert check.result.reason == "io_error" and check.state == "tampered"
    assert str(payload) not in repr(check.result)


def test_a_passing_read_error_is_retried_before_calling_the_copy_damaged(tmp_path):
    from src.licensing.integrity import IntegrityCheck, IntegrityResult

    results = iter([IntegrityResult(False, "io_error"), IntegrityResult(True, "ok")])
    check = IntegrityCheck(tmp_path, enabled=True, verify=lambda *_args, **_kwargs: next(results), retry_pause=0)
    check._run()
    assert check.result.ok


def test_a_lasting_read_error_still_blocks_after_the_retries(tmp_path):
    from src.licensing.integrity import IntegrityCheck, IntegrityResult

    calls = []

    def verify(*_args, **_kwargs):
        calls.append(1)
        return IntegrityResult(False, "io_error")

    check = IntegrityCheck(tmp_path, enabled=True, verify=verify, retry_pause=0)
    check._run()
    assert not check.result.ok and check.result.reason == "io_error" and len(calls) == 3
