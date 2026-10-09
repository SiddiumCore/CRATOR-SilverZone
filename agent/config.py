import os
from pathlib import Path
from typing import List

from src.runtime_paths import RuntimePaths


class _WorkDirectory:
	def __get__(self, instance, owner):
		paths = instance.paths if instance is not None else RuntimePaths()
		return paths.work_dir


def _dev_origins() -> List[str]:
	"""Extra loopback origins for development/testing (CRATOR_DEV_ORIGINS="http://127.0.0.1:5191,...").

	Only http://127.0.0.1:<port> and http://localhost:<port> are accepted, so the
	setting can never open the agent to another machine or website.
	"""
	origins = []
	for item in os.environ.get("CRATOR_DEV_ORIGINS", "").split(","):
		item = item.strip().rstrip("/")
		host, _, port = item.rpartition(":")
		if host in ("http://127.0.0.1", "http://localhost") and port.isdigit():
			origins.append(item)
	return origins


class AgentConfig:
	"""Configuration for the Local Agent."""

	# Bind only to localhost for safety
	host: str = "127.0.0.1"
	port: int = int(os.environ.get("CRATOR_AGENT_PORT", "5757"))
	if not 1024 <= port <= 65535:
		raise ValueError("CRATOR_AGENT_PORT must be between 1024 and 65535.")

	# Base directory where per-session working folders will be created
	base_work_dir: Path = _WorkDirectory()

	def __init__(self, *, paths=None):
		self.paths = paths or RuntimePaths()

	# Allowed web UI origins for CORS and state-changing request checks.
	allowed_origins: List[str] = [
		f"http://127.0.0.1:{port}",
		f"http://localhost:{port}",
		"http://127.0.0.1:5757",
		"http://localhost:5757",
		"http://127.0.0.1:5173",
		"http://localhost:5173",
		"http://127.0.0.1:4173",
		"http://localhost:4173",
		"https://siddiumcore.github.io",
	] + _dev_origins()


def ensure_directories(config: AgentConfig) -> None:
	"""Ensure required directories exist."""
	config.base_work_dir.mkdir(parents=True, exist_ok=True)
