"""Offline phase-3 measurements and explicit-revision output comparisons, TEST data only."""

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tarfile
import time

ROOT = Path(__file__).resolve().parents[2]


def child(code_root, output, batch, template, mode):
    sys.path[:0] = [str(code_root), str(ROOT / "tests")]
    from main import entry_point_for_args, parse_args
    from licence_helpers import FP_A, lease, cache_lease
    if mode == "paid":
        cache_lease(Path(os.environ["CRATOR_USER_DATA"]), lease(now=int(time.time())))
    args = ["-i", str(batch), "-o", str(output), "--template", str(template), "--numThreads", "4", "--skipExport",
            "--resourceConfig", str(ROOT / "templates/config.json")]
    start = time.perf_counter()
    entry_point_for_args(parse_args(args))
    elapsed = time.perf_counter() - start
    summary = json.loads((output / ".crator/run.json").read_text())
    (output / "timing_TEST.json").write_text(json.dumps({"seconds": elapsed, "readingSeconds": summary["seconds"]}))


def output_check(code_root, output, mode):
    sys.path[:0] = [str(code_root), str(ROOT / "tests")]
    import pypdfium2 as pdfium
    from openpyxl import load_workbook
    from licence_helpers import lease, cache_lease
    if mode == "paid":
        cache_lease(Path(os.environ["CRATOR_USER_DATA"]), lease(now=int(time.time())))
        from src.licensing.manager import LicenceManager
        LicenceManager().load_local()
    from src.generic.export import build_outputs
    from src.scoring.pipeline import run_evaluation, RESULT_FILE
    import src.scoring.pipeline as pipeline
    from datetime import datetime

    class FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 10, 9, 12, 0, tzinfo=tz)
    pipeline.datetime = FixedDatetime
    # Freeze only the workbook metadata clock, never the PC clock. Compare
    # every core property, including creation/modification, at the same instant.
    import xlsxwriter.core as workbook_core
    workbook_core.datetime = FixedDatetime
    from reportlab import rl_config

    rl_config.invariant = 1  # stable PDF IDs/dates; no PC-clock change
    from src.scoring.checked_sheets import render_student
    from src.generic.runstore import load_run
    build_outputs(output, formats=["csv", "xlsx"])
    outcome = run_evaluation(output, formats=["xlsx", "csv"], report=True, student_reports=True)
    summary, sheets = load_run(output)
    result = json.loads((output / ".crator" / RESULT_FILE).read_text(encoding="utf-8"))
    image, _ = render_student(output, result, 0, sheets=sheets, width=1000)
    (output / "checked_TEST.jpg").write_bytes(image)
    check = {"cells": {}, "properties": {}, "pdfText": {}, "pdfRaster": {},
             "paths": {kind: str(outcome["paths"][kind]) for kind in ("xlsx", "pdf", "studentPdf")}}
    for kind, path in {"normal": output / (output.name + ".xlsx"), "evaluation": outcome["paths"]["xlsx"]}.items():
        book = load_workbook(path)
        check["cells"][kind] = {sheet.title: list(sheet.values) for sheet in book}
        import xml.etree.ElementTree as ET

        check["properties"][kind] = {"core": {name: getattr(book.properties, name) for name in book.properties.__elements__},
            "headers": [ET.tostring(sheet.HeaderFooter.to_tree()).decode() for sheet in book]}
        book.close()
    for kind in ("pdf", "studentPdf"):
        with pdfium.PdfDocument(outcome["paths"][kind]) as pdf:
            check["pdfText"][kind] = [page.get_textpage().get_text_range() for page in pdf]
            check["pdfRaster"][kind] = [hashlib.sha256(page.render(scale=.5).to_numpy().tobytes()).hexdigest() for page in pdf]
    (output / "outputs_TEST.json").write_text(json.dumps(check, default=str, ensure_ascii=False), encoding="utf-8")


