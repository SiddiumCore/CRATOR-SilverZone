"""The real CRATOR agent on its own port, with the synthetic demo user data, for Guide screenshots.

    python tools/guide/dev_agent.py [--log-opens]          (conda "omr" Python; run it in the background)

- CRATOR_USER_DATA = <work>/demo/userdata: the demo templates and run registry,
  never the real %APPDATA%\\CRATOR or ~/Library/Application Support/CRATOR.
- CRATOR_DEV_ORIGINS allows the Vite page (http://127.0.0.1:<vite port>).
- CRATOR_DISABLE_UPDATER=1: no update checks.
- --log-opens: paths the agent would open in Explorer/Finder are appended to
  <work>/opened.log instead of opening windows on the desktop.

Ports and the work folder come from paths.py (CRATOR_GUIDE_AGENT_PORT,
CRATOR_GUIDE_VITE_PORT, CRATOR_GUIDE_WORK). Then start the UI from source:

    cd web
    npx vite --port <vite port> --strictPort --host 127.0.0.1
    open http://127.0.0.1:<vite port>/?agent=<agent port>#/process
"""

from __future__ import annotations

import multiprocessing
import os
import sys

from paths import AGENT, DEMO, DEMO_MARKER, REPO, VITE_ORIGIN, WORK


def _log_opens() -> None:
    log = WORK / "opened.log"

    def record(path, *args, **kwargs):
        with open(log, "a", encoding="utf-8") as handle:
            handle.write(str(path) + "\n")

    if os.name == "nt":
        os.startfile = record  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        import macos.platform

        macos.platform.open_path = record


def main() -> None:
    if not (DEMO / DEMO_MARKER).is_file():
        sys.exit(f"No demo copy at {DEMO}: run make_guide_demo.py, then make_copy.py.")
    os.environ["CRATOR_USER_DATA"] = str(DEMO / "userdata")
    origins = [item for item in os.environ.get("CRATOR_DEV_ORIGINS", "").split(",") if item.strip()]
    os.environ["CRATOR_DEV_ORIGINS"] = ",".join(dict.fromkeys(origins + [VITE_ORIGIN]))
    os.environ.setdefault("CRATOR_DISABLE_UPDATER", "1")
    sys.path.insert(0, str(REPO))
    os.chdir(REPO)
    if "--log-opens" in sys.argv[1:]:
        _log_opens()

    import uvicorn

    from agent.app import create_app

    print(f"CRATOR dev agent on http://127.0.0.1:{AGENT} (user data {DEMO / 'userdata'})", flush=True)
    uvicorn.run(create_app(), host="127.0.0.1", port=AGENT, log_level="warning")


if __name__ == "__main__":
    # Grading runs in a spawned child process; without this guard the child would start a second server.
    multiprocessing.freeze_support()
    main()
