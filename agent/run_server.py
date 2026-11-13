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
from agent.log_filters import QuietPolling

try:
	# When running as a package
	from .app import RECENT_TAB_SECONDS, create_app  # type: ignore
	from .config import AgentConfig  # type: ignore
	from .updater import apply_staged_update, open_loopback  # type: ignore
	from .version import APP_ID  # type: ignore
except Exception:
	# When frozen/bundled or executed as a script
	from agent.app import RECENT_TAB_SECONDS, create_app  # type: ignore
	from agent.config import AgentConfig  # type: ignore
	from agent.updater import apply_staged_update, open_loopback  # type: ignore
	from agent.version import APP_ID  # type: ignore

LOG_FILE_NAME = "CRATOR.log"

# Browser tabs (owner, 10 November 2026: "No multiple open browser popups ... why is pop up happening in
# background"). CRATOR opens one tab when it is started, once it answers; never for a start by an update
# (the new version, a rollback, or the old one again: the tab that started the update reloads itself);
# and a second start while CRATOR is starting, or right after it opened its tab, opens none.
UPDATE_START_ARGUMENTS = ("--updated-from", "--update-rollback", "--update-restart")
READY_TIMEOUT_SECONDS = 180.0  # how long a start waits for CRATOR to answer (a slow office PC)
_AGENT_MUTEX = []  # the one-agent mutex, held for the life of the agent


def running_agent(url: str, timeout: float = 0.7):
	"""The /health answer of the CRATOR agent serving ``url``, or None."""
	try:
		# Never through a proxy: see agent.updater.open_loopback (inspection U1).
		with open_loopback(f"{url}/health", timeout=timeout) as response:
			if not 200 <= response.status < 300:
				return None
			body = response.read(4096).decode("utf-8", errors="ignore")
			payload = json.loads(body)
			if isinstance(payload, dict) and payload.get("status") == "ok" and payload.get("appId") == APP_ID:
				return payload
			return None
	except (OSError, urllib.error.URLError, json.JSONDecodeError):
		return None


def existing_agent_is_running(url: str) -> bool:
	"""Return True when another CRATOR agent is already serving the UI."""
	return running_agent(url) is not None


def opens_browser(argv=None) -> bool:
	"""Whether this start may open a tab: not for a smoke test and not for a start by an update."""
	arguments = list(sys.argv if argv is None else argv)[1:]
	if os.environ.get("CRATOR_NO_BROWSER") == "1":
		return False
	return not any(argument in UPDATE_START_ARGUMENTS for argument in arguments)


def tab_wanted(health, started_at: float) -> bool:
	"""A start finds CRATOR running: open a tab unless CRATOR is about to open one, or opened one just now."""
	browser = (health or {}).get("browser") or {}
	if browser.get("pending"):
		return False
	opened = browser.get("openedAt")
	return not (isinstance(opened, (int, float)) and opened >= started_at - RECENT_TAB_SECONDS)


def claim_tab(url: str, health, started_at: float) -> bool:
	"""Ask the running agent whether this start opens a tab (POST /browser/claim: one tab for clicks at the
	same moment); from its /health answer when it cannot say (an agent without the question)."""
	try:
		request = urllib.request.Request(
			f"{url}/browser/claim", data=b"{}", method="POST",
			headers={"Content-Type": "application/json", "Origin": url},
		)
		with open_loopback(request, timeout=2.0) as response:
			answer = json.loads(response.read(1024).decode("utf-8", errors="ignore"))
			if isinstance(answer, dict) and isinstance(answer.get("open"), bool):
				return answer["open"]
	except (OSError, urllib.error.URLError, json.JSONDecodeError, ValueError):
		pass
	return tab_wanted(health, started_at)