def demo_overhead(base):
    sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
    import numpy as np
    import uuid
    from licence_helpers import FakeServer, key, FP_A, VM
    from src.licensing.manager import LicenceManager
    from src.licensing.envelope import unb64url
    from src.licensing.store import atomic_json
    from src.licensing.marks import mark_image
    from src.engine.template_documents import registered_codec
    fake = FakeServer()
    fake.kind, fake.now = "demo", int(time.time())
    os.environ.update(CRATOR_LICENSING="enforce", CRATOR_LICENCE_TEST_KEYS="1", CRATOR_LICENCE_API=fake.url)
    manager = LicenceManager(base / "overhead_user_TEST", enforced=True, collect=lambda: {"fp": FP_A, "vm": VM})
    manager.load_local()
    network = {"demo/ticket": [], "demo/seal": []}
    try:
        manager.activate(key())
        manager.close()
        manager._thread.join(2)
        post = manager._client.post
        def measured_post(route, body):
            start = time.perf_counter()
            result = post(route, body)
            if route in network: network[route].append((time.perf_counter() - start) * 1000)
            return result
        manager._client.post = measured_post
        complete = []
        for index in range(10):
            start = time.perf_counter()
            envelope = manager.demo_ticket(2, str(uuid.uuid4()))
            ticket = json.loads(unb64url(envelope["payload"]))
            output = base / "overhead_runs_TEST" / str(index)
            atomic_json(output / ".crator/run.json", {"demo": {k: ticket[k] for k in ("runId", "ticketId", "granted")}})
            (output / ".crator/sheets.jsonl").write_text("")
            manager.finish_demo(output, envelope)
            manager.retry_pending_seals(force=True)
            complete.append((time.perf_counter() - start) * 1000)
        codec = registered_codec()
        plain = (ROOT / "templates/library/silverzone-olympiad/template.json").read_bytes()
        ciphertext = codec.encode(plain)
        decrypt = []
        for _ in range(500):
            start = time.perf_counter()
            codec.decode(ciphertext)
            decrypt.append((time.perf_counter() - start) * 1000)
        image = np.full((2400, 1600, 3), 255, dtype=np.uint8)
        mark = []
        for _ in range(100):
            canvas = image.copy()
            start = time.perf_counter()
            mark_image(canvas, [])
            mark.append((time.perf_counter() - start) * 1000)
        return {"ticketMs": statistics.median(network["demo/ticket"]), "sealMs": statistics.median(network["demo/seal"]),
                "ticketPlusSealMs": statistics.median([a + b for a, b in zip(network["demo/ticket"], network["demo/seal"])]),
                "batchIncludingQueueStorageAndBalanceRefreshMs": statistics.median(complete), "templateBytes": len(plain),
                "templateDecryptMs": statistics.median(decrypt), "markPerCheckedSheetMs": statistics.median(mark),
                "markImageDimensions": [1600, 2400]}
    finally:
        manager.close()
        fake.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--trials", type=int, default=7)
    parser.add_argument("--baseline", default="987e7a1", help="Pre-demo source revision to compare.")
    parser.add_argument("--outputs-only", action="store_true", help="Keep the measured reading trials; repeat output comparisons only.")
    options = parser.parse_args()
    base = options.out.resolve()
    base.mkdir(parents=True, exist_ok=True)
    before = base / "before_TEST"
    before.mkdir(exist_ok=True)
    # Only source, dependencies and this tuning config: no runtime credentials,
    # user files, main checkout, website worktree or real student data.
    fonts = [name for name in subprocess.check_output(["git", "ls-tree", "-r", "--name-only", options.baseline, "web/dist/assets"],
        cwd=ROOT, text=True).splitlines() if Path(name).name.startswith("geist-latin-wght-normal") and name.endswith(".woff2")]
    raw = subprocess.check_output(["git", "archive", options.baseline, "main.py", "src", "agent", "templates/config.json",
                                   "tests/fixtures/licensing/keys_TEST_licence.json", *fonts], cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
        for member in archive:
            target = (before / member.name).resolve()
            if not target.is_relative_to(before) or member.issym() or member.islnk():
                raise RuntimeError("unsafe baseline member")
            if Path(member.name).name == "gemini_config.json":
                raise RuntimeError("runtime credential is not permitted in the baseline")
            archive.extract(member, before)
    batch = base / "batch_TEST"
    batch.mkdir(exist_ok=True)
    source = ROOT / "samples/community/UPSC-mock"
    for index in range(300):
        shutil.copyfile(source / "scan-angles/angle-1.jpg", batch / f"sheet_{index:03d}.jpg")
    template = source / "template.json"
    env = {**os.environ, "CRATOR_DISABLE_UPDATER": "1", "CRATOR_RUNNER_PROCESSES": "0", "CRATOR_LICENCE_TEST_KEYS": "1",
           "CRATOR_FAKE_FINGERPRINT": json.dumps({"uuid": "1" * 32, "disk": "2" * 32, "guid": "3" * 32, "board": "4" * 32}),
           "PYTHONIOENCODING": "utf-8"}
    env.pop("GEMINI_API_KEY", None)
    env.pop("GOOGLE_API_KEY", None)
    env.pop("CRATOR_LICENCE_API", None)
    report = {"sample": "samples/community/UPSC-mock/scan-angles/angle-1.jpg", "sheets": 300, "warmups": 1,
              "measuredTrials": options.trials, "baselineFonts": fonts, "baseline": options.baseline}
    if options.outputs_only:
        report = json.loads((base / "measurements_TEST.json").read_text(encoding="utf-8"))
    for mode in (() if options.outputs_only else ("dev", "paid")):
        trials = {"before": [], "after": []}
        for index in range(options.trials + 1):
            for label in (("before", "after") if index % 2 == 0 else ("after", "before")):
                code_root = before if label == "before" else ROOT
                output = base / "timings_TEST" / mode / label / f"trial_{index}" / "run"
                output.parent.mkdir(parents=True, exist_ok=True)
                child_env = {
                    **env, "CRATOR_LICENSING": "enforce" if mode == "paid" else "off",
                    "CRATOR_USER_DATA": str(base / "user_TEST" / mode / label),
                }
                command = [
                    sys.executable, str(Path(__file__).resolve()), "child", str(code_root),
                    str(output), str(batch), str(template), mode,
                ]
                with (output.parent / "command_TEST.log").open("wb") as log:
                    subprocess.run(command, cwd=code_root, env=child_env, stdout=log, stderr=subprocess.STDOUT, check=True)
                record = json.loads((output / "timing_TEST.json").read_text())
                if index:
                    trials[label].append(record)
                print(mode, label, index, round(record["seconds"], 4), flush=True)
        medians = {label: statistics.median(t["seconds"] for t in rows) for label, rows in trials.items()}
        report[mode] = {"trials": trials, "medians": medians, "changePercent": (medians["after"] / medians["before"] - 1) * 100}
    # Render the same record at the same path through both revisions. Fix the
    # display clock in pipeline's module only, so PDF/XLSX time cells are stable.
    sample = base / "output_TEST" / "run"
    sample.parent.mkdir(parents=True, exist_ok=True)
    baseline_record = base / f"timings_TEST/dev/before/trial_{options.trials}/run/.crator"
    shutil.copytree(baseline_record, sample / ".crator", dirs_exist_ok=True)
    cells = {}
    for label, mode, code_root in (("before", "dev", before), ("dev", "dev", ROOT), ("paid", "paid", ROOT)):
        child_env = {
            **env, "CRATOR_LICENSING": "enforce" if mode == "paid" else "off",
            "CRATOR_USER_DATA": str(base / "render_user_TEST" / label),
        }
        command = [sys.executable, str(Path(__file__).resolve()), "outputs", str(code_root), str(sample), mode]
        with (base / f"outputs_{label}_TEST.log").open("wb") as log:
            subprocess.run(command, cwd=code_root, env=child_env, stdout=log, stderr=subprocess.STDOUT, check=True)
        cells[label] = json.loads((sample / "outputs_TEST.json").read_text(encoding="utf-8"))
        shutil.copyfile(sample / "outputs_TEST.json", base / f"outputs_{label}_TEST.json")
        for name in ("checked_TEST.jpg", "run.csv", "run_Results.csv", "run.xlsx"):
            shutil.copyfile(sample / name, base / f"{label}_{name}")
        for kind in ("xlsx", "pdf", "studentPdf"):
            shutil.copyfile(cells[label]["paths"][kind], base / f"{label}_evaluation_{kind}_TEST")
    report["outputs"] = {label: {"cellsEqual": cells[label]["cells"] == cells["before"]["cells"],
        "propertiesEqual": cells[label]["properties"] == cells["before"]["properties"],
        "pdfTextPagesEqual": cells[label]["pdfText"] == cells["before"]["pdfText"],
        "pdfRasterPagesEqual": cells[label]["pdfRaster"] == cells["before"]["pdfRaster"],
        "imageBytesEqual": (base / f"{label}_checked_TEST.jpg").read_bytes() == (base / "before_checked_TEST.jpg").read_bytes(),
        "xlsxBytesEqual": (base / f"{label}_run.xlsx").read_bytes() == (base / "before_run.xlsx").read_bytes(),
        "evaluationBytesEqual": {
            kind: (base / f"{label}_evaluation_{kind}_TEST").read_bytes() == (base / f"before_evaluation_{kind}_TEST").read_bytes()
            for kind in ("xlsx", "pdf", "studentPdf")
        },
        "csvBytesEqual": all(
            (base / f"{label}_{name}").read_bytes() == (base / f"before_{name}").read_bytes()
            for name in ("run.csv", "run_Results.csv")
        )} for label in ("dev", "paid")}
    report["demoOverhead"] = demo_overhead(base)
    (base / "measurements_TEST.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({
        "dev": report["dev"]["changePercent"], "paid": report["paid"]["changePercent"], "outputs": report["outputs"],
    }, indent=2))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "child":
        child(Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]), Path(sys.argv[5]), sys.argv[6])
    elif len(sys.argv) > 1 and sys.argv[1] == "outputs":
        output_check(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4])
    else:
        main()
