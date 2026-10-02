from pathlib import Path
from typing import List


class AgentConfig:
	"""Configuration for the Local Agent."""

	# Bind only to localhost for safety
	host: str = "127.0.0.1"
	port: int = 5757

	# Base directory where per-session working folders will be created
	base_work_dir: Path = Path("./agent_work").resolve()

	# Allowed web UI origins for CORS and state-changing request checks.
	allowed_origins: List[str] = [
		"http://127.0.0.1:5757",
		"http://localhost:5757",
		"http://127.0.0.1:5173",
		"http://localhost:5173",
		"http://127.0.0.1:4173",
		"http://localhost:4173",
		"https://siddiumcore.github.io",
	]


def ensure_directories(config: AgentConfig) -> None:
	"""Ensure required directories exist."""
	config.base_work_dir.mkdir(parents=True, exist_ok=True)


