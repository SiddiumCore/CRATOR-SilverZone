"""Artifact acceptance harness: real local Worker, repository samples and isolated TEST installs."""

import argparse
import csv
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import threading
import time
import urllib.error

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.nuitka.release_build import json_file
from src.release_paths import audit_zip_paths, path_length
from agent.update_resources import STAGING_PATTERN, INCOMING_PATTERN
from tools.nuitka.smoke_release import (
    batch, child_environment, current_terms, install_archive, request, running, self_tests, ui_routes, wait_for,
)

BUILD_PYTHON = Path.home() / ".conda/envs/crator_build/python.exe"
OMR_PYTHON = Path.home() / ".conda/envs/omr/python.exe"


def static_gate(archive):
    return {"zipPaths": audit_zip_paths(archive)}


def folder_bytes(folder):
    return sum(path.stat().st_size for path in folder.rglob("*") if path.is_file()) if folder.exists() else 0


def update_storage_report(install, roaming, local):
    """Wait for the helper's final cleanup, then prove bounded disk retention."""
    pointer = json.loads((install / "current.json").read_text())
    keep = {reference.split("/")[1] for reference in pointer.values()}
    for name in ("licence", "updates", "agent_work", "logs", "cache"):
        assert not (roaming / name).exists(), f"PC data leaked into Roaming: {name}"
    updates = local / "updates"
    staging = [path.name for path in updates.iterdir() if STAGING_PATTERN.fullmatch(path.name)] if updates.exists() else []
    versions = {path.name for path in (install / "versions").iterdir() if path.is_dir()}
    if staging or any(INCOMING_PATTERN.fullmatch(name) for name in versions) or versions != keep:
        return None
    return {"roamingBytes": folder_bytes(roaming), "localBytes": folder_bytes(local),
            "retainedVersions": sorted(versions), "stagingFolders": staging}


def observed_update_path(local, install):
    targets = []
    for base in (local / "updates", install / "versions"):
        if base.exists():
            targets.extend(path for path in base.rglob("*") if path.is_file())
    worst = max(targets, key=path_length, default=None)
    return {"worstObservedPath": str(worst) if worst else "", "worstObservedCharacters": path_length(worst) if worst else 0}


def admin(path, body=None, *, method=None):
    import urllib.request

    headers = {"Host": "admin.test", "X-Dev-Admin": "owner@test.invalid", "Content-Type": "application/json"}
    data = json.dumps(body).encode() if body is not None else None
    with urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:18791" + path,
                                                       data=data, headers=headers, method=method),
                                timeout=30) as response:
        return json.load(response)


def new_key(kind):
    return admin("/admin/api/keys", {"type": kind, "count": 1, "seats": 5, "customer": {"school": "TEST School"},
                                    "updatesUntil": int(time.time()) + 366 * 86400})["keys"][0]


def activate(base, key):
    status = request(base, "/api/licence/activate", {"key": key["key"], "terms": current_terms()})
    assert status["state"] in ("licensed", "demo"), status
    return status


def workbook(path):
    from openpyxl import load_workbook

    book = load_workbook(path)
    try:
        return {sheet.title: [list(row) for row in sheet.values] for sheet in book}
    finally:
        book.close()


def output_values(output, *, ignore_timing=False):
    sheets = [json.loads(line) for line in (output / ".crator/sheets.jsonl").read_text(encoding="utf-8").splitlines()]
    values = {"sheets": sheets, "csv": {}, "xlsx": {}}
    for path in output.glob("*.csv"):
        with path.open(encoding="utf-8-sig", newline="") as stream:
            values["csv"][path.name] = list(csv.reader(stream))
    for path in output.glob("*.xlsx"):
        values["xlsx"][path.name] = workbook(path)
        if ignore_timing:
            for row in values["xlsx"][path.name].get("Run info", []):
                if row[0] in ("Started", "Processing speed (sheets/min)"):
                    row[1] = "<timing ignored>"
    return values