def claim_agent(port: int):
	"""One CRATOR agent per port and Windows session: True when this start is it, False when another
	start of CRATOR holds it (starting or running), None where there is no such check (other systems).

	A quick second click used to build a second, complete agent that only failed when the port was taken,
	after it had started its background work (the Google batch checks) and could open a tab.
	"""
	if os.name != "nt":
		return None
	try:
		import ctypes

		kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
		kernel32.CreateMutexW.restype = ctypes.c_void_p
		kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
		kernel32.WaitForSingleObject.restype = ctypes.c_uint32
		kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
		kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
		handle = kernel32.CreateMutexW(None, 0, f"Local\\CRATOR-agent-{int(port)}")
		if not handle:
			return None
		# WAIT_OBJECT_0, or WAIT_ABANDONED: the agent that held it ended without letting go.
		if kernel32.WaitForSingleObject(handle, 0) in (0x0, 0x80):
			_AGENT_MUTEX.append(handle)
			return True
		kernel32.CloseHandle(handle)
		return False
	except Exception:
		return None


def browser_state(app) -> dict:
	"""``app.state.browser`` (what /health reports: a tab about to open, when one was opened)."""
	state = getattr(app, "state", None)
	browser = getattr(state, "browser", None) if state is not None else None
	return browser if isinstance(browser, dict) else {"pending": False, "openedAt": None}


def wait_for_agent(url: str, timeout: float, pid=None):
	"""The /health answer once the agent at ``url`` (process ``pid`` when given) answers, or None."""
	deadline = time.monotonic() + timeout
	while time.monotonic() < deadline:
		health = running_agent(url)
		if health is not None and (pid is None or health.get("pid") == pid):
			return health
		time.sleep(0.25)
	return None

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
		# Successful "how is it going" requests are not written: CRATOR.log keeps a whole long run (agent/log_filters.py).
		"filters": {"quiet_polling": {"()": QuietPolling}},
		"handlers": {
			"file": {
				"class": "logging.handlers.RotatingFileHandler",
				"filters": ["quiet_polling"],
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
	started_at = time.time()
	exe_dir = setup_environment()
	resource_root = runtime_resource_root()
	logger = logging.getLogger(__name__)
	url = f"http://{AgentConfig.host}:{AgentConfig.port}"  # type: ignore[attr-defined]

	health = running_agent(url)
	if health is not None:
		# CRATOR runs: a click on its icon shows it (one tab), unless it opened its tab just now.
		if not opens_browser():
			logger.info("CRATOR is already running at %s; this start opens no browser tab.", url)
		elif claim_tab(url, health, started_at):
			logger.info("CRATOR is already running. Opening browser to %s and exiting this launcher.", url)
			webbrowser.open(url)
		else:
			logger.info("CRATOR is already running and opened its tab just now; this start opens no other.")
		return

	if claim_agent(AgentConfig.port) is False:  # type: ignore[attr-defined]
		# Another start of CRATOR (a second click) is still starting: it opens the tab when it answers.
		logger.info("CRATOR is already starting at %s; this start waits for it and starts nothing itself.", url)
		health = wait_for_agent(url, READY_TIMEOUT_SECONDS)
		if health is not None and opens_browser() and claim_tab(url, health, started_at):
			logger.info("CRATOR answered without opening a tab. Opening browser to %s.", url)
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
		elif not opens_browser():
			logger.info("UI available at %s (browser not opened: started by an update; the open tab reloads itself)", url)
		else:
			logger.info("UI available. Opening browser to %s", url)
			browser = browser_state(app)
			browser["pending"] = True
			agent_pid = os.getpid()

			# The tab opens once this agent answers (it used to open 1.5 s after the start, whether or not
			# this agent ever served the page: a start that lost the port to another one opened a tab too).
			def open_browser():
				try:
					if wait_for_agent(url, READY_TIMEOUT_SECONDS, pid=agent_pid) is None:
						logger.warning("CRATOR did not answer at %s; no browser tab was opened.", url)
						return
					browser["openedAt"] = time.time()
					webbrowser.open(url)
				finally:
					browser["pending"] = False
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
