import uuid
import shutil
from dataclasses import dataclass
from pathlib import Path
from threading import RLock
from typing import Dict, List, Optional


@dataclass
class SessionInfo:
	session_id: str
	working_dir: Path
	# Optional user-selected absolute paths
	selected_input_dir: Optional[Path] = None
	selected_output_dir: Optional[Path] = None
	selected_compress_output_dir: Optional[Path] = None
	# Last run's output directory (persists across runs)
	last_output_dir: Optional[Path] = None


class InMemorySessionStore:
	"""Extremely simple in-memory session registry."""

	def __init__(self) -> None:
		self._sessions: Dict[str, SessionInfo] = {}
		self._lock = RLock()

	def create(self, base_dir: Path) -> SessionInfo:
		session_id = str(uuid.uuid4())
		working_dir = (base_dir / session_id).resolve()
		working_dir.mkdir(parents=True, exist_ok=True)
		info = SessionInfo(session_id=session_id, working_dir=working_dir)
		with self._lock:
			self._sessions[session_id] = info
		return info

	def get(self, session_id: str) -> Optional[SessionInfo]:
		with self._lock:
			return self._sessions.get(session_id)

	def list(self) -> List[SessionInfo]:
		with self._lock:
			return list(self._sessions.values())

	def delete(self, session_id: str) -> bool:
		with self._lock:
			info = self._sessions.pop(session_id, None)
		if info is None:
			return False
		shutil.rmtree(info.working_dir, ignore_errors=True)
		return True


