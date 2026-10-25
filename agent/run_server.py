import logging
import logging.config
import json
import os
import sys
import webbrowser
import time
import threading
import urllib.error
import urllib.request
from pathlib import Path

import uvicorn

from src.runtime_paths import RuntimePaths, is_packaged, resource_root as runtime_resource_root

try:
	# When running as a package
	from .app import create_app  # type: ignore
	from .config import AgentConfig  # type: ignore
	from .updater import apply_staged_update, open_loopback  # type: ignore
	from .version import APP_ID  # type: ignore
except Exception:
	# When frozen/bundled or executed as a script
	from agent.app import create_app  # type: ignore
	from agent.config import AgentConfig  # type: ignore
	from agent.updater import apply_staged_update, open_loopback  # type: ignore
	from agent.version import APP_ID  # type: ignore

LOG_FILE_NAME = "CRATOR.log"


def existing_agent_is_running(url: str) -> bool:
	"""Return True when another CRATOR agent is already serving the UI."""
	try:
		# Never through a proxy: see agent.updater.open_loopback (inspection U1).
		with open_loopback(f"{url}/health", timeout=0.7) as response:
			if not 200 <= response.status < 300:
				return False
			body = response.read(2048).decode("utf-8", errors="ignore")
			payload = json.loads(body)
			return (
				isinstance(payload, dict)
				and payload.get("status") == "ok"
				and payload.get("appId") == APP_ID
			)
	except (OSError, urllib.error.URLError, json.JSONDecodeError):
		return False

def setup_environment(*, paths=None) -> Path:
	"""Ensure working directory and logging are configured."""
	paths = paths or RuntimePaths()
	paths.prepare()
	if paths.packaged:
		exe_dir = paths.payload
		os.chdir(exe_dir)
	else:
		exe_dir = Path(__file__).resolve().parent
	log_dir = paths.log_dir
	log_dir.mkdir(parents=True, exist_ok=True)
	log_path = log_dir / LOG_FILE_NAME

	dictConfig = {
		"version": 1,
		# Loggers made at import (uvicorn.error, CRATOR's own "crator" engine log) must keep writing to CRATOR.log.
		"disable_existing_loggers": False,
		"formatters": {
			"default": {"format": "[%(asctime)s] %(levelname)s %(name)s: %(message)s", "datefmt": "%Y-%m-%d %H:%M:%S"}
		},
		"handlers": {
			"file": {
				"class": "logging.handlers.RotatingFileHandler",
				"formatter": "default",
				"filename": str(log_path),
				"maxBytes": 1024 * 1024,
				"backupCount": 2,
				"encoding": "utf-8",
			},
			"stderr": {"class": "logging.StreamHandler", "stream": "ext://sys.stderr", "formatter": "default"},
		},
		"root": {"handlers": ["file", "stderr"], "level": "INFO"},
	}
	logging.config.dictConfig(dictConfig)  # type: ignore[attr-defined]
	logging.getLogger(__name__).info("Starting CRATOR Local Agent from %s", exe_dir)
	return exe_dir


def main() -> None:
	if len(sys.argv) == 3 and sys.argv[1] == "--apply-update":
		raise SystemExit(apply_staged_update(Path(sys.argv[2])))
	if len(sys.argv) >= 2 and sys.argv[1] == "--self-test":
		# Release smoke test: everything a frozen build can be missing (src/utils/self_test.py)
		from src.utils.self_test import main as self_test

		raise SystemExit(self_test("agent", sys.argv[2:]))
	exe_dir = setup_environment()
	resource_root = runtime_resource_root()
	logger = logging.getLogger(__name__)
	url = f"http://{AgentConfig.host}:{AgentConfig.port}"  # type: ignore[attr-defined]

	if existing_agent_is_running(url):
		logger.info("CRATOR is already running. Opening browser to %s and exiting this launcher.", url)
		if os.environ.get("CRATOR_NO_BROWSER") != "1":
			webbrowser.open(url)
		return

	try:
		if is_packaged() and sys.platform != "darwin":
			from agent.update_files import UpdateError, installed_root
			from agent.update_resources import start_cleanup

			try:
				start_cleanup(installed_root(exe_dir))
			except (OSError, UpdateError):
				pass  # Legacy or unusual layouts have no versioned update work to clean.
		app = create_app()
		logger.info("Agent configured. Serving templates from %s", resource_root / "templates")
		
		# Check if UI is available
		ui_available = False
		if is_packaged():
			ui_dir = resource_root / "ui"
			ui_available = (ui_dir / "index.html").exists()
		else:
			project_root = Path(__file__).resolve().parents[1]
			ui_dir = project_root / "web" / "dist"
			ui_available = (ui_dir / "index.html").exists()
		
		if not ui_available:
			logger.info("UI not found. Agent API available at %s", url)
		elif os.environ.get("CRATOR_NO_BROWSER") == "1":
			logger.info("UI available at %s (browser not opened: CRATOR_NO_BROWSER=1)", url)
		else:
			logger.info("UI available. Opening browser to %s", url)
			# Open browser after a short delay to ensure server is ready
			def open_browser():
				time.sleep(1.5)  # Give server time to start
				webbrowser.open(url)
			threading.Thread(target=open_browser, daemon=True).start()
		
		uvicorn.run(
			app,
			host=AgentConfig.host,  # type: ignore[attr-defined]
			port=AgentConfig.port,  # type: ignore[attr-defined]
			log_config=None,
			log_level="info",
		)
	except Exception:
		logger.exception("CRATOR Local Agent crashed")
		raise


if __name__ == "__main__":
	# Grading runs in spawned child processes; in the frozen CRATOR.exe those
	# children re-enter this script and must stop here instead of starting a
	# second agent.
	import multiprocessing

	multiprocessing.freeze_support()
	main()