def runner(command, scans, template, output, user, evidence, label, *, config=None, workers=4,
           skip_export=False, licensing="off"):
    env = child_environment(user, 18796)
    env.update(CRATOR_LICENSING=licensing, PYTHONIOENCODING="utf-8")
    if Path(command[0]).name.lower() == "python.exe":
        prefix = Path(command[0]).parent
        env["CONDA_PREFIX"] = str(prefix)
        env["PATH"] = ";".join(str(prefix / part) for part in ("", "Library/bin", "Scripts")) + ";" + env["PATH"]
        if licensing == "enforce":
            env.update(CRATOR_LICENCE_TEST_KEYS="1", CRATOR_RELEASE_TEST_KEYS="1",
                       CRATOR_LICENCE_API="http://127.0.0.1:18791")
    args = [*map(str, command), "-i", str(scans), "-o", str(output), "--template", str(template),
            "--numThreads", str(workers), "--formats", "csv,xlsx"]
    if config:
        args += ["--resourceConfig", str(config)]
    if skip_export:
        args.append("--skipExport")
    start = time.perf_counter()
    with (evidence / f"{label}.log").open("wb") as log:
        result = subprocess.run(args, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
                                creationflags=subprocess.CREATE_NO_WINDOW, timeout=600)
    elapsed = time.perf_counter() - start
    if result.returncode:
        raise RuntimeError(f"{label}: runner exited {result.returncode}; see its log")
    summary = json.loads((output / ".crator/run.json").read_text(encoding="utf-8"))
    return {"seconds": elapsed, "readingSeconds": summary["seconds"], "rate": summary["sheetsPerMinute"],
            "workers": summary["workers"], "sheets": summary["counts"]["total"]}


def samples(install, manifest, paid_user, workspace, evidence):
    command = [install / manifest["payloadRoot"] / "CRATORRunner.exe"]
    found = [("inputs", ROOT / "inputs", ROOT / "templates/library/olympiad-50/template.json",
              ROOT / "templates/config.json")]
    for template in sorted((ROOT / "samples").rglob("template.json")):
        folder = template.parent
        if not any(path.suffix.lower() in (".png", ".jpg", ".jpeg", ".pdf") for path in folder.rglob("*")):
            continue
        config = folder / "config.json"
        if not config.exists():
            config = folder.parent / "config.json"
        found.append((folder.relative_to(ROOT / "samples").as_posix(), folder, template,
                      config if config.exists() else None))
    results = []
    for index, (name, scans, template, config) in enumerate(found):
        outputs = {}
        timings = {}
        for engine, cmd in (("built", command), ("build_source", [BUILD_PYTHON, ROOT / "main.py"]),
                            ("omr_source", [OMR_PYTHON, ROOT / "main.py"])):
            # The workbook records its output folder. Use the same real path for all engines.
            output = workspace / "samples-identical" / str(index) / "run"
            timings[engine] = runner(cmd, scans, template, output, paid_user, evidence,
                                     f"sample-{index}-{engine}", config=config)
            outputs[engine] = output_values(output, ignore_timing=True)
            retained = output.parent / engine / "run"
            retained.parent.mkdir(parents=True)
            if output.resolve().parent != retained.resolve().parent.parent:
                raise RuntimeError("Sample output archive escaped its generated workspace")
            output.rename(retained)
        differences = [engine for engine in ("build_source", "omr_source") if outputs[engine] != outputs["built"]]
        item = {"sample": name, "sheets": timings["built"]["sheets"], "identical": not differences,
                "differentEngines": differences, "timings": timings,
                "ignoredTimingCells": ["Run info / Started", "Run info / Processing speed (sheets/min)"]}
        results.append(item)
        json_file(evidence / "samples.json", results)
        if differences:
            json_file(evidence / f"difference-{index}.json", outputs)
        print(f"sample {name}: {item['sheets']} sheets, {'identical' if not differences else 'DIFFERENT'}", flush=True)
    assert all(item["identical"] for item in results), "Sample values differ; inspect retained differences"
    return results


