"""Synthetic immutable installations signed only by the existing TEST release keys."""

import json
import zipfile

from agent.updater import APP_VERSION, build_release_manifest
from agent.update_files import atomic_metadata
from licensing.tools.build_integrity import build_integrity
from tests.release_helpers import signed


def create_payload(folder, version=APP_VERSION, build="old", executable=b"TEST agent"):
    resources = folder / "CRATOR_Files"
    (resources / "ui").mkdir(parents=True)
    (resources / "templates").mkdir()
    (folder / "CRATOR.exe").write_bytes(executable)
    (folder / "CRATORRunner.exe").write_bytes(b"TEST runner " + build.encode())
    (resources / "ui/index.html").write_bytes(b"TEST UI")
    (resources / "templates/template.json").write_bytes(b"{}")
    build_integrity(folder, version, build, "test-rel-a")
    path = resources / "integrity.json"
    raw, signature = signed(json.loads(path.read_bytes()))
    path.write_bytes(raw)
    path.with_suffix(".json.sig").write_bytes(signature)
    return folder


def create_package(root, version=APP_VERSION, build="new_TEST"):
    root.mkdir(parents=True, exist_ok=True)
    (root / "CRATOR.exe").write_bytes(b"TEST fixed bootstrap")
    create_payload(root / f"versions/{version}-{build}", version, build)
    build_release_manifest(root / "update-manifest.json", version=version, build=build)
    return root


def create_install(root):
    root.mkdir(parents=True)
    (root / "CRATOR.exe").write_bytes(b"TEST fixed bootstrap")
    create_payload(root / f"versions/{APP_VERSION}-old")
    reference = f"versions/{APP_VERSION}-old"
    atomic_metadata(root / "current.json", {"active": reference, "previous": reference})
    return root


def archive_package(root, destination):
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in root.rglob("*"):
            if path.is_file():
                archive.write(path, path.relative_to(root).as_posix())
    return destination


def staged_transaction(tmp_path, version="9.1.0"):
    install = create_install(tmp_path / "installed")
    staging = tmp_path / "updates/s-0123abcd"
    package = create_package(staging / "pkg", version)
    payload = {
        "installRoot": str(install), "stagingRoot": str(staging), "packageRoot": str(package),
        "statusPath": str(staging.parent / "status.json"), "oldPid": 111111,
        "processIds": [222222, 333333], "oldVersion": APP_VERSION, "targetVersion": version,
        "host": "127.0.0.1", "port": 18791,
    }
    path = staging / "apply-update.json"
    atomic_metadata(path, payload)
    return install, package, path


class FakeProcess:
    def __init__(self):
        self.pid = 444444
        self.stopped = False

    def poll(self):
        return 1 if self.stopped else None

    def wait(self, timeout=None):
        self.stopped = True
        return 0

    def terminate(self):
        self.stopped = True


def fake_processes(monkeypatch, healthy=True):
    launches = []

    def launch(folder, args, nonce=None):
        process = FakeProcess()
        launches.append((folder, args, nonce, process))
        return process

    monkeypatch.setattr("agent.updater._pid_exists", lambda pid: False)
    monkeypatch.setattr("agent.updater._healthy", lambda *args, **kw: healthy)
    monkeypatch.setattr("agent.versioned_update.start_payload", launch)
    monkeypatch.setattr("agent.versioned_update.stop_candidate", lambda process: process and process.terminate())
    monkeypatch.setattr("agent.update_processes.windows_processes", lambda: [])
    return launches
