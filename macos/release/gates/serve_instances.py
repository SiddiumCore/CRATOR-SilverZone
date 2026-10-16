"""Start isolated TEST app instances for manual or agent-driven UI testing, and stop them again.

    run_gates.sh is for automatic gates; this keeps agents running until you stop them:
    python -m macos.release.gates.serve_instances --app ".../OMR CRATOR.app" --root <folder> start A:paid B:paid D:none
    python -m macos.release.gates.serve_instances --root <folder> stop

Each instance gets <root>/<name>/user (CRATOR_USER_DATA), a free loopback port, no browser, the
test Keychain stand-in and GEMINI_API_KEY=TEST-not-a-key (the owner's Keychain is never read).
`paid` activates a paid TEST key from the local TEST licence server; `none` leaves it unlicensed.
Writes <root>/instances.json with the URL and PID of each.
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

from macos.release.gates.mac_gates import App, activate, child_environment, free_port, new_key, request, wait_for


def start(app: App, root: Path, specs: list[str]) -> dict:
    root.mkdir(parents=True, exist_ok=True)
    instances = {}
    for spec in specs:
        name, _, licence = spec.partition(":")
        folder = root / name
        user = folder / "user"
        user.mkdir(parents=True, exist_ok=True)
        port = free_port()
        log = (folder / "agent.log").open("ab")
        process = subprocess.Popen([str(app.agent)], cwd=str(app.payload), env=child_environment(user, port),
                                   stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
        base = f"http://127.0.0.1:{port}"
        wait_for(lambda: request(base, "/health"), 60)
        state = "unlicensed"
        if licence == "paid":
            state = activate(base, new_key("paid"))["state"]
        instances[name] = {"url": base, "pid": process.pid, "user": str(user), "licence": state}
        print(f"{name}: {base} ({state})", flush=True)
    (root / "instances.json").write_text(json.dumps(instances, indent=2) + "\n", encoding="utf-8")
    return instances


def stop(root: Path) -> None:
    instances = json.loads((root / "instances.json").read_text(encoding="utf-8"))
    for name, item in instances.items():
        try:
            request(item["url"], "/shutdown", {})
        except Exception:
            try:
                os.killpg(item["pid"], signal.SIGTERM)
            except ProcessLookupError:
                pass
        print(f"{name}: stopped", flush=True)
    time.sleep(2)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--app", type=Path)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("action", choices=("start", "stop"))
    parser.add_argument("specs", nargs="*")
    options = parser.parse_args(argv)
    if options.action == "start":
        start(App(options.app), options.root.resolve(), options.specs)
    else:
        stop(options.root.resolve())


if __name__ == "__main__":
    sys.exit(main())