def speed(install, manifest, paid_user, workspace, evidence):
    scans = workspace / "benchmark"
    scans.mkdir()
    family = ROOT / "samples/community/UPSC-mock"
    for index in range(300):
        shutil.copyfile(family / "scan-angles/angle-1.jpg", scans / f"sheet_{index:03d}.jpg")
    trials = {"built": [], "source": []}
    commands = {"built": [install / manifest["payloadRoot"] / "CRATORRunner.exe"],
                "source": [BUILD_PYTHON, ROOT / "main.py"]}
    for index in range(4):
        for label in (("source", "built") if index % 2 == 0 else ("built", "source")):
            timing = runner(commands[label], scans, family / "template.json", workspace / "bench" / label / str(index),
                            paid_user, evidence, f"speed-{label}-{index}", config=ROOT / "templates/config.json",
                            workers=4, skip_export=True, licensing="enforce")
            if index:
                trials[label].append(timing)
            print(f"speed {label} {index}: {timing['seconds']:.3f} s", flush=True)
    medians = {name: statistics.median(row["seconds"] for row in rows) for name, rows in trials.items()}
    reading = {name: statistics.median(row["readingSeconds"] for row in rows) for name, rows in trials.items()}
    change = (medians["built"] / medians["source"] - 1) * 100
    report = {"sheets": 300, "warmups": 1, "licensing": "paid TEST for both commands",
              "trials": trials, "medianSeconds": medians,
              "readingMedianSeconds": reading, "changePercent": change, "passed": change <= 2}
    json_file(evidence / "speed.json", report)
    assert report["passed"], f"Built runner speed regression: {change:.3f}%"
    return report


def startup(install, manifest, user, evidence):
    trials = []
    for index in range(5):
        with running(install, user, 18796, evidence / str(index)) as (base, health, timing):
            ui_routes(base, health, manifest)
            trials.append(timing)
    return {"trials": trials, "cache": "warm; first fresh-install start retained in initial-gates.json",
            "healthMedianSeconds": statistics.median(item["healthSeconds"] for item in trials),
            "integrityMedianSeconds": statistics.median(item["integritySeconds"] for item in trials)}


def demo_gate(install, workspace, evidence):
    key = new_key("demo")
    json_file(workspace / "demo-key_TEST.json", key)
    user = workspace / "demo-user"
    output = workspace / "demo" / "run"
    with running(install, user, 18797, evidence / "demo") as (base, health, timing):
        repeated = False
        try:
            status = activate(base, key)
        except urllib.error.HTTPError as error:
            if error.code != 403 or "demo_used_on_pc" not in error.msg:
                raise
            # Local TEST database only: allow repeat acceptance on this same development PC.
            admin("/admin/api/keys/" + key["id"], {"allowRepeatDemo": True}, method="PATCH")
            repeated = True
            status = activate(base, key)
        assert status["state"] == "demo", status
        batch(base, ROOT / "inputs", output, workers=2)
        wait_for(lambda: (output / ".crator/seal.json").exists())
        eval_start = time.perf_counter()
        config = {"version": 1, "name": "TEST evaluation", "questions": [f"F{i:03}" for i in range(1, 51)],
                  "setColumn": None, "defaultSet": "A",
                  "sets": {"A": {"answers": {f"F{i:03}": "C" for i in range(1, 51)}}}}
        request(base, "/api/eval/run", {"dir": str(output), "config": config,
                                        "formats": ["csv", "xlsx"], "report": True,
                                        "studentReports": True, "checkedSheets": True, "checkedSheetsWidth": 1000})
        wait_for(lambda: (output / ".crator/evaluation_summary.json").exists(), 180)
        summary = json.loads((output / ".crator/evaluation_summary.json").read_text())
        eval_seconds = time.perf_counter() - eval_start
        assert summary["summary"]["counts"]["evaluated"] == 2, summary["warnings"]
        from openpyxl import load_workbook
        import pypdfium2 as pdfium

        marks = {}
        for path in [output / "run.xlsx", Path(summary["paths"]["xlsx"])]:
            book = load_workbook(path)
            marks[path.name] = all("CRATOR demo" in (sheet.oddHeader.right.text or "") for sheet in book)
            assert marks[path.name] and book.properties.description == "Made with the CRATOR demo"
            book.close()
        for kind in ("pdf", "studentPdf"):
            with pdfium.PdfDocument(summary["paths"][kind]) as pdf:
                marks[kind] = all("CRATOR DEMO" in page.get_textpage().get_text_range() for page in pdf)
                assert marks[kind]
        reference = json.loads((install / "current.json").read_text())["active"]
        result = subprocess.run([str(install / reference / "CRATORRunner.exe"), "-i", str(ROOT / "inputs"),
                                 "-o", str(workspace / "demo-without-ticket")], env=child_environment(user, 18797),
                                capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=60)
        assert result.returncode == 24, (result.returncode, result.stderr[-1000:])
        assert b"Start this demo batch from CRATOR" in result.stderr
        return {"state": status["state"], "ticket": True, "seal": True, "evaluate": True,
                "marks": marks, "runnerWithoutTicketExit": result.returncode, "startup": timing,
                "evaluateSeconds": eval_seconds, "evaluatedSheets": 2, "repeatDemoTestOverride": repeated}


