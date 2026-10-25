"""OMR CRATOR macOS release gates, run against a built app (the Mac counterpart of tools/nuitka/release_gates.py).

    macos/release/gates/run_gates.sh --app "macos/dist/<build>/OMR CRATOR.app" --mode all

Modes: static, hardening, selftests, startup, licensing, samples, speed, tamper, readonly, lifecycle,
keychain, updates, launcher, ui, all. Licensing, samples, speed, tamper, updates and ui need a TEST build
(TEST keys) and the local TEST licence server (macos/release/gates/test_licence_server.sh start); ui also
needs Playwright's WebKit and Chromium (`python -m playwright install webkit chromium` in crator_mac_test).

Isolation: every app process gets its own CRATOR_USER_DATA folder and loopback port, never opens a browser,
and gets GEMINI_API_KEY=TEST-not-a-key so the owner's Keychain item is never read (macOS would ask for it).
The licence store's `security` command is the test stand-in (macos/tests/fake_bin) except in the `keychain`
mode, which uses the real login Keychain and deletes what it created. Evidence goes to --evidence.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import http.server
import json
import os
import plistlib
import re
import shutil
import signal
import socket
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from pathlib import Path

MACOS = Path(__file__).resolve().parents[2]
ROOT = MACOS.parent
sys.path.insert(0, str(ROOT))

from tools.nuitka.smoke_release import check_omr_output, request, ui_routes, wait_for  # noqa: E402

FAKE_BIN = MACOS / "tests" / "fake_bin"
TEST_PYTHON = Path(os.environ.get("CRATOR_TEST_PYTHON", "/opt/miniconda3/envs/crator_mac_test/bin/python"))
LICENCE_SERVER = "http://127.0.0.1:18791"
FEED_PORT = 18790


def _legal_version(name: str) -> str:
    front = (ROOT / "legal" / f"{name}.md").read_text(encoding="utf-8").split("---", 2)[1]
    return dict(line.split(": ", 1) for line in front.strip().splitlines() if ": " in line)["version"]


# The agreement the app shows (legal/terms.md and privacy.md front matter), accepted for TEST School.
TERMS = {"version": _legal_version("terms"), "privacyVersion": _legal_version("privacy"), "institution": "TEST School"}


# --------------------------------------------------------------------------- basics

def json_file(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def port_free(port: int) -> bool:
    with socket.socket() as sock:
        return sock.connect_ex(("127.0.0.1", port)) != 0


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


class App:
    def __init__(self, app: Path):
        self.app = Path(app).resolve()
        self.payload = self.app / "Contents/MacOS/payload"
        self.agent = self.payload / "CRATOR"
        self.runner = self.payload / "CRATORRunner"
        with (self.app / "Contents/Info.plist").open("rb") as handle:
            self.info = plistlib.load(handle)
        self.version = self.info["CFBundleShortVersionString"]
        self.build = self.info["CRATORBuildID"]
        self.test = (self.payload / "CRATOR_Files/TEST_BUILD_NEVER_PUBLISH.txt").is_file()

    def manifest(self):
        return {"version": self.version, "buildId": self.build}


def child_environment(user: Path, port: int, *, real_keychain=False, home: Path | None = None) -> dict:
    env = {key: value for key, value in os.environ.items()
           if not key.startswith(("CONDA", "PYTHON", "CRATOR_", "MPL", "SSL_CERT", "GEMINI", "GOOGLE_API"))}
    path = "/usr/bin:/bin:/usr/sbin:/sbin"
    env.update(
        PATH=path if real_keychain else f"{FAKE_BIN}:{path}",
        CRATOR_USER_DATA=str(user), CRATOR_AGENT_PORT=str(port), CRATOR_NO_BROWSER="1",
        GEMINI_API_KEY="TEST-not-a-key",
    )
    if not real_keychain:
        env["CRATOR_TEST_KEYCHAIN_DIR"] = str(user.parent / (user.name + "-keychain_TEST"))
    if home is not None:
        env["HOME"] = str(home)
    return env


@contextmanager
def running(app: App, user: Path, evidence: Path, *, real_keychain=False, home=None, executable=None):
    """Start the agent, wait for health (and the background integrity check), stop it, prove the port is free."""
    port = free_port()
    evidence.mkdir(parents=True, exist_ok=True)
    env = child_environment(user, port, real_keychain=real_keychain, home=home)
    started = time.perf_counter()
    log = (evidence / "agent.log").open("ab")
    process = subprocess.Popen([str(executable or app.agent)], cwd=str(app.payload), env=env,
                               stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    try:
        health = wait_for(lambda: request(base, "/health"), 60)
        health_seconds = time.perf_counter() - started
        health = wait_for(lambda: (lambda h: h if h.get("integrity") != "pending" else None)(request(base, "/health")), 120)
        timing = {"healthSeconds": round(health_seconds, 3), "integritySeconds": round(time.perf_counter() - started, 3)}
        licence_ready(base)
        yield base, health, timing, process
    finally:
        try:
            request(base, "/shutdown", {})
        except Exception:
            pass
        try:
            process.wait(timeout=30)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        log.close()
        wait_for(lambda: port_free(port), 30)


def licence_ready(base, timeout=60):
    """The licence status once the app has read it. Until then /api/licence says "checking" (the UI waits too):
    a Mac reads its fingerprint with ioreg and two diskutil calls (F2), which can end just after the integrity
    check that `running` waits for."""
    return wait_for(lambda: (lambda status: status if status["state"] != "checking" else None)(
        request(base, "/api/licence")), timeout)


def batch(base, scans, output, *, template="olympiad-50", workers=4, formats="csv,xlsx", handwriting="off",
          timeout=900):
    session = request(base, "/session", {})["sessionId"]
    request(base, f"/session/{session}/run", form={
        "templateId": template, "inputDirPath": str(scans), "outputDirPath": str(output),
        "numThreads": workers, "outputFormats": formats, "handwritingEngine": handwriting,
    })

    def finished():
        status = request(base, f"/session/{session}/status")
        return status if status.get("state") in ("done", "error", "stopped") else None

    status = wait_for(finished, timeout)
    assert status["state"] == "done", status
    return status


def admin(path, body=None, *, method=None):
    headers = {"Host": "admin.test", "X-Dev-Admin": "owner@test.invalid", "Content-Type": "application/json"}
    data = json.dumps(body).encode() if body is not None else None
    with urllib.request.urlopen(urllib.request.Request(LICENCE_SERVER + path, data=data, headers=headers,
                                                       method=method), timeout=30) as response:
        return json.load(response)


def new_key(kind):
    return admin("/admin/api/keys", {"type": kind, "count": 1, "seats": 5, "customer": {"school": "TEST School"},
                                    "updatesUntil": int(time.time()) + 366 * 86400})["keys"][0]


def activate(base, key):
    status = request(base, "/api/licence/activate", {"key": key["key"], "terms": {**TERMS, "acceptedAt": int(time.time())}})
    assert status["state"] in ("licensed", "demo"), status
    return status


def output_values(output: Path, *, ignore_timing=True):
    from openpyxl import load_workbook

    sheets = [json.loads(line) for line in (output / ".crator/sheets.jsonl").read_text(encoding="utf-8").splitlines()]
    values = {"sheets": sheets, "csv": {}, "xlsx": {}}
    for path in output.glob("*.csv"):
        with path.open(encoding="utf-8-sig", newline="") as stream:
            values["csv"][path.name] = list(csv.reader(stream))
    for path in output.glob("*.xlsx"):
        book = load_workbook(path)
        try:
            values["xlsx"][path.name] = {sheet.title: [list(row) for row in sheet.values] for sheet in book}
        finally:
            book.close()
        if ignore_timing:
            for row in values["xlsx"][path.name].get("Run info", []):
                if row and row[0] in ("Started", "Processing speed (sheets/min)"):
                    row[1] = "<timing ignored>"
    return values


def run_runner(command, scans, template, output, env, log: Path, *, config=None, workers=4, skip_export=False):
    args = [*map(str, command), "-i", str(scans), "-o", str(output), "--template", str(template),
            "--numThreads", str(workers), "--formats", "csv,xlsx"]
    if config:
        args += ["--resourceConfig", str(config)]
    if skip_export:
        args.append("--skipExport")
    started = time.perf_counter()
    with log.open("wb") as handle:
        result = subprocess.run(args, cwd=ROOT, env=env, stdout=handle, stderr=subprocess.STDOUT, timeout=1800)
    seconds = time.perf_counter() - started
    if result.returncode:
        raise RuntimeError(f"{log.name}: runner exited {result.returncode}")
    summary = json.loads((output / ".crator/run.json").read_text(encoding="utf-8"))
    return {"seconds": round(seconds, 3), "readingSeconds": summary["seconds"], "rate": summary["sheetsPerMinute"],
            "workers": summary["workers"], "sheets": summary["counts"]["total"]}


def source_env(user: Path):
    env = {key: value for key, value in os.environ.items() if not key.startswith(("CRATOR_", "GEMINI", "GOOGLE_API"))}
    env.update(CRATOR_USER_DATA=str(user), CRATOR_LICENSING="off", PYTHONNOUSERSITE="1", GEMINI_API_KEY="TEST-not-a-key",
               PATH=f"{FAKE_BIN}:{TEST_PYTHON.parent}:/usr/bin:/bin:/usr/sbin:/sbin",
               CRATOR_TEST_KEYCHAIN_DIR=str(user.parent / (user.name + "-keychain_TEST")))
    return env


def crator_processes(marker: str) -> list[str]:
    """CRATOR processes whose command line mentions this gate's private folder."""
    out = subprocess.run(["/bin/ps", "-axo", "pid=,command="], capture_output=True, text=True).stdout
    return [line.strip() for line in out.splitlines() if marker in line and ("CRATOR" in line) and "ps -axo" not in line]


