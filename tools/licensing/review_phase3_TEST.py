"""Isolated loopback agent for phase-3 screenshots; TEST controls never ship."""

import argparse
import json
import os
from pathlib import Path
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    options = parser.parse_args()
    base = options.out.resolve()
    base.mkdir(parents=True, exist_ok=True)
    from licence_helpers import FakeServer, FP_A, VM, key

    fake = FakeServer()
    fake.kind, fake.now = "demo", int(time.time())
    os.environ.update(CRATOR_LICENSING="enforce", CRATOR_LICENCE_TEST_KEYS="1",
        CRATOR_LICENCE_API=fake.url, CRATOR_USER_DATA=str(base / "browser_user_TEST"),
        CRATOR_FAKE_FINGERPRINT=json.dumps({"fp": FP_A, "vm": VM}),
        CRATOR_DISABLE_UPDATER="1", CRATOR_EVAL_INPROCESS="1", CRATOR_RUNNER_PROCESSES="0")
    os.environ.pop("GEMINI_API_KEY", None)
    os.environ.pop("GOOGLE_API_KEY", None)
    from src.licensing.manager import LicenceManager
    from src.licensing.store import atomic_json
    from src.generic.runner import run_generic
    from src.generic.library import TemplateLibrary
    from src.generic.runstore import load_run, load_template_meta
    from src.scoring.config import default_config
    from src.scoring.pipeline import run_evaluation, save_config
    from src.scoring.checked_sheets import render_student
    import pypdfium2 as pdfium

    manager = LicenceManager()
    manager.load_local()
    manager.activate(key())
    manager.close()
    manager._thread.join(2)
    library = TemplateLibrary(ROOT / "templates/library")
    protected = library.duplicate("silverzone-olympiad", "Demo protected exam TEST")
    output = base / "Demo batch TEST"
    envelope = manager.demo_ticket(2, str(uuid.uuid4()))
    atomic_json(base / "ticket_TEST.json", envelope)
    run_generic(ROOT / "inputs", output, ROOT / "templates/library/silverzone-olympiad", num_threads=1,
        ticket_path=base / "ticket_TEST.json")
    manager.finish_demo(output, envelope)
    manager.retry_pending_seals(force=True)
    _document, meta = load_template_meta(output)
    config = default_config(meta, name="Demo sample TEST")
    for answer in config["sets"].values():
        answer["answers"] = {q: "A" for q in config["questions"]}
    outcome = run_evaluation(output, config=config, report=True, student_reports=True)
    save_config(output, config)
    atomic_json(output / ".crator/evaluation_summary.json", {**outcome,
        "evaluatedAt": "2026-10-09T12:00:00", "outputDir": None})
    _summary, sheets = load_run(output)
    result = json.loads(Path(outcome["paths"]["result"]).read_text(encoding="utf-8"))
    image, _ = render_student(output, result, 0, sheets=sheets, width=1600)
    (base / "checked_mark_TEST.jpg").write_bytes(image)
    with pdfium.PdfDocument(outcome["paths"]["pdf"]) as pdf:
        pdf[0].render(scale=1.5).to_pil().save(base / "pdf_mark_TEST.png")
    seal_path = output / ".crator/seal.json"
    seal = seal_path.read_bytes()
    original_summary = (output / ".crator/run.json").read_bytes()
    from agent.config import AgentConfig
    AgentConfig.base_work_dir = base / "browser_work_TEST"
    AgentConfig.allowed_origins = ["http://127.0.0.1:18792"]
    from agent.app import create_app
    from fastapi.responses import FileResponse
    from fastapi import Request
    from src.licensing.client import OfflineError

    app = create_app()
    live = app.state.licence_manager
    live.load_local()
    # Avoid background retries during the pending-note scene.
    live.close()
    if live._thread: live._thread.join(2)
    post = live._client.post

    @app.post("/TEST/scene")
    async def scene(request: Request):
        body = await request.json()
        choice = body["scene"]
        (output / ".crator/run.json").write_bytes(original_summary)
        failure_path = output / ".crator/seal.failed.json"
        failure_path.unlink(missing_ok=True)
        fake.error = None
        live._client.post = post
        if choice in ("pending", "failed"):
            seal_path.unlink(missing_ok=True)
        else:
            seal_path.write_bytes(seal)
        if choice == "scans":
            fake.scans_left = 1
            fake.error = "no_scans_left"
        elif choice == "ended":
            fake.error = "demo_ended"
        elif choice == "rate":
            fake.error = "rate_limited"
        elif choice == "offline":
            def offline(*args):
                raise OfflineError()
            live._client.post = offline
        elif choice == "invalid":
            # A batch carrying another run's signed identity is refused.
            summary_path = output / ".crator/run.json"
            summary = json.loads(summary_path.read_text())
            summary["demo"]["runId"] = str(uuid.uuid4())
            atomic_json(summary_path, summary)
        elif choice == "failed":
            summary = json.loads(original_summary)
            atomic_json(failure_path, {**summary["demo"], "code": "not_allowed"})
        return {"ok": True}

    @app.get("/TEST/info")
    def info():
        return {"output": str(output), "input": str(ROOT / "inputs"),
            "processOutput": str(base / "refused_TEST"), "templateId": protected["id"]}

    @app.get("/TEST/image/{kind}")
    def artwork(kind: str):
        paths = {"checked": base / "checked_mark_TEST.jpg", "pdf": base / "pdf_mark_TEST.png"}
        return FileResponse(paths[kind])

    import uvicorn
    try:
        uvicorn.run(app, host="127.0.0.1", port=18793, log_level="warning")
    finally:
        live.close()
        fake.close()


if __name__ == "__main__":
    main()
