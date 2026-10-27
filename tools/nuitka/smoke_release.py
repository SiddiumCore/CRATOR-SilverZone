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
        assert next(output.glob("*.accdb")).stat().st_size > 0
    return {"rows": len(rows), "columns": len(header), "answersPerSheet": answers,
            "contactColumnsBlank": True, "xlsxBytes": xlsx.stat().st_size, "accessRequired": access}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path, required=True)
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
            if options.input:
                if not options.licence_key:
                    raise ValueError("OMR smoke requires a paid TEST key for the local Worker")
                request(base, "/api/licence/activate", {"key": options.licence_key, "terms": current_terms()})
                output = options.evidence / "omr-output"
                result["batch"] = batch(base, options.input.resolve(), output, template=options.template, access=options.access)
                result["outputs"] = check_omr_output(output, options.sheets, options.columns, options.answers, access=options.access)
        (options.evidence / "smoke.json").write_text(json.dumps(result, indent=2))
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