def tamper(install, manifest, user, evidence):
    # Use a native DLL that is not loaded on the agent startup path.
    candidates = list((install / manifest["payloadRoot"]).rglob("pdfium.dll"))
    target = candidates[0]
    original = target.read_bytes()
    changed = bytearray(original)
    changed[-1] ^= 1
    try:
        target.write_bytes(changed)
        with running(install, user, 18796, evidence / "tampered") as (base, health, timing):
            status = request(base, "/api/licence")
            assert health["integrity"] == "tampered", health
            assert status["state"] == "readonly" and status["reason"] == "tampered", status
    finally:
        target.write_bytes(original)
    with running(install, user, 18796, evidence / "restored") as (base, health, timing):
        assert health["integrity"] == "ok", health
    return {"dll": str(target.relative_to(install)), "changedBytes": 1, "tampered": True, "restored": True}


def update(archive, install, user, key, evidence, *, fail_health=False):
    manifest = install_archive(archive, install)
    killed = threading.Event()
    monitor_error = []
    def stop_candidate():
        try:
            def started():
                path = install / "update-state.json"
                if path.exists():
                    journal = json.loads(path.read_text())
                    return journal if journal["phase"] == "started" else None
            journal = wait_for(started, 180)
            candidate = install / journal["newActive"] / "CRATOR.exe"
            script = ("Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -eq '"
                      + str(candidate).replace("'", "''") + "' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }")
            subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True,
                           creationflags=subprocess.CREATE_NO_WINDOW)
            killed.set()
        except Exception as error:
            monitor_error.append(str(error))
    with running(install, user, 18798, evidence) as (base, health, timing):
        activate(base, key)
        checked = request(base, "/updater/check", {})
        assert checked["state"] == "available", checked
        assert checked["latestVersion"] != manifest["version"], checked  # the feed must offer another version
        thread = threading.Thread(target=stop_candidate) if fail_health else None
        if thread:
            thread.start()
        request(base, "/updater/install", {})
        local = user.with_name(user.name + "-local")
        paths_seen = observed_update_path(local, install)
        def finalized():
            path = install / "update-state.json"
            if path.exists():
                journal = json.loads(path.read_text())
                return journal if journal["phase"] in ("committed", "rolled_back") else None
        journal = wait_for(finalized, 240)
        if thread:
            thread.join(10)
            assert killed.is_set() and not monitor_error, monitor_error
        expected = "rolled_back" if fail_health else "committed"
        assert journal["phase"] == expected, journal
        expected_version = manifest["version"] if fail_health else checked["latestVersion"]
        def ready():
            result = request(base, "/health")
            return result if result["version"] == expected_version and result["integrity"] == "ok" else None
        result = wait_for(ready)
        pointer = json.loads((install / "current.json").read_text())
        storage = wait_for(lambda: update_storage_report(install, user, local))
        return {"phase": journal["phase"], "pointer": pointer, "health": result, "forcedHealthFailure": fail_health,
                "storage": storage, **paths_seen}


