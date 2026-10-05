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

try:
	# When running as a package
	from .app import create_app  # type: ignore
	from .config import AgentConfig  # type: ignore
	from .updater import apply_staged_update  # type: ignore
	from .version import APP_ID  # type: ignore
except Exception:
	# When frozen/bundled or executed as a script
	from agent.app import create_app  # type: ignore
	from agent.config import AgentConfig  # type: ignore
	from agent.updater import apply_staged_update  # type: ignore
	from agent.version import APP_ID  # type: ignore

LOG_FILE_NAME = "CRATOR.log"


def existing_agent_is_running(url: str) -> bool:
	"""Return True when another CRATOR agent is already serving the UI."""
	try:
		with urllib.request.urlopen(f"{url}/health", timeout=0.7) as response:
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

def setup_environment() -> Path:
	"""Ensure working directory and logging are configured."""
	if getattr(sys, "frozen", False):
		exe_dir = Path(sys.executable).resolve().parent
		os.chdir(exe_dir)
	else:
		exe_dir = Path(__file__).resolve().parent
	log_dir_override = os.environ.get("CRATOR_LOG_DIR", "").strip()
	log_dir = Path(log_dir_override).expanduser().resolve() if log_dir_override else exe_dir
	log_dir.mkdir(parents=True, exist_ok=True)
	log_path = log_dir / LOG_FILE_NAME

	dictConfig = {
		"version": 1,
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
	resource_override = os.environ.get("CRATOR_RESOURCE_ROOT", "").strip()
	resource_root = (
		Path(resource_override).expanduser().resolve()
		if resource_override
		else (
			exe_dir / "CRATOR_Files"
			if getattr(sys, "frozen", False) and (exe_dir / "CRATOR_Files").exists()
			else (exe_dir if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1])
		)
	)
	logger = logging.getLogger(__name__)
	url = f"http://{AgentConfig.host}:{AgentConfig.port}"  # type: ignore[attr-defined]

	if existing_agent_is_running(url):
		logger.info("CRATOR is already running. Opening browser to %s and exiting this launcher.", url)
		webbrowser.open(url)
		return

	try:
		app = create_app()
		logger.info("Agent configured. Serving templates from %s", resource_root / "templates")
		
		# Check if UI is available
		ui_available = False
		if getattr(sys, "frozen", False):
			ui_dir = resource_root / "ui"
			ui_available = (ui_dir / "index.html").exists()
		else:
			project_root = Path(__file__).resolve().parents[1]
			ui_dir = project_root / "web" / "dist"
			ui_available = (ui_dir / "index.html").exists()
		
		if ui_available:
			logger.info("UI available. Opening browser to %s", url)
			# Open browser after a short delay to ensure server is ready
			def open_browser():
				time.sleep(1.5)  # Give server time to start
				webbrowser.open(url)
			threading.Thread(target=open_browser, daemon=True).start()
		else:
			logger.info("UI not found. Agent API available at http://%s:%s", AgentConfig.host, AgentConfig.port)  # type: ignore[attr-defined]
		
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


