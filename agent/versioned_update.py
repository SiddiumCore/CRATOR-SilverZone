"""Immutable Windows payload transactions; the native launcher shares recovery metadata."""

import os
import re
import secrets
import shutil
import subprocess
import uuid
from pathlib import Path

from src.licensing.integrity import INTEGRITY_PATH, hash_file, is_link, payload_files, read_inventory, verify_payload

from .update_files import (
    UpdateError, atomic_metadata, installation_lock, read_metadata, read_pointer,
    recover_locked, payload_path, valid_reference,
)
from .update_policy import LAB_MESSAGE, UpdatePolicy
from .update_processes import commit_candidate, start_candidate, stop_candidate, wait_installation_exit
from .version import APP_ID
from .update_resources import check_copy_resources, remove_work_directory


WEBSITE_MESSAGE = "Install the new version from the website."
MANIFEST_FIELDS = {
    "schemaVersion", "appId", "platform", "version", "buildId", "layout", "payloadRoot",
    "managedPaths", "seededPaths", "bootstrap", "integrityPath",
}


class InstallerRequired(UpdateError):
    pass


def validate_manifest(package_root, expected_version):
    data = read_metadata(package_root / "update-manifest.json")
    if not isinstance(data, dict) or set(data) != MANIFEST_FIELDS:
        raise UpdateError("Release manifest fields are invalid")
    if data["appId"] != APP_ID:
        raise UpdateError("Release manifest belongs to a different application")
    if type(data["schemaVersion"]) is not int or data["schemaVersion"] != 2:
        raise UpdateError("Release manifest schema is invalid")
    if data["platform"] != "win-x64" or data["layout"] != "versioned-nuitka":
        raise UpdateError("Release manifest layout is invalid")
    if data["version"] != expected_version or not re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)",
                                                             str(data["version"])):
        raise UpdateError("Release tag and package manifest version do not match")
    build = data["buildId"]
    if not isinstance(build, str) or not re.fullmatch(r"[0-9A-Za-z][0-9A-Za-z._-]{0,79}", build) or ".." in build:
        raise UpdateError("Release build is invalid")
    reference = f"versions/{expected_version}-{build}"
    if not valid_reference(reference) or data["payloadRoot"] != reference or data["managedPaths"] != [reference]:
        raise UpdateError("Release managed-path contract is invalid")
    if data["seededPaths"] != [] or data["integrityPath"] != reference + "/CRATOR_Files/integrity.json":
        raise UpdateError("Release integrity-path contract is invalid")
    bootstrap = data["bootstrap"]
    if not isinstance(bootstrap, dict) or set(bootstrap) != {"version", "path", "sha256"}:
        raise UpdateError("Release bootstrap contract is invalid")
    if type(bootstrap["version"]) is not int or bootstrap["version"] != 1 or bootstrap["path"] != "CRATOR.exe":
        raise UpdateError("Release bootstrap contract is invalid")
    if not isinstance(bootstrap["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", bootstrap["sha256"]):
        raise UpdateError("Release bootstrap hash is invalid")
    if is_link(package_root) or {p.name for p in package_root.iterdir()} != {"CRATOR.exe", "versions", "update-manifest.json"}:
        raise UpdateError("Release roots are invalid")
    for path in (package_root / "versions", package_root / "CRATOR.exe"):
        if is_link(path):
            raise UpdateError("Release contains an unsafe path")
    if {p.name for p in (package_root / "versions").iterdir()} != {reference.split("/")[1]}:
        raise UpdateError("Release must contain exactly one version")
    payload = payload_path(package_root, reference)
    if hash_file(package_root / "CRATOR.exe") != bootstrap["sha256"]:
        raise UpdateError("Release bootstrap hash does not match")
    if not (payload / "CRATORRunner.exe").is_file() or is_link(payload / "CRATORRunner.exe"):
        raise UpdateError("Release runner is missing or unsafe")
    return data


def verify_candidate(folder, manifest):
    inventory = read_inventory(folder, version=manifest["version"], build=manifest["buildId"])
    listed = {entry["path"] for entry in inventory["files"]}
    actual = {path.relative_to(folder).as_posix() for path in payload_files(folder)}
    if any(path.split("/")[-1].casefold() == "gemini_config.json" for path in actual):
        raise UpdateError("Release contains settings that must stay on this computer")
    if actual != listed | {INTEGRITY_PATH, INTEGRITY_PATH + ".sig"}:
        raise UpdateError("Release contains unexpected files")
    result = verify_payload(folder, version=manifest["version"], build=manifest["buildId"])
    if not result.ok:
        raise UpdateError("The update could not be verified, so it was not installed.")
    if not {"CRATOR.exe", "CRATORRunner.exe"} <= listed:
        raise UpdateError("The release executables are not in its signed inventory")


def check_bootstrap(root, manifest):
    if is_link(root / "CRATOR.exe") or hash_file(root / "CRATOR.exe") != manifest["bootstrap"]["sha256"]:
        raise InstallerRequired(WEBSITE_MESSAGE)


def prune_versions(root, pointer):
    keep = {reference.split("/")[1].casefold() for reference in pointer.values()}
    try:
        folders = list((root / "versions").iterdir())
    except OSError:
        return
    for path in folders:
        if path.name.casefold() in keep or not valid_reference("versions/" + path.name):
            continue
        try:
            if path.is_dir() and not is_link(path):
                # Verify the absolute target is an immediate child; never follow a junction.
                if path.resolve().parent != (root / "versions").resolve():
                    continue
                shutil.rmtree(path)
        except OSError:
            pass  # Locked obsolete versions can be retried after the next committed update.


def start_payload(folder, arguments, nonce=None):
    environment = dict(os.environ)
    environment.pop("CRATOR_UPDATE_NONCE", None)
    if nonce is not None:
        environment["CRATOR_UPDATE_NONCE"] = nonce
    command = [str(folder / "CRATOR.exe"), *arguments]
    if nonce is not None and os.name == "nt":
        return start_candidate(command, folder, environment)
    return subprocess.Popen(command, cwd=str(folder), env=environment, close_fds=True, stdin=subprocess.DEVNULL,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def restart_unchanged(payload, *, pid_exists):
    """Start the installed CRATOR again after an update failed before anything was switched.

    The old agent quits to let the helper work, so a failure before the journal (disk full
    during the copy, a file held during verification, updates turned off meanwhile) used to
    leave no CRATOR running (inspection U3, 24 Oct 2026). Only the installed, verified
    payload is started, and only once no process of the installation runs any more.
    """
    import logging

    root = Path(payload["installRoot"]).absolute()
    try:
        wait_installation_exit(root, payload["oldPid"], payload.get("processIds", []), pid_exists, timeout=15,
                               programs=payload.get("processPrograms"))
        # Any other update operation holds this lock, and a journal means recovery is due:
        # in both cases nothing is started here (the launcher recovers on the next start).
        with installation_lock(root):
            if (root / "update-state.json").exists():
                return
            folder = payload_path(root, read_pointer(root)["active"])
            verified = verify_payload(folder, version=payload["oldVersion"]).ok
        if verified:
            # No new tab: the tab that started the update shows the result (agent.run_server).
            start_payload(folder, ["--update-restart"])
    except Exception:
        logging.getLogger(__name__).exception("CRATOR could not be restarted after the update failed")


def apply_transaction(payload, *, healthy, pid_exists, report, checkpoint=lambda phase: None):
    root = Path(payload["installRoot"]).absolute()
    package = Path(payload["packageRoot"]).absolute()
    manifest = validate_manifest(package, payload["targetVersion"])
    candidate = payload_path(package, manifest["payloadRoot"])
    verify_candidate(candidate, manifest)
    policy = UpdatePolicy(Path(payload["statusPath"]).parent / "settings.json")
    new_process = None
    with installation_lock(root, payload.get("lockHandle")):
        recover_locked(root)
        old = read_pointer(root)
        check_bootstrap(root, manifest)
        if policy.status()["updatesDisabled"]:
            raise UpdateError(LAB_MESSAGE)
        reference = manifest["payloadRoot"]
        final = root / reference
        if final.exists():
            # An interrupted attempt may already have finalized exactly these immutable bytes.
            verify_candidate(final, manifest)
            if read_inventory(final) != read_inventory(candidate):
                raise UpdateError("This release folder already exists. Install the new version from the website.")
        else:
            if len(final.name) < len("in-00000000"):
                raise UpdateError("The release folder name is too short. Install the new version from the website.")
            while True:
                incoming = root / "versions" / ("in-" + secrets.token_hex(4))
                check_copy_resources(candidate, incoming)
                try:
                    incoming.mkdir(exist_ok=False)
                    break
                except FileExistsError:
                    continue
            try:
                shutil.copytree(candidate, incoming, dirs_exist_ok=True)
                verify_candidate(incoming, manifest)
                for copied in payload_files(incoming):
                    with copied.open("r+b") as handle:
                        os.fsync(handle.fileno())
                # Copy and all verification occur before any pointer or journal mutation.
                if os.name == "nt":
                    import ctypes

                    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
                    kernel.MoveFileExW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32]
                    if not kernel.MoveFileExW(str(incoming), str(final), 0x8):
                        raise ctypes.WinError(ctypes.get_last_error())
                else:
                    os.rename(incoming, final)
            except BaseException:
                remove_work_directory(incoming, root / "versions")
                raise
        checkpoint("finalized")
        journal = {
            "phase": "prepared", "oldActive": old["active"], "oldPrevious": old["previous"],
            "newActive": reference, "version": manifest["version"], "build": manifest["buildId"],
            "nonce": uuid.uuid4().hex,
        }

        def phase(value):
            journal["phase"] = value
            atomic_metadata(root / "update-state.json", journal)
            checkpoint(value)

        phase("prepared")
        try:
            phase("waiting")
            wait_installation_exit(root, payload["oldPid"], payload.get("processIds", []), pid_exists,
                                   programs=payload.get("processPrograms"))
            if policy.status()["updatesDisabled"]:
                raise UpdateError(LAB_MESSAGE)
            pointer = {"active": reference, "previous": old["active"]}
            atomic_metadata(root / "current.json", pointer)
            checkpoint("pointer_replaced")
            phase("switched")
            new_process = start_payload(final, ["--updated-from", payload["oldVersion"]], journal["nonce"])
            checkpoint("process_started")
            phase("started")
            if not healthy(payload["host"], payload["port"], manifest["version"], manifest["buildId"],
                           journal["nonce"], process=new_process):
                raise UpdateError("The updated CRATOR did not start correctly.")
            phase("committed")
        except Exception as exc:
            stop_candidate(new_process)
            # When old processes timed out, preserve the pending journal for safe later recovery.
            wait_installation_exit(root, payload["oldPid"], payload.get("processIds", []), pid_exists,
                                   programs=payload.get("processPrograms"))
            atomic_metadata(root / "current.json", old)
            checkpoint("old_pointer_restored")
            old_folder = payload_path(root, old["active"])
            if not verify_payload(old_folder, version=payload["oldVersion"]).ok:
                raise UpdateError("The previous CRATOR could not be verified. Please reinstall CRATOR.") from exc
            start_payload(old_folder, ["--update-rollback"])
            checkpoint("old_process_started")
            phase("rolled_back")
            report("rolled_back", str(exc))
            prune_versions(root, old)
            return 1
        commit_candidate(new_process)
        report("updated", "")
        prune_versions(root, pointer)
        return 0