# --------------------------------------------------------------------------- gates

def gate_static(app: App, evidence: Path):
    from src.licensing.integrity import verify_payload

    result = subprocess.run(["/usr/bin/codesign", "--verify", "--deep", "--strict", "--verbose=2", str(app.app)],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr[-2000:]
    signature = subprocess.run(["/usr/bin/codesign", "-dv", str(app.app)], capture_output=True, text=True).stderr
    info = app.info
    assert info["CFBundleName"] == info["CFBundleDisplayName"] == "OMR CRATOR", info
    assert info["CFBundleIdentifier"] == "org.crator.omr" and info["CFBundleExecutable"] == "OMR CRATOR"
    mach, foreign, archs = [], [], set()
    allowed = ("@rpath/", "@loader_path/", "@executable_path/", "/usr/lib/", "/System/Library/")
    for path in app.app.rglob("*"):
        if not path.is_file() or path.is_symlink():
            continue
        with path.open("rb") as handle:
            if handle.read(4) not in (b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe"):
                continue
        mach.append(path)
        archs.add(subprocess.run(["/usr/bin/lipo", "-archs", str(path)], capture_output=True, text=True).stdout.strip())
        command, name = "", None
        for line in subprocess.run(["/usr/bin/otool", "-l", str(path)], capture_output=True, text=True).stdout.splitlines():
            line = line.strip()
            if line.startswith("cmd "):
                command = line.split()[1]
            elif line.startswith("name ") and command in ("LC_LOAD_DYLIB", "LC_LOAD_WEAK_DYLIB", "LC_REEXPORT_DYLIB",
                                                           "LC_LOAD_UPWARD_DYLIB", "LC_LAZY_LOAD_DYLIB"):
                name = line.split()[1]  # what this file loads (its own LC_ID_DYLIB name is not a dependency)
                if not name.startswith(allowed):
                    foreign.append(f"{path.relative_to(app.app)} -> {name}")
    assert archs == {"arm64"}, archs
    assert not foreign, foreign[:20]
    if app.test:
        os.environ["CRATOR_RELEASE_TEST_KEYS"] = "1"
    integrity = verify_payload(app.payload, version=app.version, build=app.build)
    assert integrity.ok, integrity
    sys.path.insert(0, str(MACOS / "release"))
    from macos.release.build_release_mac import check_payload

    check_payload(app.payload)
    files = [p for p in app.app.rglob("*") if p.is_file()]
    report = {"codesign": "valid", "signature": [l for l in signature.splitlines() if l.startswith(("Signature", "TeamIdentifier", "Format", "Identifier"))],
              "machO": len(mach), "architectures": sorted(archs), "externalDependencies": 0,
              "integrity": integrity.reason, "files": len(files), "bytes": sum(p.stat().st_size for p in files),
              "minimumMacOS": info["LSMinimumSystemVersion"], "version": app.version, "build": app.build,
              "testBuild": app.test}
    json_file(evidence / "static.json", report)
    return report


def gate_hardening(app: App, evidence: Path, work: Path):
    """Hardened runtime on every executable, and a real code-injection attempt that must fail."""
    flags = {}
    for path in (app.app / "Contents/MacOS/OMR CRATOR", app.agent, app.runner, app.payload / "CRATOR_Files/access/runtime/bin/java"):
        detail = subprocess.run(["/usr/bin/codesign", "-dv", str(path)], capture_output=True, text=True).stderr
        match = re.search(r"flags=0x[0-9a-f]+\(([^)]*)\)", detail)
        flags[path.name] = match.group(1) if match else ""
        assert "runtime" in flags[path.name].split(","), (path, detail[-400:])
    marker = work / "injected_TEST.txt"
    source = work / "inject_TEST.c"
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_text('#include <stdio.h>\n__attribute__((constructor)) static void hit(void) {'
                      f' FILE *f = fopen("{marker}", "w"); if (f) {{ fputs("ran", f); fclose(f); }} }}\n')
    library = work / "inject_TEST.dylib"
    subprocess.run(["/usr/bin/clang", "-dynamiclib", "-o", str(library), str(source)], check=True)
    subprocess.run(["/usr/bin/codesign", "--force", "--sign", "-", str(library)], check=True, capture_output=True)
    env = child_environment(work / "hardening-user", free_port())
    env.update(DYLD_INSERT_LIBRARIES=str(library), DYLD_LIBRARY_PATH=str(work))
    for executable in (app.agent, app.runner):
        subprocess.run([str(executable), "--self-test", str(work / "hardening-selftest.json")], cwd=str(app.payload),
                       env=env, capture_output=True, timeout=600)
        assert not marker.exists(), f"code was injected into {executable.name}"
    report = {"flags": flags, "dyldInsertLibraries": "refused", "dyldLibraryPath": "ignored"}
    json_file(evidence / "hardening.json", report)
    return report


def gate_selftests(app: App, evidence: Path, work: Path):
    user = work / "selftest-user"
    env = child_environment(user, free_port())
    results = {}
    for name, command in (("agent", [app.agent, "--self-test"]), ("runner", [app.runner, "--self-test"]),
                          ("mac", [app.agent, "--mac-self-test", "--network", "--keychain"])):
        report = evidence / f"selftest-{name}.json"
        started = time.perf_counter()
        completed = subprocess.run([*map(str, command[:2]), str(report), *command[2:]], cwd=str(app.payload), env=env,
                                   capture_output=True, text=True, timeout=600)
        data = json.loads(report.read_text(encoding="utf-8"))
        failed = [c for c in data["checks"] if not c["ok"]]
        results[name] = {"exit": completed.returncode, "checks": len(data["checks"]), "failed": failed,
                         "seconds": round(time.perf_counter() - started, 1)}
        assert completed.returncode == 0 and not failed, (name, failed, completed.stderr[-1500:])
    json_file(evidence / "selftests.json", results)
    return results


def gate_startup(app: App, evidence: Path, work: Path):
    trials = []
    for index in range(5):
        with running(app, work / "startup-user", evidence / f"startup-{index}") as (base, health, timing, _):
            routes = ui_routes(base, health, app.manifest())
            trials.append(timing)
    report = {"trials": trials, "healthMedianSeconds": statistics.median(t["healthSeconds"] for t in trials),
              "integrityMedianSeconds": statistics.median(t["integritySeconds"] for t in trials), "routes": routes}
    json_file(evidence / "startup.json", report)
    return report


def gate_licensing(app: App, evidence: Path, work: Path):
    assert app.test, "licensing needs a TEST build"
    paid = new_key("paid")
    json_file(work / "paid-key_TEST.json", paid)
    user = work / "paid-user"
    report = {}
    with running(app, user, evidence / "paid") as (base, health, timing, _):
        status = activate(base, paid)
        assert status["state"] == "licensed", status
        output = work / "paid-inputs" / "run"
        batch(base, ROOT / "inputs", output, workers=2, formats="csv,xlsx,accdb")
        report["paid"] = {"state": status["state"], "output": check_omr_output(output, access=True)}
    with running(app, user, evidence / "paid-restart") as (base, health, timing, _):
        assert request(base, "/api/licence")["state"] == "licensed", "licence lost after restart"
        report["paidAfterRestart"] = "licensed"
    demo_user = work / "demo-user"
    with running(app, demo_user, evidence / "demo") as (base, health, timing, _):
        contact = {"name": "TEST Teacher", "phone": "+91 99999 99999", "email": "teacher@school.test"}
        try:
            status = request(base, "/api/licence/demo/start", {"terms": {**TERMS, "acceptedAt": int(time.time())},
                                                              "contact": contact})
        except urllib.error.HTTPError as error:
            raise AssertionError(f"demo start failed: {error.code} {error.msg}")
        assert status["state"] == "demo", status
        output = work / "demo" / "run"
        batch(base, ROOT / "inputs", output, workers=2)
        wait_for(lambda: (output / ".crator/seal.json").exists(), 120)
        config = {"version": 1, "name": "TEST evaluation", "questions": [f"F{i:03}" for i in range(1, 51)],
                  "setColumn": None, "defaultSet": "A", "sets": {"A": {"answers": {f"F{i:03}": "C" for i in range(1, 51)}}}}
        request(base, "/api/eval/run", {"dir": str(output), "config": config, "formats": ["csv", "xlsx"], "report": True,
                                        "studentReports": True, "checkedSheets": True, "checkedSheetsWidth": 1000})
        wait_for(lambda: (output / ".crator/evaluation_summary.json").exists(), 300)
        summary = json.loads((output / ".crator/evaluation_summary.json").read_text())
        assert summary["summary"]["counts"]["evaluated"] == 2, summary.get("warnings")
        from openpyxl import load_workbook
        import pypdfium2 as pdfium

        marks = {}
        for path in [output / "run.xlsx", Path(summary["paths"]["xlsx"])]:
            book = load_workbook(path)
            marks[path.name] = all("CRATOR demo" in (sheet.oddHeader.right.text or "") for sheet in book)
            book.close()
            assert marks[path.name], path
        for kind in ("pdf", "studentPdf"):
            with pdfium.PdfDocument(summary["paths"][kind]) as pdf:
                marks[kind] = all("CRATOR DEMO" in page.get_textpage().get_text_range() for page in pdf)
            assert marks[kind], kind
        checked = list(Path(summary["paths"].get("checkedSheets") or output).rglob("*.jpg"))
        result = subprocess.run([str(app.runner), "-i", str(ROOT / "inputs"), "-o", str(work / "demo-without-ticket")],
                                env=child_environment(demo_user, free_port()), capture_output=True, timeout=120)
        assert result.returncode == 24, (result.returncode, result.stderr[-800:])
        report["demo"] = {"state": "demo", "seal": True, "evaluated": 2, "marks": marks, "checkedSheets": len(checked),
                          "runnerWithoutTicketExit": result.returncode}
    json_file(evidence / "licensing.json", report)
    return report


def sample_sets(extra_scans: Path | None):
    found = [("inputs", ROOT / "inputs", ROOT / "templates/library/olympiad-50/template.json", ROOT / "templates/config.json")]
    for template in sorted((ROOT / "samples").rglob("template.json")):
        folder = template.parent
        if not any(path.suffix.lower() in (".png", ".jpg", ".jpeg", ".pdf") for path in folder.rglob("*")):
            continue
        config = folder / "config.json" if (folder / "config.json").exists() else folder.parent / "config.json"
        found.append((folder.relative_to(ROOT / "samples").as_posix(), folder, template, config if config.exists() else None))
    if extra_scans:
        for folder in sorted(p for p in extra_scans.iterdir() if p.is_dir()):
            found.append((f"owner/{folder.name}", folder, ROOT / "templates/library/olympiad-50/template.json",
                          ROOT / "templates/config.json"))
    return found


def gate_samples(app: App, evidence: Path, work: Path, extra_scans: Path | None):
    """Built runner and source runner give identical records, CSV and Excel on every sample set."""
    assert app.test, "samples needs a TEST build (paid TEST licence)"
    user = work / "samples-user"
    with running(app, user, evidence / "samples-licence") as (base, *_):
        activate(base, new_key("paid"))
    results = []
    for index, (name, scans, template, config) in enumerate(sample_sets(extra_scans)):
        outputs, timings = {}, {}
        for engine, command, env in (("built", [app.runner], child_environment(user, free_port())),
                                     ("source", [TEST_PYTHON, ROOT / "main.py"], source_env(work / "source-user"))):
            output = work / "samples" / str(index) / "run"  # one real path: the workbook records it
            timings[engine] = run_runner(command, scans, template, output, env, evidence / f"sample-{index}-{engine}.log",
                                         config=config)
            outputs[engine] = output_values(output)
            retained = output.parent / engine
            output.rename(retained)
        identical = outputs["built"] == outputs["source"]
        item = {"sample": name, "sheets": timings["built"]["sheets"], "identical": identical, "timings": timings}
        results.append(item)
        if not identical:
            json_file(evidence / f"sample-difference-{index}.json", outputs)
        json_file(evidence / "samples.json", results)
        print(f"sample {name}: {item['sheets']} sheets, {'identical' if identical else 'DIFFERENT'}", flush=True)
    assert all(item["identical"] for item in results), "built and source results differ"
    return results


def gate_speed(app: App, evidence: Path, work: Path, extra_scans: Path | None):
    assert app.test, "speed needs a TEST build (paid TEST licence)"
    user = work / "speed-user"
    with running(app, user, evidence / "speed-licence") as (base, *_):
        activate(base, new_key("paid"))
    report = {}
    family = ROOT / "samples/community/UPSC-mock"
    scans = work / "benchmark"
    scans.mkdir(parents=True, exist_ok=True)
    for index in range(300):
        shutil.copyfile(family / "scan-angles/angle-1.jpg", scans / f"sheet_{index:03d}.jpg")
    olympiad = work / "olympiad-1200"
    olympiad.mkdir(parents=True, exist_ok=True)
    for index in range(1200):
        source = ROOT / "inputs" / ("Input_1.jpeg" if index % 2 == 0 else "Input_2.jpeg")
        shutil.copyfile(source, olympiad / f"sheet_{index:04d}.jpeg")
    # The worker count the app recommends on this Mac (Process screen "Balanced").
    from agent.cpu_budget import calculate_cpu_budget

    budget = calculate_cpu_budget(gemini_enabled=False, jpg_enabled=False).as_dict()
    workers = budget["recommended_omr_threads"]
    sets = [("benchmark-300", scans, family / "template.json"),
            ("olympiad-1200", olympiad, ROOT / "templates/library/olympiad-50/template.json")]
    for label, folder, template in sets:
        trials = {"built": [], "source": []}
        commands = {"built": ([app.runner], child_environment(user, free_port())),
                    "source": ([TEST_PYTHON, ROOT / "main.py"], source_env(work / "source-user"))}
        for index in range(4):
            for engine in (("source", "built") if index % 2 == 0 else ("built", "source")):
                command, env = commands[engine]
                timing = run_runner(command, folder, template, work / "bench" / label / engine / str(index), env,
                                    evidence / f"speed-{label}-{engine}-{index}.log", config=ROOT / "templates/config.json",
                                    workers=workers, skip_export=True)
                if index:
                    trials[engine].append(timing)
                print(f"speed {label} {engine} {index}: {timing['seconds']:.2f} s, {timing['rate']:.0f}/min", flush=True)
        medians = {k: statistics.median(t["seconds"] for t in v) for k, v in trials.items()}
        rates = {k: statistics.median(t["rate"] for t in v) for k, v in trials.items()}
        report[label] = {"sheets": trials["built"][0]["sheets"], "workers": workers, "trials": trials,
                         "medianSeconds": medians, "medianSheetsPerMinute": rates,
                         "changePercent": round((medians["built"] / medians["source"] - 1) * 100, 2)}
    json_file(evidence / "speed.json", report)
    return report


def gate_tamper(app: App, evidence: Path, work: Path):
    """A changed payload file makes the app read-only; restoring the exact bytes makes it whole again."""
    copy = work / "tamper" / app.app.name
    copy.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["/usr/bin/ditto", str(app.app), str(copy)], check=True)
    tampered = App(copy)
    target = tampered.payload / "CRATOR_Files/templates/library/olympiad-50/template.json"
    original = target.read_bytes()
    user = work / "tamper-user"
    try:
        target.write_bytes(original + b" ")
        with running(tampered, user, evidence / "tampered") as (base, health, timing, _):
            status = request(base, "/api/licence")
            assert health["integrity"] == "tampered", health
            assert status["state"] == "readonly" and status.get("reason") == "tampered", status
    finally:
        target.write_bytes(original)
    with running(tampered, user, evidence / "restored") as (base, health, timing, _):
        assert health["integrity"] == "ok", health
    shutil.rmtree(copy.parent, ignore_errors=True)
    report = {"changed": str(target.relative_to(copy)), "tampered": True, "restored": True}
    json_file(evidence / "tamper.json", report)
    return report


def gate_readonly(app: App, evidence: Path, work: Path):
    """Run from a read-only disk image, as from a downloaded DMG or a locked Applications folder."""
    image = work / "readonly.dmg"
    mount = work / "readonly-mount"
    mount.mkdir(parents=True, exist_ok=True)
    subprocess.run(["/usr/bin/hdiutil", "create", "-quiet", "-srcfolder", str(app.app), "-format", "UDRO", "-ov",
                    str(image)], check=True)
    subprocess.run(["/usr/bin/hdiutil", "attach", "-quiet", "-nobrowse", "-readonly", "-mountpoint", str(mount),
                    str(image)], check=True)
    try:
        mounted = App(mount / app.app.name)
        with running(mounted, work / "readonly-user", evidence / "readonly") as (base, health, timing, _):
            assert health["integrity"] == "ok", health
            ui_routes(base, health, app.manifest())
            licence = request(base, "/api/licence")
        report = {"mounted": True, "integrity": "ok", "licenceState": licence["state"], "health": timing}
    finally:
        subprocess.run(["/usr/bin/hdiutil", "detach", "-quiet", str(mount)], check=False)
        image.unlink(missing_ok=True)
    json_file(evidence / "readonly.json", report)
    return report


def gate_lifecycle(app: App, evidence: Path, work: Path):
    """Stop mid-run and SIGTERM (the launcher's Quit) leave no CRATOR process behind; duplicates are refused."""
    assert app.test, "lifecycle needs a TEST build (paid TEST licence)"
    user = work / "life-user"
    scans = work / "life-scans"
    scans.mkdir(parents=True, exist_ok=True)
    for index in range(4000):  # about a minute of reading: Stop and Quit must end it long before that
        os.link(ROOT / "inputs/Input_1.jpeg", scans / f"sheet_{index:04d}.jpeg")
    report = {}
    with running(app, user, evidence / "life-stop") as (base, health, timing, process):
        activate(base, new_key("paid"))
        session = request(base, "/session", {})["sessionId"]
        request(base, f"/session/{session}/run", form={"templateId": "olympiad-50", "inputDirPath": str(scans),
                                                       "outputDirPath": str(work / "life-out"), "numThreads": 6,
                                                       "handwritingEngine": "off"})
        wait_for(lambda: (request(base, f"/session/{session}/status").get("progress") or {}).get("processed", 0) > 20, 120)
        duplicate = None
        try:
            request(base, f"/session/{session}/run", form={"templateId": "olympiad-50", "inputDirPath": str(scans),
                                                           "outputDirPath": str(work / "life-out-2")})
        except urllib.error.HTTPError as error:
            duplicate = error.code
        assert duplicate == 409, duplicate
        runners = [p for p in crator_processes(str(app.runner)) if "CRATORRunner" in p]  # incl. pool children
        assert runners, "no runner process seen during the batch"
        stopped = request(base, f"/session/{session}/stop", {})
        assert stopped["state"] == "stopped", stopped
        wait_for(lambda: not crator_processes(str(app.runner)), 30)
        report["stop"] = {"duplicateStart": 409, "runnersDuring": len(runners), "runnersAfter": 0}
        # Quit while reading: SIGTERM to the agent, as the native launcher sends.
        session = request(base, "/session", {})["sessionId"]
        request(base, f"/session/{session}/run", form={"templateId": "olympiad-50", "inputDirPath": str(scans),
                                                       "outputDirPath": str(work / "life-out-3"), "numThreads": 6,
                                                       "handwritingEngine": "off"})
        wait_for(lambda: (request(base, f"/session/{session}/status").get("progress") or {}).get("processed", 0) > 20, 120)
        running_now = crator_processes(str(app.runner))
        assert running_now, "no runner was reading when Quit was sent"
        quit_at = time.perf_counter()
        process.send_signal(signal.SIGTERM)
        process.wait(timeout=60)
        wait_for(lambda: not crator_processes(str(app.payload)), 30)  # agent, runner and every pool child
        seconds = time.perf_counter() - quit_at
        assert seconds < 15, f"Quit took {seconds:.1f} s to stop the batch"
        report["quit"] = {"agentExit": process.returncode, "runnersWhenQuit": len(running_now),
                          "secondsUntilNoProcess": round(seconds, 2), "processesAfter": 0}
    # A second agent on the same port refuses to start a second server.
    port = free_port()
    env = child_environment(user, port)
    first = subprocess.Popen([str(app.agent)], cwd=str(app.payload), env=env, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
    try:
        wait_for(lambda: request(f"http://127.0.0.1:{port}", "/health"), 60)
        second = subprocess.run([str(app.agent)], cwd=str(app.payload), env=env, capture_output=True, timeout=60)
        assert first.poll() is None, "the running agent was disturbed"
        report["duplicateLaunch"] = {"secondExit": second.returncode, "firstStillRunning": True}
    finally:
        request(f"http://127.0.0.1:{port}", "/shutdown", {})
        first.wait(timeout=30)
    json_file(evidence / "lifecycle.json", report)
    return report


def gate_keychain(app: App, evidence: Path, work: Path):
    """The licence key really goes to the login Keychain (via /usr/bin/security) and survives a restart."""
    assert app.test, "keychain needs a TEST build"
    count = lambda: subprocess.run(["/usr/bin/security", "dump-keychain"], capture_output=True, text=True).stdout.count(
        '"svce"<blob>="CRATOR/Licence"')
    before = count()
    user = work / "keychain-user"
    install = None
    try:
        key = new_key("paid")
        with running(app, user, evidence / "keychain", real_keychain=True) as (base, *_):
            activate(base, key)
        state = json.loads((user / "licence/state.json").read_text())
        install = state["installId"]
        assert state["licenceKey"].get("method") == "keychain", state["licenceKey"]
        for stored in (user / "licence").rglob("*"):
            if stored.is_file():
                assert key["key"] not in stored.read_text(encoding="utf-8", errors="ignore"), f"key in clear: {stored.name}"
        assert count() == before + 1
        with running(app, user, evidence / "keychain-restart", real_keychain=True) as (base, *_):
            assert request(base, "/api/licence")["state"] == "licensed"
    finally:
        if install:
            subprocess.run(["/usr/bin/security", "delete-generic-password", "-s", "CRATOR/Licence", "-a", install],
                           capture_output=True)
    assert count() == before, "the test licence item was not removed"
    report = {"stored": "login Keychain", "readBackAfterRestart": True, "removed": True}
    json_file(evidence / "keychain.json", report)
    return report


class _Feed(http.server.ThreadingHTTPServer):
    allow_reuse_address = True


def gate_updates(app: App, evidence: Path, work: Path):
    """Assisted Mac update from a signed TEST feed: verified download into Downloads, app bundle untouched."""
    assert app.test, "updates needs a TEST build (TEST feed and keys)"
    import base64

    from cryptography.hazmat.primitives.serialization import load_der_private_key

    from licensing.tools.sign_release import make_release
    from src.licensing.envelope import b64url

    # TEST builds read <TEST_RELEASES_BASE>/release.json, .sig and the asset beside them (agent/updater.py).
    feed = work / "feed/releases"
    feed.mkdir(parents=True, exist_ok=True)
    major, minor, patch = (int(part) for part in app.version.split("."))
    version = f"{major}.{minor}.{patch + 1}"
    payload = feed / f"CRATOR-{version}-mac-arm64.zip"
    import zipfile

    with zipfile.ZipFile(payload, "w") as archive:
        archive.writestr("README_TEST.txt", "TEST update archive for the OMR CRATOR update gate.\n")
    release = make_release("test-rel-a", version, time.strftime("%Y-%m-%d"), "paid", "TEST BUILD: NEVER PUBLISH",
                           {"mac-arm64": payload}, "2.0.0")
    raw = (json.dumps(release, indent=2) + "\n").encode()
    keys = json.loads((ROOT / "tests/fixtures/licensing/keys_TEST_release.json").read_text())
    private = load_der_private_key(base64.b64decode(keys["test-rel-a"]["private_pkcs8_b64"]), None)
    (feed / "release.json").write_bytes(raw)
    (feed / "release.json.sig").write_text(b64url(private.sign(raw)) + "\n")
    handler = lambda *a, **k: http.server.SimpleHTTPRequestHandler(*a, directory=str(feed.parent), **k)  # noqa: E731
    server = _Feed(("127.0.0.1", FEED_PORT), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    before = {p.relative_to(app.app).as_posix(): sha256(p) for p in app.app.rglob("*") if p.is_file()}
    home = work / "update-home"
    (home / "Downloads").mkdir(parents=True, exist_ok=True)
    try:
        user = work / "update-user"
        with running(app, user, evidence / "updates", home=home) as (base, *_):
            activate(base, new_key("paid"))
            checked = request(base, "/updater/check", {})
            assert checked["state"] == "available" and checked.get("latestVersion") == version, checked
            installed = request(base, "/updater/install", {})
            assert installed.get("requiresManualInstall") is True and installed["state"] == "downloaded", installed
            downloaded = Path(installed["downloadPath"])
            assert downloaded == home / "Downloads" / payload.name and sha256(downloaded) == sha256(payload)
    finally:
        server.shutdown()
    after = {p.relative_to(app.app).as_posix(): sha256(p) for p in app.app.rglob("*") if p.is_file()}
    assert before == after, "the running app bundle changed"
    report = {"offered": version, "downloaded": str(downloaded.relative_to(home)), "verified": True,
              "archiveOpened": installed.get("archiveOpened"), "bundleUnchanged": True}
    json_file(evidence / "updates.json", report)
    return report


def gate_launcher(app: App, evidence: Path, work: Path):
    """Open the real app through LaunchServices (Dock), then Quit it: the agent and launcher both end."""
    port = free_port()
    user = work / "launcher-user"
    # Opened through LaunchServices, the app is its own "responsible process" for macOS privacy: running the
    # Keychain stand-in from the checkout (in ~/Documents) makes macOS ask the owner for Documents access, on
    # screen, and the stand-in waits for the answer. A private copy outside the protected folders asks nothing.
    fake_bin = work / "launcher-bin"
    fake_bin.mkdir(parents=True, exist_ok=True)
    shutil.copy2(FAKE_BIN / "security", fake_bin / "security")
    env_args = []
    for key, value in child_environment(user, port).items():
        if key == "PATH":
            value = value.replace(str(FAKE_BIN), str(fake_bin), 1)
        if key.startswith("CRATOR_") or key in ("GEMINI_API_KEY", "PATH"):
            env_args += ["--env", f"{key}={value}"]
    subprocess.run(["/usr/bin/open", "-g", "-n", *env_args, str(app.app)], check=True)
    base = f"http://127.0.0.1:{port}"
    report = {}
    try:
        health = wait_for(lambda: request(base, "/health"), 90)
        licence_ready(base, 90)
        launcher = [p for p in crator_processes(str(app.app)) if "OMR CRATOR" in p and "payload" not in p]
        assert launcher, "the native launcher is not running"
        if app.test:
            # Opened in the background (open -g): App Nap must not slow the batch (macOS counterpart of the
            # Windows background-throttling fix). Compare with the direct runner rate of the speed gate.
            activate(base, new_key("paid"))
            scans = work / "launcher-scans"
            scans.mkdir(parents=True, exist_ok=True)
            for index in range(1200):
                os.link(ROOT / "inputs" / ("Input_1.jpeg" if index % 2 == 0 else "Input_2.jpeg"),
                        scans / f"sheet_{index:04d}.jpeg")
            from agent.cpu_budget import calculate_cpu_budget

            workers = calculate_cpu_budget(gemini_enabled=False, jpg_enabled=False).as_dict()["recommended_omr_threads"]
            batch(base, scans, work / "launcher-out", workers=workers, formats="csv")
            rate = json.loads((work / "launcher-out/.crator/run.json").read_text())["sheetsPerMinute"]
            report["backgroundBatch"] = {"sheets": 1200, "workers": workers, "sheetsPerMinute": rate}
            speed = evidence / "speed.json"
            if speed.is_file():
                direct = json.loads(speed.read_text())["olympiad-1200"]["medianSheetsPerMinute"]["built"]
                report["backgroundBatch"]["directRunnerSheetsPerMinute"] = direct
                assert rate >= 0.85 * direct, f"in the background the app read {rate:.0f}/min, directly {direct:.0f}/min"
    finally:
        # Only a running app gets Quit: "tell application id" alone would launch any app with this id.
        subprocess.run(["/usr/bin/osascript", "-e", 'if application id "org.crator.omr" is running then',
                        "-e", 'tell application id "org.crator.omr" to quit', "-e", "end if"], capture_output=True)
    wait_for(lambda: port_free(port), 60)
    wait_for(lambda: not crator_processes(str(app.app)), 60)
    report.update(openedWithLaunchServices=True, version=health["version"], quitStoppedEverything=True)
    json_file(evidence / "launcher.json", report)
    return report


def gate_ui(app: App, evidence: Path, work: Path):
    """The Mac build's UI corrections (FINDINGS F18-F22) in WebKit (Safari's engine) and Chromium, and Tab never
    standing still in a dialog (a closed section once stopped it: CHG-20261016-02)."""
    from playwright.sync_api import sync_playwright

    stop = ("(()=>{const a=document.activeElement;return {inDialog:!!(a&&a.closest('[role=dialog]')),"
            "label:a?(a.id||a.getAttribute('aria-label')||(a.innerText||'').trim()||a.tagName).slice(0,40):''}})()")

    def tab_walk(page, presses):
        stops = []
        for _ in range(presses):
            page.keyboard.press("Tab")
            stops.append(page.evaluate(stop))
        labels = [item["label"] for item in stops]
        return {"inDialog": all(item["inDialog"] for item in stops), "labels": labels,
                "stuck": sum(1 for a, b in zip(labels, labels[1:]) if a == b), "distinct": len(set(labels))}

    def guarded_page(browser):
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.set_default_timeout(15000)
        # Never let the page reach a native chooser or Finder.
        page.route("**/api/pick/**", lambda route: route.fulfill(status=200, json={"path": ""}))
        page.route("**/api/**/open*", lambda route: route.abort())
        page.route("**/session/*/pick_*", lambda route: route.abort())
        return page

    folder = evidence / "ui"
    folder.mkdir(parents=True, exist_ok=True)
    report = {}
    active = ("(()=>{const a=document.activeElement;const d=a&&a.closest('[role=dialog]');"
              "return {inDialog:!!d,dialog:d?(d.querySelector('h2')||{}).textContent||'':null,tag:a?a.tagName:null}})()")
    with running(app, work / "ui-user", folder) as (base, health, timing, _):
        port = base.rsplit(":", 1)[1]
        with sync_playwright() as playwright:
            # The first-run dialog (unlicensed): Tab must move every time and reach the closed GST section.
            for engine in ("webkit", "chromium"):
                browser = getattr(playwright, engine).launch()
                page = guarded_page(browser)
                page.goto(f"{base}/?agent={port}")
                page.wait_for_timeout(2000)
                walk = tab_walk(page, 30)
                json_file(folder / f"{engine}-first-run-tab.json", walk)
                report.setdefault(engine, {})["firstRunTabNeverStuck"] = (
                    walk["inDialog"] and walk["stuck"] == 0 and any("GST" in label for label in walk["labels"]))
                # Enter on the closed GST section opens it; the next Tab reaches its first field.
                for _ in range(30):
                    if "GST" in page.evaluate(stop)["label"]:
                        break
                    page.keyboard.press("Tab")
                page.keyboard.press("Enter")
                page.wait_for_timeout(200)
                page.keyboard.press("Tab")
                report[engine]["gstSectionOpensByKeyboard"] = page.evaluate(stop)["label"] == "demo-gstin"
                browser.close()
        activate(base, new_key("paid"))
        output = work / "ui" / "run"
        batch(base, ROOT / "inputs", output, workers=2, formats="csv")
        config = {"version": 1, "name": "UI gate", "questions": [f"F{i:03}" for i in range(1, 51)],
                  "setColumn": None, "defaultSet": "A", "sets": {"A": {"answers": {f"F{i:03}": "C" for i in range(1, 51)}}}}
        # F22: an empty file list writes no workbook; a request without "formats" still means Excel.
        for name, extra, want_xlsx in (("pdfOnly", {"formats": []}, False), ("noFormats", {}, True)):
            summary_file = output / ".crator/evaluation_summary.json"
            summary_file.unlink(missing_ok=True)
            for old in output.glob("*_Results.xlsx"):
                old.unlink()
            request(base, "/api/eval/run", {"dir": str(output), "config": config, "report": True, **extra})
            wait_for(lambda: summary_file.exists(), 300)
            paths = json.loads(summary_file.read_text())["paths"]
            written = sorted(p.name for p in output.glob("*_Results.xlsx"))
            report[f"evaluate-{name}"] = {"xlsx": written, "pdf": Path(paths["pdf"]).name if paths.get("pdf") else None,
                                         "passed": bool(paths.get("xlsx")) == want_xlsx == bool(written)
                                         and bool(paths.get("pdf"))}
        with sync_playwright() as playwright:
            for engine in ("webkit", "chromium"):
                browser = getattr(playwright, engine).launch()
                page = guarded_page(browser)
                result = {}
                page.goto(f"{base}/?agent={port}#/settings")
                page.wait_for_timeout(1500)
                # F21: the Mac panel says a key from the environment always comes first.
                result["envKeyHelp"] = page.get_by_text("always comes first").count() > 0
                # F18 / F19: the collapsed sidebar.
                page.get_by_role("button", name="Collapse sidebar").first.click()
                page.wait_for_timeout(300)
                nav = page.get_by_role("navigation", name="Main")
                result["namedNavButtons"] = sum(nav.get_by_role("button", name=label, exact=True).count() for label in
                                                ("Process", "Results", "Evaluate", "Templates", "Guide", "Tools", "Settings"))
                expand = page.get_by_role("button", name="Expand sidebar").first.bounding_box()
                x, y = expand["x"] + expand["width"] / 2, expand["y"] + expand["height"] / 2
                result["expandCentreInSidebar"] = page.evaluate(
                    f"!!document.elementFromPoint({x},{y}).closest('aside.sidebar')")
                page.screenshot(path=str(folder / f"{engine}-collapsed.png"))
                page.mouse.click(x, y)
                page.wait_for_timeout(300)
                result["expandedByCentreClick"] = page.locator(".app.collapsed").count() == 0
                # F20: Tab and Shift+Tab stay in the dialog, also in a dialog opened on top of it.
                page.get_by_role("button", name="Use a different key").first.click()
                page.wait_for_timeout(500)
                walk = []
                page.keyboard.press("Shift+Tab")
                walk.append(page.evaluate(active))
                for _ in range(14):
                    page.keyboard.press("Tab")
                    walk.append(page.evaluate(active))
                result["dialogTabStaysInside"] = all(step["inDialog"] for step in walk)
                outer = walk[0]["dialog"]
                terms = page.locator("[role=dialog]").get_by_role("button", name="Terms").or_(
                    page.locator("[role=dialog]").get_by_role("link", name="Terms"))
                if terms.count():
                    terms.first.click()
                    page.wait_for_timeout(500)
                    nested = []
                    for _ in range(6):
                        page.keyboard.press("Tab")
                        nested.append(page.evaluate(active))
                    result["nestedDialogKeepsFocus"] = all(s["inDialog"] and s["dialog"] != outer for s in nested)
                    page.keyboard.press("Escape")
                    page.wait_for_timeout(300)
                page.keyboard.press("Escape")
                page.wait_for_timeout(300)
                # F20: the Guide's screenshot lightbox.
                page.goto(f"{base}/?agent={port}#/guide?s=process-overview")
                page.wait_for_timeout(1500)
                page.locator(".gd-article img").first.click()
                page.wait_for_timeout(500)
                inside = []
                for _ in range(8):
                    page.keyboard.press("Tab")
                    inside.append(page.evaluate("!!document.activeElement.closest('.lightbox-backdrop')"))
                result["lightboxTabStaysInside"] = all(inside)
                page.keyboard.press("Escape")
                # Open-source licences: a dialog made of closed sections; Tab must move through them.
                page.goto(f"{base}/?agent={port}#/settings")
                page.wait_for_timeout(1500)
                page.get_by_role("button", name="Open-source licences").first.click()
                page.wait_for_timeout(1000)
                walk = tab_walk(page, 12)
                json_file(folder / f"{engine}-open-source-tab.json", walk)
                result["openSourceTabNeverStuck"] = walk["inDialog"] and walk["stuck"] == 0 and walk["distinct"] >= 3
                # Enter on a component opens it; the next Tab goes inside it.
                for _ in range(12):
                    if page.evaluate("!!document.activeElement.closest('details') && document.activeElement.tagName === 'SUMMARY'"):
                        break
                    page.keyboard.press("Tab")
                page.keyboard.press("Enter")
                page.wait_for_timeout(300)
                page.keyboard.press("Tab")
                result["licenceComponentOpensByKeyboard"] = page.evaluate(
                    "(()=>{const a=document.activeElement;return !!(a&&a.tagName!=='SUMMARY'&&a.closest('details[open]'))})()")
                page.keyboard.press("Escape")
                browser.close()
                report.setdefault(engine, {}).update(result)
    json_file(folder / "ui.json", report)
    failed = [f"{name}: {key}={value}" for name, values in report.items() for key, value in values.items()
              if key not in ("xlsx", "pdf") and value is not True and not (key == "namedNavButtons" and value == 7)]
    assert not failed, "; ".join(failed)
    return report


GATES = ["static", "hardening", "selftests", "startup", "licensing", "samples", "speed", "tamper", "readonly", "lifecycle",
         "keychain", "updates", "launcher", "ui"]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--app", type=Path, required=True)
    parser.add_argument("--mode", default="all", help="all or a comma-separated list of: " + ", ".join(GATES))
    parser.add_argument("--evidence", type=Path)
    parser.add_argument("--work", type=Path, default=Path.home() / "Library/Caches/CRATOR-tests/gates")
    parser.add_argument("--owner-scans", type=Path, help="extra folder of sheet folders read with olympiad-50")
    options = parser.parse_args(argv)
    app = App(options.app)
    evidence = (options.evidence or options.app.parent / "gates").resolve()
    work = options.work.resolve()
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    modes = GATES if options.mode == "all" else options.mode.split(",")
    summary_path = evidence / "gates-summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.is_file() else {}
    for mode in modes:
        started = time.perf_counter()
        print(f"gate {mode}: started", flush=True)
        try:
            args = {"samples": (options.owner_scans,), "speed": (options.owner_scans,)}.get(mode, ())
            fn = globals()["gate_" + mode]
            result = fn(app, evidence) if mode == "static" else fn(app, evidence, work, *args)
            summary[mode] = {"passed": True, "seconds": round(time.perf_counter() - started, 1),
                             "at": time.strftime("%Y-%m-%d %H:%M:%S")}
            print(f"gate {mode}: PASSED in {summary[mode]['seconds']} s", flush=True)
        except Exception as error:
            summary[mode] = {"passed": False, "error": f"{type(error).__name__}: {error}"[:2000]}
            print(f"gate {mode}: FAILED: {summary[mode]['error']}", flush=True)
        json_file(evidence / "gates-summary.json", summary)
    return 0 if all(summary[mode]["passed"] for mode in modes) else 1


if __name__ == "__main__":
    raise SystemExit(main())