def readonly(archive, install, user, key, evidence):
    install_archive(archive, install)
    identity = subprocess.check_output(["whoami", "/user", "/fo", "csv", "/nh"], text=True)
    sid = next(csv.reader([identity.strip()]))[1]
    # Basic W/D include SYNCHRONIZE, also needed for read/execute. Use specific write/delete rights.
    rights = f"*{sid}:(OI)(CI)(WD,AD,WEA,WA,DE,DC)"
    subprocess.run(["icacls", str(install), "/deny", rights], check=True, capture_output=True)
    try:
        pointer = json.loads((install / "current.json").read_text())
        for folder in (install, install / pointer["active"]):
            try:
                (folder / "TEST_write_probe.tmp").write_bytes(b"TEST write should be refused")
            except PermissionError:
                continue
            raise AssertionError("The current-user ACL did not refuse a write")
        with running(install, user, 18799, evidence) as (base, health, timing):
            assert health["integrity"] == "ok", health
            activate(base, key)
            checked = request(base, "/updater/check", {})
            assert checked["state"] == "available", checked
            try:
                request(base, "/updater/install", {})
            except urllib.error.HTTPError:
                pass
            status = request(base, "/updater/status")
            assert status["state"] == "installer_required", status
            return {"started": True, "health": health, "updates": status["message"],
                    "acl": "deny current-user writes and deletion; retain read/execute/SYNCHRONIZE",
                    "rootAndPayloadWriteProbesRefused": True}
    finally:
        subprocess.run(["icacls", str(install), "/remove:d", f"*{sid}", "/T", "/C"], check=True, capture_output=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--mode", choices=("static", "initial", "samples", "speed", "startup", "updates", "readonly", "installer"),
                        default="initial")
    parser.add_argument("--workspace", type=Path, default=ROOT / "dist/release-gates")
    parser.add_argument("--installer-old", type=Path)
    parser.add_argument("--installer-new", type=Path)
    parser.add_argument("--package-old", type=Path)
    parser.add_argument("--package-new", type=Path)
    options = parser.parse_args()
    options.evidence.mkdir(parents=True, exist_ok=True)
    if options.mode == "installer":
        from tools.installer.installer_gates import installer_gates
        if not all((options.installer_old, options.installer_new, options.package_old, options.package_new)):
            parser.error("installer mode requires --installer-old/new and --package-old/new")
        workspace = options.workspace
        if workspace == ROOT / "dist/release-gates":
            workspace = ROOT / "dist/installer-gates"
        installer_gates(options.installer_old, options.installer_new, options.package_old, options.package_new,
                        workspace, options.evidence)
        print("installer: passed", flush=True)
        return
    if options.zip is None:
        parser.error("--zip is required for archive gates")
    static = static_gate(options.zip)
    json_file(options.evidence / "static-gates.json", static)
    if options.mode == "static":
        print(json.dumps(static, indent=2))
        return
    workspace = options.workspace.resolve()
    workspace.mkdir(parents=True, exist_ok=True)
    install = workspace / "install"
    manifest = json.loads((install / "update-manifest.json").read_text()) if install.exists() else install_archive(options.zip, install)
    paid_user = workspace / "paid-user"
    if options.mode == "initial":
        results = {"selfTests": self_tests(install, manifest, workspace / "selftest-user", options.evidence)}
        key = new_key("paid")
        json_file(workspace / "paid-key_TEST.json", key)
        with running(install, paid_user, 18796, options.evidence / "paid") as (base, health, timing):
            results.update(health=health, startup=timing, routes=ui_routes(base, health, manifest))
            results["paidActivation"] = activate(base, key)["state"]
            output = workspace / "paid-smoke" / "run"
            results["batch"] = batch(base, ROOT / "inputs", output)
            values = output_values(output)
            rows = values["csv"]["run.csv"]
            assert len(rows) == 3 and len(rows[0]) == 67
            results["paidAcceptance"] = admin("/admin/api/keys/" + key["id"])
        results["demo"] = demo_gate(install, workspace, options.evidence)
        results["tamper"] = tamper(install, manifest, paid_user, options.evidence)
    elif options.mode == "samples":
        results = samples(install, manifest, paid_user, workspace, options.evidence)
    elif options.mode == "speed":
        results = speed(install, manifest, paid_user, workspace, options.evidence)
    elif options.mode == "startup":
        results = startup(install, manifest, paid_user, options.evidence)
    else:
        key = json.loads((workspace / "paid-key_TEST.json").read_text())
        def fresh(name):
            target = workspace / name
            index = 0
            while target.exists():
                index += 1
                target = workspace / f"{name}-{index}"
            return target
        if options.mode == "readonly":
            results = {"readonly": readonly(options.zip, fresh("readonly-install"), paid_user, key, options.evidence)}
            json_file(options.evidence / "readonly-gates.json", results)
            print("readonly: passed", flush=True)
            return
        results = {"update": update(options.zip, fresh("update-install"), paid_user, key, options.evidence / "update")}
        json_file(options.evidence / "updates-gates.json", results)
        results["rollback"] = update(options.zip, fresh("rollback-install"), paid_user, key,
                                     options.evidence / "rollback", fail_health=True)
        json_file(options.evidence / "updates-gates.json", results)
        results["readonly"] = readonly(options.zip, fresh("readonly-install"), paid_user, key, options.evidence / "readonly")
    json_file(options.evidence / (options.mode + "-gates.json"), results)
    print(f"{options.mode}: passed", flush=True)


if __name__ == "__main__":
    main()
