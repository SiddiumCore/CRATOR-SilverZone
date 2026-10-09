"""Loopback-only Phase 2 review agent with TEST keys and synthetic state controls."""

import argparse
import json
import os
import shutil
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

from licence_helpers import FP_A, FP_B, NOW, VM, FakeServer, cache_lease, key, lease, sign
from src.licensing.envelope import unb64url
from src.licensing.manager import LicenceManager
from src.licensing.store import LicenceStore


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--port", type=int, default=18798)
    args = parser.parse_args()
    args.root.mkdir(parents=True, exist_ok=True)
    fake = FakeServer()
    os.environ.update(CRATOR_USER_DATA=str(args.root / "user"), CRATOR_LICENSING="enforce", CRATOR_DISABLE_UPDATER="1", CRATOR_LICENCE_TEST_KEYS="1", CRATOR_LICENCE_API=fake.url, CRATOR_SITE="https://site.test", CRATOR_FAKE_FINGERPRINT=json.dumps({"fp": FP_A, "vm": VM}))
    os.environ["CRATOR_DEV_ORIGINS"] = "http://127.0.0.1:18799"

    # A real saved batch made from the permitted repository sample, with no AI.
    from src.generic.runner import run_generic
    from src.scoring.pipeline import save_config
    from agent.app import create_app
    from agent.config import AgentConfig
    from fastapi import Request
    import uvicorn

    batch = args.root / "Synthetic Phase 2 demo exam"
    if not (batch / ".crator/run.json").exists():
        scans = args.root / "synthetic_scans_TEST"
        scans.mkdir(exist_ok=True)
        # The two repository images used by the Guide and generic API fixtures.
        for name in ("Input_1.jpeg", "Input_2.jpeg"):
            shutil.copy2(ROOT / "inputs" / name, scans / name)
        run_generic(scans, batch, ROOT / "templates/library/olympiad-50", num_threads=1,
            resource_config=ROOT / "templates/config.json", skip_export=True)
    # The browser can grade immediately; the licence gate prevents execution.
    from src.scoring.pipeline import _template
    from src.scoring.config import default_config

    meta, _, _ = _template(batch)
    config = default_config(meta, name="Synthetic Phase 2 batch")
    config["sets"] = {"A": {"answers": {q: "A" for q in config["questions"]}, "map": {}}}
    config["defaultSet"] = "A"
    save_config(batch, config)
    AgentConfig.base_work_dir = args.root / "agent_work_TEST"
    app = create_app()
    app.state.run_registry.add(batch)
    sequence = [0]
    scenes = args.root / "scenes_TEST" / str(uuid.uuid4())

    @app.post("/_review_TEST/scene")
    async def scene(request: Request):
        body = await request.json()
        sequence[0] += 1
        scene_root = scenes / str(sequence[0])
        name = body.get("state", "paid")
        fake.error, fake.bad, fake.garbage, fake.http_status = None, False, False, None
        fake.owner, fake.moves, fake.overrides, fake.status, fake.kind = None, 2, {}, "active", "paid"
        fake.now = NOW
        os.environ["CRATOR_LICENCE_API"] = fake.url
        os.environ["CRATOR_SITE"] = "https://site.test"
        if name == "not_connected":
            os.environ["CRATOR_LICENCE_API"] = ""
        if name == "offline_unavailable":
            os.environ.pop("CRATOR_SITE", None)
        fp, clock = FP_A, NOW
        if name == "wrong_pc":
            fp = FP_B
        if name == "clock_behind":
            clock -= 2 * 86400
        if app.state.licence_manager:
            app.state.licence_manager.close()
        value = LicenceManager(scene_root, enforced=True, now=lambda: clock, collect=lambda: {"fp": fp, "vm": VM})
        value.load_local()
        value.start = lambda: None
        app.state.licence_manager = value
        if name in ("paid", "demo", "offline", "renewal", "old", "offline_unavailable"):
            fake.kind = "demo" if name == "demo" else "paid"
            fake.now = NOW - 23 * 86400 if name == "renewal" else NOW
            value.activate(key())
            fake.now = NOW
            if name == "offline":
                value.load_licence_file(json.dumps(lease(offline=True)).encode())
            if name == "old":
                payload = json.loads(unb64url(value._raw["payload"]))
                payload.pop("seatsUsed"); payload.pop("movesLeft")
                value._accept(sign(payload))
        elif name not in ("unlicensed", "not_connected"):
            changes = {}
            if name in ("paused", "revoked"):
                changes["status"] = name
            if name == "expired":
                changes.update(now=NOW - 30 * 86400, expires=NOW - 1)
            if name in ("demo_ended", "demo_used_up"):
                changes.update(type="demo", demo={"endsAt": NOW if name == "demo_ended" else NOW + 86400, "scansLeft": 0 if name == "demo_used_up" else 100, "vm": False})
            envelope = lease(**changes)
            if name == "bad_lease":
                envelope["sig"] = "x" * 86
                value._raw, value._lease, value._bad = envelope, None, True
            else:
                # Exercise startup verification, including wrong-PC and expiry.
                cache_lease(scene_root, envelope)
                value = LicenceManager(scene_root, enforced=True, now=lambda: clock, collect=lambda: {"fp": fp, "vm": VM})
                value.load_local()
                value.start = lambda: None
                app.state.licence_manager = value
        error = body.get("error")
        if error == "offline":
            os.environ["CRATOR_LICENCE_API"] = "http://127.0.0.1:1"
        else:
            fake.error = error
        if body.get("garbage"):
            fake.garbage = True
        return {"status": value.status(), "batch": str(batch), "requests": len(fake.calls)}

    @app.get("/_review_TEST/file")
    def licence_file():
        return lease(offline=True)

    try:
        uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning", access_log=False)
    finally:
        fake.close()


if __name__ == "__main__":
    main()
