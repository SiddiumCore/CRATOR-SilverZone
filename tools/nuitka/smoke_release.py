"""Run the v2 archive through its stable launcher, with isolated state and a free loopback port."""

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
import uuid
import zipfile

ROOT = Path(__file__).resolve().parents[2]


def current_terms(institution="TEST School"):
    """An acceptance of the current bundled Terms and Privacy policy, read from the front matter of
    legal/terms.md and legal/privacy.md as the app does (src/licensing/legal.py versions()). A fixed
    version goes stale with the next legal update, and the app then refuses to scan (terms_required)."""
    def version(name):
        front = (ROOT / "legal" / f"{name}.md").read_text(encoding="utf-8").split("---", 2)[1]
        return dict(line.split(": ", 1) for line in front.strip().splitlines() if ": " in line)["version"]
    return {"version": version("terms"), "privacyVersion": version("privacy"), "acceptedAt": int(time.time()),
            "institution": institution}


def request(base, path, data=None, *, form=None):
    headers = {"Origin": base}
    body = None
    if data is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(data).encode()
    if form is not None:
        boundary = "CRATOR-TEST-" + uuid.uuid4().hex
        parts = []
        for name, value in form.items():
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n')
        body = ("".join(parts) + f"--{boundary}--\r\n").encode()
        headers["Content-Type"] = "multipart/form-data; boundary=" + boundary
    try:
        with urllib.request.urlopen(urllib.request.Request(base + path, data=body, headers=headers), timeout=30) as response:
            raw = response.read()
            return json.loads(raw) if "json" in response.headers.get("Content-Type", "") else raw.decode("utf-8")
    except urllib.error.HTTPError as error:
        error.msg += ": " + error.read(65536).decode("utf-8", errors="replace")
        raise


def wait_for(check, timeout=120):
    end = time.perf_counter() + timeout
    while time.perf_counter() < end:
        try:
            result = check()
            if result:
                return result
        except (OSError, urllib.error.URLError):
            pass
        time.sleep(.1)
    raise RuntimeError("Release check timed out")


def child_environment(user, port, *, local=None):
    local = local or user.with_name(user.name + "-local")
    env = os.environ.copy()
    for name in list(env):
        if name.startswith(("CONDA", "PYTHON")) or name in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "SSL_CERT_FILE"):
            env.pop(name, None)
    env.update(CRATOR_USER_DATA=str(user), CRATOR_AGENT_PORT=str(port), CRATOR_NO_BROWSER="1",
               CRATOR_LOCAL_DATA=str(local), MPLCONFIGDIR=str(local / "cache/matplotlib"),
               PATH=os.environ["SystemRoot"] + "/System32;" + os.environ["SystemRoot"])
    return env


def install_archive(archive, target):
    with zipfile.ZipFile(archive) as package:
        names = package.namelist()
        if any(Path(name).is_absolute() or ".." in Path(name).parts for name in names):
            raise ValueError("Unsafe archive member")
        roots = {name.split("/")[0] for name in names}
        if roots != {"CRATOR.exe", "versions", "update-manifest.json"}:
            raise ValueError("Unexpected v2 archive roots")
        package.extractall(target)
    manifest = json.loads((target / "update-manifest.json").read_text())
    reference = manifest["payloadRoot"]
    if not re.fullmatch(r"versions/[0-9]+\.[0-9]+\.[0-9]+-[A-Za-z0-9._-]+", reference):
        raise ValueError("Unsafe payload reference")
    (target / "current.json").write_text(json.dumps({"active": reference, "previous": reference}) + "\n")
    return manifest


@contextmanager
def running(install, user, port, evidence):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", port))
    base = f"http://127.0.0.1:{port}"
    evidence.mkdir(parents=True, exist_ok=True)
    start = time.perf_counter()
    with (evidence / "agent.log").open("wb") as log:
        process = subprocess.Popen([str(install / "CRATOR.exe")], cwd=install, env=child_environment(user, port),
                                   stdout=log, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            first = wait_for(lambda: request(base, "/health"))
            health_seconds = time.perf_counter() - start
            def integrity_ready():
                health = request(base, "/health")
                return health if health.get("integrity") != "pending" else None
            health = wait_for(integrity_ready)
            yield base, health, {"healthSeconds": health_seconds, "integritySeconds": time.perf_counter() - start,
                                "initialIntegrity": first.get("integrity")}
        finally:
            try:
                request(base, "/shutdown", {})
            except OSError:
                pass
            # The launcher exits after spawning. Only kill descendants belonging to this install.
            script = (
                "$root = '" + str(install).replace("'", "''") + "'; "
                "Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and "
                "$_.ExecutablePath.StartsWith($root + '\\', [StringComparison]::OrdinalIgnoreCase) } | "
                "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
            )
            time.sleep(1)
            subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True,
                           creationflags=subprocess.CREATE_NO_WINDOW, stdout=subprocess.DEVNULL)
            process.wait(timeout=15)


