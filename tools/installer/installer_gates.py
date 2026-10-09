"""Silent per-user acceptance of two real TEST installers, with guaranteed uninstall cleanup."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import winreg

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))

from test_launcher import start_hidden
from agent.update_files import installation_lock
from agent.update_processes import windows_processes
from tools.installer.build_installer import SCRIPT, hash_file, package_defines
from tools.nuitka.smoke_release import child_environment, request, wait_for
from src.release_paths import MAX_INSTALL_ROOT, path_length


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def tree_hashes(root, lock_digest=None):
    result = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            if path.name == "gemini_config.json":
                raise AssertionError("Settings must never be present in an installation tree")
            name = path.relative_to(root).as_posix()
            result[name] = lock_digest if name == "update.lock" and lock_digest is not None else hash_file(path)
    return result


def uninstall_key(app_id):
    return "Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\" + app_id + "_is1"


def registry_entry(app_id):
    for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, uninstall_key(app_id), 0, winreg.KEY_READ | view) as key:
                return {name: winreg.QueryValueEx(key, name)[0] for name in
                        ("DisplayName", "DisplayVersion", "InstallLocation", "UninstallString")}
        except FileNotFoundError:
            pass
    return None


def run_silent(executable, evidence, label, *, target=None):
    log = evidence / (label + ".log")
    args = [str(executable), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", f"/LOG={log}"]
    if target is not None:
        args += ["/CURRENTUSER", f"/DIR={target}"]
    process = start_hidden(args, os.environ.copy())
    try:
        code = process.wait(timeout=180)
    except subprocess.TimeoutExpired:
        subprocess.run(["taskkill.exe", "/PID", str(process.pid), "/T", "/F"],
                       capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=10)
        if process.poll() is None:
            process.kill()
        process.wait(timeout=10)
        raise
    if code == 0 and target is None and executable.name.lower().startswith("unins"):
        wait_for(lambda: not executable.parent.exists(), timeout=10)
    return {"exit": code, "log": str(log)}


def read_log(result):
    return Path(result["log"]).read_text(encoding="utf-8-sig")


def no_profile_artifacts(app_id, install):
    group = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/CRATOR TEST"
    desktop = Path(os.environ["USERPROFILE"]) / "Desktop/CRATOR TEST.lnk"
    # Also check a redirected Windows desktop, without changing it.
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                        "Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\User Shell Folders") as key:
        real_desktop = Path(os.path.expandvars(winreg.QueryValueEx(key, "Desktop")[0])) / "CRATOR TEST.lnk"
    default = Path(os.environ["LOCALAPPDATA"]) / "Programs/CRATOR TEST"
    result = {"uninstallEntry": registry_entry(app_id), "startMenuExists": group.exists(),
              "desktopShortcutExists": desktop.exists() or real_desktop.exists(),
              "defaultFolderExists": default.exists(), "gateFolderExists": install.exists()}
    assert result == {"uninstallEntry": None, "startMenuExists": False, "desktopShortcutExists": False,
                      "defaultFolderExists": False, "gateFolderExists": False}, result
    return result


def shortcut_target():
    script = (
        "$link = Join-Path $env:APPDATA 'Microsoft/Windows/Start Menu/Programs/CRATOR TEST/CRATOR TEST.lnk'; "
        "$shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($link); "
        "$shortcut.TargetPath"
    )
    return subprocess.check_output(["powershell.exe", "-NoProfile", "-Command", script],
                                   text=True, creationflags=subprocess.CREATE_NO_WINDOW).strip()


def verify_package(package, install, evidence, label):
    source = tree_hashes(package)
    source.pop("current.json", None)
    installed = tree_hashes(install)
    assert all(installed.get(name) == digest for name, digest in source.items()), "Installed package bytes differ"
    manifest = json.loads((package / "update-manifest.json").read_text())
    payload = install / manifest["payloadRoot"]
    assert tree_hashes(package / manifest["payloadRoot"]) == tree_hashes(payload), "Version folder file set differs"
    notices = [payload / "CRATOR_Files/legal/THIRD_PARTY_NOTICES.txt",
               payload / "CRATOR_Files/legal/third_party/index.json"]
    assert all(path.is_file() for path in notices)
    save(evidence / (label + "-files.json"), source)
    return {"matchedFiles": len(source), "matchedBytes": sum((package / name).stat().st_size for name in source),
            "hashInventory": str(evidence / (label + "-files.json")), "noticesPresent": True}


@contextmanager
def installed_running(install, roaming, local, manifest, evidence):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    assert port != 5757
    base = f"http://127.0.0.1:{port}"
    process = start_hidden([str(install / "CRATOR.exe")], child_environment(roaming, port, local=local), cwd=install)
    try:
        health = wait_for(lambda: request(base, "/health"))
        def verified():
            health = request(base, "/health")
            return health if health.get("integrity") != "pending" else None
        health = wait_for(verified)
        assert (health["version"], health["build"], health["integrity"]) == (
            manifest["version"], manifest["buildId"], "ok"
        ), health
        save(evidence, {"port": port, "health": health})
        yield {"port": port, "health": health}
    finally:
        try:
            request(base, "/shutdown", {})
        except OSError:
            pass
        def stopped():
            return not any(image and Path(image).resolve().is_relative_to(install.resolve())
                           for _, _, image in windows_processes())
        try:
            wait_for(stopped, timeout=20)
        finally:
            # Only the harness may clean up its own child processes; the installer never kills CRATOR.
            if not stopped():
                root = str(install).replace("'", "''")
                script = (f"$root = '{root}'; Get-CimInstance Win32_Process | Where-Object {{ $_.ExecutablePath -and "
                          "$_.ExecutablePath.StartsWith($root + '\\', [StringComparison]::OrdinalIgnoreCase) } | "
                          "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }")
                subprocess.run(["powershell.exe", "-NoProfile", "-Command", script], check=True,
                               creationflags=subprocess.CREATE_NO_WINDOW, capture_output=True)
            process.wait(timeout=15)


def refused(installer, install, evidence, label, message, *, lock_digest=None):
    before = tree_hashes(install, lock_digest)
    directories = sorted(path.relative_to(install).as_posix() for path in install.rglob("*") if path.is_dir())
    entry = registry_entry(package_defines_for_test_id())
    result = run_silent(installer, evidence, label, target=install)
    after = tree_hashes(install, lock_digest)
    assert result["exit"] != 0, result
    assert message in read_log(result), result
    assert before == after, f"{label} changed the installation"
    assert directories == sorted(path.relative_to(install).as_posix() for path in install.rglob("*") if path.is_dir())
    assert entry == registry_entry(package_defines_for_test_id()), f"{label} changed the uninstall entry"
    save(evidence / (label + "-before.json"), before)
    save(evidence / (label + "-after.json"), after)
    return {**result, "treeUnchanged": True, "uninstallEntryUnchanged": True, "filesHashed": len(before)}


def package_defines_for_test_id():
    import re
    return re.search(r'#define TestAppId "([^"]+)"', SCRIPT.read_text(encoding="utf-8"))[1]


def installer_gates(old_installer, new_installer, old_package, new_package, workspace, evidence):
    workspace, evidence = Path(workspace).resolve(), Path(evidence).resolve()
    allowed = (ROOT / "dist/installer-gates").resolve()
    if not workspace.is_relative_to(allowed):
        raise ValueError("Installer gate folders must be below this worktree's dist/installer-gates")
    old, new = [package_defines(package, test=True) for package in (old_package, new_package)]
    for installer, definitions in ((old_installer, old), (new_installer, new)):
        report = json.loads(Path(installer).with_suffix(".json").read_text())
        if report["defines"]["AppId"] != old["AppId"] or report["defines"]["TestBuild"] != 1:
            raise ValueError("Only installers with the separate TEST identity may run in gates")
        if report["sha256"] != hash_file(Path(installer)) or report["defines"]["PayloadRoot"] != definitions["PayloadRoot"]:
            raise ValueError("Installer artifact identity or bytes do not match the input package")
    workspace.mkdir(parents=True, exist_ok=True)
    evidence.mkdir(parents=True, exist_ok=True)
    install = workspace / "app"
    no_profile_artifacts(old["AppId"], install)
    roaming, local = workspace / "user", workspace / "local"
    for folder in (roaming, local):
        folder.mkdir(exist_ok=True)
        (folder / "keep_TEST.txt").write_text("Keep this synthetic user data.\n")
    results = {}
    def record(name, result):
        results[name] = result
        save(evidence / "installer-gates.json", results)
        print(f"installer {name}: passed", flush=True)
    try:
        result = run_silent(old_installer, evidence, "fresh", target=install)
        assert result["exit"] == 0, result
        pointer = json.loads((install / "current.json").read_text())
        assert pointer == {"active": old["PayloadRoot"], "previous": old["PayloadRoot"]}
        assert hash_file(old_package / "current.json") == hash_file(install / "current.json")
        entry = registry_entry(old["AppId"])
        assert entry and entry["DisplayName"].startswith("CRATOR TEST"), entry
        target = shortcut_target()
        assert Path(target).resolve() == (install / "CRATOR.exe").resolve(), target
        record("fresh", {**result, **verify_package(old_package, install, evidence, "fresh"),
                         "pointer": pointer, "pointerBytesMatchPackage": True, "uninstallEntry": entry, "shortcutTarget": target})
        manifest = json.loads((old_package / "update-manifest.json").read_text())
        with installed_running(install, roaming, local, manifest, evidence / "start-health.json") as health:
            record("start", health)
        result = run_silent(new_installer, evidence, "upgrade", target=install)
        assert result["exit"] == 0, result
        pointer = json.loads((install / "current.json").read_text())
        assert pointer == {"active": new["PayloadRoot"], "previous": old["PayloadRoot"]}
        # The old root manifest changes on upgrade; the old version folder stays byte-identical.
        old_version = tree_hashes(old_package / old["PayloadRoot"])
        assert old_version == tree_hashes(install / old["PayloadRoot"])
        record("upgrade", {**result, **verify_package(new_package, install, evidence, "upgrade"), "pointer": pointer,
                           "previousMatchedFiles": len(old_version)})
        manifest = json.loads((new_package / "update-manifest.json").read_text())
        with installed_running(install, roaming, local, manifest, evidence / "upgrade-health.json") as health:
            record("upgradeStart", health)
            record("runningRefusal", refused(new_installer, install, evidence, "running-refusal", "CRATOR is open"))
        record("downgradeRefusal", refused(old_installer, install, evidence, "downgrade", "A newer version"))
        # A repair follows the same pointer rule: previous is the old active reference.
        repair = run_silent(new_installer, evidence, "repair", target=install)
        repair_pointer = json.loads((install / "current.json").read_text())
        assert repair["exit"] == 0 and repair_pointer == {"active": new["PayloadRoot"], "previous": new["PayloadRoot"]}
        record("repair", {**repair, "pointer": repair_pointer, **verify_package(new_package, install, evidence, "repair")})
        journal = install / "update-state.json"
        save(journal, {"phase": "started", "oldActive": old["PayloadRoot"], "oldPrevious": old["PayloadRoot"],
                       "newActive": new["PayloadRoot"], "version": new["AppVersion"], "build": new["BuildId"], "nonce": "a" * 32})
        try:
            record("journalRefusal", refused(new_installer, install, evidence, "journal", "An update is still finishing"))
        finally:
            journal.unlink(missing_ok=True)
        lock_digest = hash_file(install / "update.lock")
        with installation_lock(install):
            record("lockRefusal", refused(new_installer, install, evidence, "locked", "Another update is running",
                                          lock_digest=lock_digest))
        assert hash_file(install / "update.lock") == lock_digest
        long_target = workspace / ("x" * (MAX_INSTALL_ROOT + 1 - path_length(workspace) - 1))
        assert path_length(long_target) == MAX_INSTALL_ROOT + 1 and not long_target.exists()
        result = run_silent(new_installer, evidence, "long-path", target=long_target)
        assert result["exit"] != 0 and not long_target.exists() and "very long path" in read_log(result)
        record("longPath", {**result, "utf16Units": path_length(long_target), "nothingCreated": True})
        # No elevation: inspect the exact compiled [Registry] branch and verify per-user mode skips it.
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(hive, "Software\\CRATOR TEST", 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
                    winreg.QueryValueEx(key, "DisableUpdates")
                raise AssertionError("Per-user TEST installation wrote lab policy")
            except FileNotFoundError:
                pass
        registry = SCRIPT.read_text(encoding="utf-8").split("[Registry]", 1)[1].split("[UninstallDelete]", 1)[0]
        entries = [line for line in registry.splitlines() if line.startswith("Root:")]
        assert all("Check: IsAdminInstallMode;" in line and "Root: HKLM64;" in line and
                   "uninsdeletevalue" in line for line in entries)
        record("labPolicy", {"method": "script decision check + real per-user policy absence",
                             "adminOnlyCondition": "IsAdminInstallMode", "root": "HKLM64", "value": "DisableUpdates=1",
                             "testKey": "Software\\CRATOR TEST", "perPcWriteAndRemovalTested": False})
        extra = install / "versions/9.0.0-in_app_TEST"
        extra.mkdir()
        (extra / "added_by_update.txt").write_text("TEST additional version\n")
        user_hashes = [hash_file(folder / "keep_TEST.txt") for folder in (roaming, local)]
        result = run_silent(install / "unins000.exe", evidence, "uninstall")
        assert result["exit"] == 0 and not install.exists(), result
        assert registry_entry(old["AppId"]) is None
        assert user_hashes == [hash_file(folder / "keep_TEST.txt") for folder in (roaming, local)]
        record("uninstall", {**result, "entireAppGone": True, "extraVersionGone": True, "uninstallEntryGone": True,
                             "isolatedUserDataKept": True, "noticesRemoved": True})
    finally:
        uninstaller = install / "unins000.exe"
        if uninstaller.is_file():
            cleanup = run_silent(uninstaller, evidence, "finally-uninstall")
            assert cleanup["exit"] == 0, cleanup
        results["cleanup"] = no_profile_artifacts(old["AppId"], install)
        save(evidence / "installer-gates.json", results)
    return results