def self_tests(install, manifest, user, evidence):
    results = {}
    payload = install / manifest["payloadRoot"]
    for kind, name in (("agent", "CRATOR.exe"), ("runner", "CRATORRunner.exe")):
        report = evidence / f"selftest-{kind}.json"
        with (evidence / f"selftest-{kind}.log").open("wb") as log:
            result = subprocess.run([str(payload / name), "--self-test", str(report)], cwd=install,
                                    env=child_environment(user, 18796), stdout=log, stderr=subprocess.STDOUT,
                                    creationflags=subprocess.CREATE_NO_WINDOW, timeout=180)
        if not report.exists():
            raise RuntimeError(f"{kind} self-test wrote no report: exit {result.returncode}")
        data = json.loads(report.read_text())
        if result.returncode or not data["ok"]:
            raise RuntimeError(f"{kind} self-test failed: {[item for item in data['checks'] if not item['ok']]}")
        results[kind] = {"exit": result.returncode, "checks": len(data["checks"])}
    return results


def ui_routes(base, health, manifest):
    assert health["status"] == "ok" and health["appId"] == "crator-omr", health
    assert health["version"] == manifest["version"] and health["build"] == manifest["buildId"], health
    # "disabled": the in-house edition is built without licensing, which also leaves out the tamper check.
    assert health["integrity"] in ("ok", "disabled"), health
    html = request(base, "/")
    assets = re.findall(r'(?:src|href)="\./(assets/[^" ]+\.(?:js|css))"', html)
    assert any(name.endswith(".js") for name in assets) and any(name.endswith(".css") for name in assets)
    for name in assets:
        assert request(base, "/" + name)
    routes = request(base, "/openapi.json")["paths"]
    required = ["/updater/status", "/updater/check", "/updater/install", "/shutdown", "/api/licence/activate",
                "/session", "/api/eval/run"]
    assert all(route in routes for route in required)
    assert isinstance(request(base, "/api/templates")["templates"], list)
    assert isinstance(request(base, "/api/runs")["runs"], list)
    assert request(base, "/api/licence")["state"]
    return {"ui": 200, "assets": len(assets), "routes": required,
            "getRoutes": {"/api/templates": 200, "/api/runs": 200, "/api/licence": 200},
            "updater": request(base, "/updater/status")}


def batch(base, scans, output, *, template="olympiad-50", workers=2, access=False):
    session = request(base, "/session", {})["sessionId"]
    request(base, f"/session/{session}/run", form={
        "templateId": template, "inputDirPath": str(scans), "outputDirPath": str(output),
        "numThreads": workers, "outputFormats": "csv,xlsx,accdb" if access else "csv,xlsx",
    })
    def finished():
        status = request(base, f"/session/{session}/status")
        return status if status.get("state") in ("done", "error", "stopped") else None
    status = wait_for(finished, 300)
    assert status["state"] == "done", status
    return status


LOCAL_BOX = {"id": "hw_release_check", "kind": "handwriting", "name": "Name", "engine": "local", "charset": "name",
             "rect": [100, 300, 400, 60]}


def large_runs(base, workspace, *, sheets=4):
    """ADR-056 end to end through the agent's own command lines, as the owner's runs go (review F7): a bundle batch read
    with its handwriting offline, so the agent hands the readers a sheet list (--sheetList) and runs its finish as a
    process of its own with the reader's stage (--finish --handwritingFrom --waitForFiles); the batch's list built on
    its first open in Results (the index); Save result files as a files job (--finish); and a files job after the
    Intelligence switch that waits for another writer of the files (--waitForFiles, the files lock held here). Raises
    with what did not work; returns what was checked."""
    import sys
    import urllib.parse

    sys.path.insert(0, str(ROOT))
    from src.generic import batch_lock  # standard library only: holds the files lock as another writer would

    # A copy of olympiad-50 with one box read offline: the run gets a handwriting reader and its stage.
    template_id = request(base, "/api/templates/olympiad-50/duplicate", {"name": "Release check"})["template"]["id"]
    document = request(base, f"/api/templates/{template_id}")["document"]
    document["crator"]["zones"] = [zone for zone in document["crator"]["zones"] if zone["kind"] != "handwriting"] + [LOCAL_BOX]
    request(base, "/api/templates", {"document": document, "id": template_id})
    scans = Path(workspace) / "scans" / "MBDL001"
    scans.mkdir(parents=True)
    for index in range(sheets):
        shutil.copyfile(ROOT / "inputs" / f"Input_{index % 2 + 1}.jpeg", scans / f"MBDL001{index + 1:04d}.jpeg")
    output = Path(workspace) / "output"
    query = urllib.parse.urlencode({"input": str(scans.parent), "output": str(output)})
    plan = request(base, f"/api/batches/plan?{query}")
    assert plan["name"] == "M1" and not plan.get("problem"), plan
    session = request(base, "/session", {})["sessionId"]
    started = request(base, f"/session/{session}/run", form={
        "templateId": template_id, "inputDirPath": str(scans.parent), "outputDirPath": str(output), "numThreads": 2,
        "outputFormats": "csv,xlsx", "handwritingEngine": "local", "extractContactInfo": "true", "bundleLayout": "true",
        "batchName": "M1", "compressJpg": "false", "infoThreads": 2,
    })
    assert started.get("mode") == "combined", f"the run has no handwriting reader: {started}"

    def finished():
        status = request(base, f"/session/{session}/status")
        return status if status.get("state") in ("done", "error", "stopped") else None

    status = wait_for(finished, 600)
    assert status["state"] == "done" and not status.get("finishError"), status
    batch = output / "Batches" / "M1"
    record = batch / ".crator"
    state = json.loads((record / "finish.json").read_text(encoding="utf-8"))
    # The run's finish ran as its own process with the reader's stage, every step.
    assert state["state"] == "done" and state["steps"][0] == "handwriting" and state.get("handwritingKept") is True, state
    rows = [line for line in (record / "handwriting.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(rows) == sheets, f"the handwriting reader read {len(rows)} of the {sheets} sheets of the sheet list"
    csv_files = sorted((output / "CSV").glob("M1*.csv"))
    assert csv_files and sorted((output / "Excel").glob("M1*.xlsx")), "the run's finish wrote no result files"
    # Results: the batch's list prepared on its first open (the index), then its rows.
    opened = request(base, "/api/runs/open", {"dir": str(batch)})["dir"]
    listing = urllib.parse.urlencode({"dir": opened, "limit": 50})
    page = wait_for(lambda: (lambda answer: answer if "sheets" in answer else None)(request(base, f"/api/runs/sheets?{listing}")), 180)
    assert page["total"] == sheets and len(page["sheets"]) == sheets, page

    def job_end(job_id, seen=None):
        def check():
            job = request(base, f"/api/jobs/{job_id}")
            if seen is not None and job.get("message"):
                seen.append(job["message"])
            return job if job["state"] in ("done", "error", "cancelled") else None
        return wait_for(check, 600)

    # Save result files: a files job (the finish process again, without a stage).
    before = csv_files[-1].stat().st_mtime_ns
    job = request(base, "/api/runs/export", {"dir": opened, "formats": ["csv", "xlsx"], "background": True})["job"]
    saved = job_end(job["id"])
    assert saved["state"] == "done", saved
    assert sorted((output / "CSV").glob("M1*.csv"))[-1].stat().st_mtime_ns != before, "Save result files wrote no CSV"
    # The Intelligence switch while another writer holds the files: its files job waits (--waitForFiles), then writes.
    messages = []
    with batch_lock.hold(batch, batch_lock.FILES_AT):
        job = request(base, "/api/runs/intelligence", {"dir": opened, "on": False, "background": True})["job"]
        wait_for(lambda: request(base, f"/api/jobs/{job['id']}").get("message", "").startswith("Waiting:"), 120)
    switched = job_end(job["id"], messages)
    assert switched["state"] == "done", switched
    return {"batch": "M1", "sheets": sheets, "finishSteps": state["steps"], "handwritingRows": len(rows),
            "indexOnFirstOpen": page["total"], "filesJob": saved["state"], "waitedForAnotherWriter": switched["state"]}


@contextmanager
def source_agent(port, evidence):
    """The source equivalent of ``running`` (no build needed): ``python -m agent.run_server`` from this repository with
    its own user and local data and port; the same checks run against it."""
    import sys

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", port))
    base = f"http://127.0.0.1:{port}"
    evidence.mkdir(parents=True, exist_ok=True)
    user = Path(tempfile.mkdtemp(prefix="CRATOR-source-check-user-"))
    env = os.environ.copy()
    for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        env.pop(name, None)
    env.update(PYTHONPATH=str(ROOT), PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8", CRATOR_USER_DATA=str(user),
               CRATOR_LOCAL_DATA=str(user.with_name(user.name + "-local")), CRATOR_AGENT_PORT=str(port),
               CRATOR_NO_BROWSER="1", CRATOR_DISABLE_UPDATER="1", CRATOR_LOG_DIR=str(evidence / "logs"))
    work = Path(tempfile.mkdtemp(prefix="CRATOR-source-check-cwd-"))
    with (evidence / "agent.log").open("wb") as log:
        process = subprocess.Popen([sys.executable, "-m", "agent.run_server"], cwd=str(work), env=env, stdout=log,
                                   stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            wait_for(lambda: request(base, "/health"), 180)
            yield base
        finally:
            try:
                request(base, "/shutdown", {})
            except OSError:
                pass
            try:
                process.wait(timeout=60)
            except subprocess.TimeoutExpired:
                subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)


def check_omr_output(output, sheets=2, columns=67, answers=50, *, access=False):
    import csv

    csv_file = next(output.glob("*.csv"))
    with csv_file.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        rows = list(reader)
        header = reader.fieldnames
    assert len(rows) == sheets and len(header) == columns
    assert header[0] == "File" and header[-4:] == ["Status", "Review Notes", "Folder", "File Path"]
    for row in rows:
        assert row["Status"] == "OK", row
        assert sum(bool(value) for name, value in row.items() if re.fullmatch(r"F\d{3}", name)) == answers
        assert all(not row[name] for name in ("Parent_Name", "Mobile_No", "Email", "Whatsapp_Username"))
    xlsx = next(output.glob("*.xlsx"))
    assert xlsx.stat().st_size > 0
    if access:
        database = next(output.glob("*.mdb"))  # the Access file is a Jet 4 .mdb (Access 2002-2003) since 23 Nov 2026
        assert database.stat().st_size > 0
        with database.open("rb") as handle:
            head = handle.read(0x15)
        assert head[4:19] == b"Standard Jet DB" and head[0x14] == 1, head
    return {"rows": len(rows), "columns": len(header), "answersPerSheet": answers,
            "contactColumnsBlank": True, "xlsxBytes": xlsx.stat().st_size, "accessRequired": access}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path)
    # Review F7: a small bundle batch through the agent's own command lines (sheet list, finish with a handwriting
    # stage, a files job, the index on first open, a files job that waits for another writer); on by default.
    parser.add_argument("--no-large-runs", action="store_true", help="leave out the large-runs batch check")
    parser.add_argument("--source", action="store_true",
                        help="run the large-runs batch check against this repository's source agent instead of an archive")
    parser.add_argument("--version")
    parser.add_argument("--port", type=int, default=18796)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--input", type=Path)
    parser.add_argument("--licence-key")
    parser.add_argument("--template", default="olympiad-50")
    parser.add_argument("--sheets", type=int, default=2)
    parser.add_argument("--columns", type=int, default=67)
    parser.add_argument("--answers", type=int, default=50)
    parser.add_argument("--access", action="store_true")
    options = parser.parse_args()
    options.evidence.mkdir(parents=True, exist_ok=True)
    if options.source:
        # The same batch check on the source agent (no build): python tools/nuitka/smoke_release.py --source --evidence <dir>
        with tempfile.TemporaryDirectory(prefix="CRATOR-source-check-") as folder, source_agent(options.port, options.evidence) as base:
            result = {"largeRuns": large_runs(base, Path(folder) / "large-runs")}
        (options.evidence / "smoke.json").write_text(json.dumps(result, indent=2))
        print(json.dumps(result, indent=2))
        return
    if options.zip is None:
        parser.error("--zip is required (or --source)")
    # Keep application data outside disposable installs, including private user settings.
    user = Path(tempfile.mkdtemp(prefix="CRATOR-smoke-user-"))
    with tempfile.TemporaryDirectory(prefix="CRATOR-smoke-") as folder:
        install = Path(folder) / "install"
        manifest = install_archive(options.zip, install)
        if options.version:
            assert manifest["version"] == options.version
        result = {"selfTests": self_tests(install, manifest, user, options.evidence)}
        with running(install, user, options.port, options.evidence) as (base, health, timing):
            result.update(health=health, startup=timing, routes=ui_routes(base, health, manifest))
            if options.input and not options.licence_key:
                raise ValueError("OMR smoke requires a paid TEST key for the local Worker")
            if options.licence_key:  # a licensed edition is activated once; the in-house one needs no key
                request(base, "/api/licence/activate", {"key": options.licence_key, "terms": current_terms()})
            if not options.no_large_runs:
                # The compiled program processes a batch from start to finish through the agent's command lines (review F7).
                result["largeRuns"] = large_runs(base, Path(folder) / "large-runs")
            if options.input:
                output = options.evidence / "omr-output"
                result["batch"] = batch(base, options.input.resolve(), output, template=options.template, access=options.access)
                result["outputs"] = check_omr_output(output, options.sheets, options.columns, options.answers, access=options.access)
        (options.evidence / "smoke.json").write_text(json.dumps(result, indent=2))
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
