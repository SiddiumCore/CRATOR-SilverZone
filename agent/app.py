from fastapi import FastAPI, HTTPException, Request
from fastapi import Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from typing import List, Optional, Dict, Any
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from collections import deque
import shutil
import os
import time
import sys
import subprocess
import threading
import json
import base64
import tempfile
import re
import signal
import logging

from types import SimpleNamespace

from src.licensing import metrics
from src.runtime_paths import RuntimePaths
from .usage_events import batch_started, batch_finished, exported, handwriting_counts
from .api import build_api_router
from .api_design import build_design_router
from .api_drawer import build_drawer_router
from .api_eval import build_eval_router
from .config import AgentConfig, ensure_directories
from .folder_window import FolderWindowOpen, OneFolderWindow
from .cpu_budget import calculate_cpu_budget, clamp_omr_threads, handwriting_processes_final
from src.generic.hw_card import hw_device_message, with_device
from .jobs import JobManager
from .registry import RunRegistry
from .session_store import InMemorySessionStore
from src.engine.template_documents import PLAIN_NAME, TemplateLocked, read_template, read_template_text, template_file, write_template
from src.generic.fields import TemplateModelError, compile_template
from src.generic.library import TemplateLibrary
from src.generic.runstore import has_run as runstore_has_run
from .updater import MacUpdateManager, UpdateError, UpdateManager
from .version import APP_ID, APP_VERSION
from src.contact_merge import merge_omr_and_contact_results
from src.tools.file_match import analyze_folder_file_match
from src.tools.jpg_compressor import compress_image_file, get_compression_tasks
from src.generic.result_files import compressed_folder
from src.utils.macos_metadata import (
	is_macos_metadata_file_name,
	is_macos_system_directory_name,
)


# Accept both the new single-line event and events from older runs where Rich
# wrapped `failed=...` onto the following line (optionally after source metadata).
CONTACT_PROGRESS_PATTERN = re.compile(
	r"CRATOR_CONTACT_PROGRESS processed=(\d+) total=(\d+)"
	r"(?:[^\r\n]*\r?\n\s*)?\s*failed=(\d+)"
	r"(?: status=([^\s]+))?(?: file=(.*))?"
)

JPG_DONE = "jpg.done"  # in the run's handwriting stage when its JPG copies are done (ADR-059)


def mark_done(path: Path) -> None:
	"""Leave a marker file (a reader waiting for it carries on); nothing when its folder is gone."""
	try:
		Path(path).write_bytes(b"done")
	except OSError:
		pass

def decode_credential_blob(blob: Any) -> str:
	"""The text of a Credential Manager secret.

	pywin32's CredWrite takes the key as text and stores it as UTF-16 (two bytes a letter: CRATOR's own
	Settings since 10 November 2026, and ``cmdkey``); CredRead hands back those bytes. A UTF-8 secret
	written by another tool has no NUL bytes. Each reading is tried in turn and one that still holds a
	NUL is not a key (UTF-16 bytes read as UTF-8 would give "A\\x00I\\x00z\\x00...").
	"""
	if isinstance(blob, str):
		return blob.replace("\x00", "").strip()
	if isinstance(blob, (bytes, bytearray, memoryview)):
		data = bytes(blob)
		utf16_first = b"\x00" in data and len(data) % 2 == 0
		for encoding in ("utf-16-le", "utf-8") if utf16_first else ("utf-8", "utf-16-le"):
			try:
				text = data.decode(encoding).rstrip("\x00").strip()
			except UnicodeDecodeError:
				continue
			if "\x00" not in text:
				return text
	return ""


# The Windows folder window (Common Item Dialog) in an STA PowerShell child: see
# create_app.pick_folder_with_windows_dialog. Module level so tests run exactly this script.
WINDOWS_FOLDER_PICKER = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;

[ComImport]
[Guid("DC1C5A9C-E88A-4DDE-A5A1-60F82A20AEF7")]
public class FileOpenDialogCom
{
}

[ComImport]
[Guid("43826D1E-E718-42EE-BC55-A1E261C37BFE")]
[InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface IShellItem
{
	void BindToHandler(IntPtr pbc, ref Guid bhid, ref Guid riid, out IntPtr ppv);
	void GetParent(out IShellItem ppsi);
	void GetDisplayName(SIGDN sigdnName, out IntPtr ppszName);
	void GetAttributes(uint sfgaoMask, out uint psfgaoAttribs);
	void Compare(IShellItem psi, uint hint, out int piOrder);
}

[ComImport]
[Guid("D57C7288-D4AD-4768-BE02-9D969532D960")]
[InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface IFileOpenDialog
{
	[PreserveSig]
	int Show(IntPtr parent);
	void SetFileTypes(uint cFileTypes, IntPtr rgFilterSpec);
	void SetFileTypeIndex(uint iFileType);
	void GetFileTypeIndex(out uint piFileType);
	void Advise(IntPtr pfde, out uint pdwCookie);
	void Unadvise(uint dwCookie);
	void SetOptions(FOS fos);
	void GetOptions(out FOS pfos);
	void SetDefaultFolder(IShellItem psi);
	void SetFolder(IShellItem psi);
	void GetFolder(out IShellItem ppsi);
	void GetCurrentSelection(out IShellItem ppsi);
	void SetFileName([MarshalAs(UnmanagedType.LPWStr)] string pszName);
	void GetFileName(out IntPtr pszName);
	void SetTitle([MarshalAs(UnmanagedType.LPWStr)] string pszTitle);
	void SetOkButtonLabel([MarshalAs(UnmanagedType.LPWStr)] string pszText);
	void SetFileNameLabel([MarshalAs(UnmanagedType.LPWStr)] string pszLabel);
	void GetResult(out IShellItem ppsi);
	void AddPlace(IShellItem psi, FDAP fdap);
	void SetDefaultExtension([MarshalAs(UnmanagedType.LPWStr)] string pszDefaultExtension);
	void Close(int hr);
	void SetClientGuid(ref Guid guid);
	void ClearClientData();
	void SetFilter(IntPtr pFilter);
	void GetResults(out IntPtr ppenum);
	void GetSelectedItems(out IntPtr ppsai);
}

[Flags]
public enum FOS : uint
{
	FOS_NOCHANGEDIR = 0x00000008,
	FOS_PICKFOLDERS = 0x00000020,
	FOS_FORCEFILESYSTEM = 0x00000040,
	FOS_PATHMUSTEXIST = 0x00000800
}

public enum FDAP
{
	FDAP_BOTTOM = 0,
	FDAP_TOP = 1
}

public enum SIGDN : uint
{
	SIGDN_FILESYSPATH = 0x80058000
}

[StructLayout(LayoutKind.Sequential)]
public struct WindowRect
{
	public int Left;
	public int Top;
	public int Right;
	public int Bottom;
}

public static class ModernFolderPicker
{
	private const int ERROR_CANCELLED = unchecked((int)0x800704C7);
	private const uint WS_POPUP = 0x80000000;
	private const uint WS_EX_TOPMOST = 0x00000008;
	private const uint WS_EX_TOOLWINDOW = 0x00000080;

	[DllImport("user32.dll", CharSet = CharSet.Unicode)]
	private static extern IntPtr CreateWindowEx(uint exStyle, string className, string windowName, uint style,
		int x, int y, int width, int height, IntPtr parent, IntPtr menu, IntPtr instance, IntPtr param);
	[DllImport("user32.dll")]
	private static extern bool DestroyWindow(IntPtr window);
	[DllImport("user32.dll")]
	private static extern IntPtr GetForegroundWindow();
	[DllImport("user32.dll")]
	private static extern bool GetWindowRect(IntPtr window, out WindowRect rect);
	[DllImport("user32.dll")]
	private static extern bool SetForegroundWindow(IntPtr window);
	[DllImport("user32.dll")]
	private static extern int GetSystemMetrics(int index);

	// The folder window opened by this background process used to land behind the browser. It is owned by
	// an invisible always-on-top window, so it opens in front. It opens with its top-left corner at its
	// owner's, about half the screen in size (Windows keeps it on the screen): the owner sits a quarter of
	// the screen up and left of the middle of the window the user clicked in (the browser), else of the
	// screen, so the folder window opens about centred over it.
	private static IntPtr Owner()
	{
		int screenWidth = GetSystemMetrics(0);
		int screenHeight = GetSystemMetrics(1);
		int middleX = screenWidth / 2;
		int middleY = screenHeight / 2;
		WindowRect rect;
		IntPtr front = GetForegroundWindow();
		if (front != IntPtr.Zero && GetWindowRect(front, out rect) && rect.Right > rect.Left && rect.Bottom > rect.Top)
		{
			middleX = rect.Left + (rect.Right - rect.Left) / 2;
			middleY = rect.Top + (rect.Bottom - rect.Top) / 2;
		}
		IntPtr owner = CreateWindowEx(WS_EX_TOPMOST | WS_EX_TOOLWINDOW, "STATIC", "CRATOR", WS_POPUP,
			middleX - screenWidth / 4, middleY - screenHeight / 4, 0, 0, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero);
		if (owner != IntPtr.Zero)
		{
			SetForegroundWindow(owner);
		}
		return owner;
	}

	public static string Pick(string title)
	{
		IFileOpenDialog dialog = null;
		IShellItem item = null;
		IntPtr pathPtr = IntPtr.Zero;
		IntPtr owner = IntPtr.Zero;
		try
		{
			dialog = (IFileOpenDialog)new FileOpenDialogCom();
			FOS options;
			dialog.GetOptions(out options);
			dialog.SetOptions(options | FOS.FOS_PICKFOLDERS | FOS.FOS_FORCEFILESYSTEM | FOS.FOS_PATHMUSTEXIST | FOS.FOS_NOCHANGEDIR);
			dialog.SetTitle(title);
			dialog.SetOkButtonLabel("Select Folder");
			owner = Owner();
			int hr = dialog.Show(owner);
			if (hr == ERROR_CANCELLED)
			{
				return "";
			}
			Marshal.ThrowExceptionForHR(hr);
			dialog.GetResult(out item);
			item.GetDisplayName(SIGDN.SIGDN_FILESYSPATH, out pathPtr);
			return Marshal.PtrToStringUni(pathPtr) ?? "";
		}
		finally
		{
			if (pathPtr != IntPtr.Zero)
			{
				Marshal.FreeCoTaskMem(pathPtr);
			}
			if (item != null)
			{
				Marshal.ReleaseComObject(item);
			}
			if (dialog != null)
			{
				Marshal.ReleaseComObject(dialog);
			}
			if (owner != IntPtr.Zero)
			{
				DestroyWindow(owner);
			}
		}
	}
}
"@
[ModernFolderPicker]::Pick($env:CRATOR_PICKER_TITLE)
"""


# A start of CRATOR this soon after a tab was opened is the same click (a double click): no second tab.
RECENT_TAB_SECONDS = 10.0

RECENT_LOG_DEFAULT_LINES = 20
RECENT_LOG_MAX_LINES = 20
RECENT_LOG_SCAN_BYTES = 128 * 1024
COMPRESS_LOG_HISTORY_LINES = 200


def read_recent_text_lines(
	log_path: Path,
	limit: int,
	max_bytes: int = RECENT_LOG_SCAN_BYTES,
) -> List[str]:
	"""Read only the bounded tail of a UTF-8-ish diagnostic log."""
	limit = max(1, min(int(limit), RECENT_LOG_MAX_LINES))
	max_bytes = max(1024, int(max_bytes))
	try:
		with log_path.open("rb") as handle:
			handle.seek(0, os.SEEK_END)
			position = handle.tell()
			chunks: List[bytes] = []
			bytes_read = 0
			newline_count = 0
			while position > 0 and bytes_read < max_bytes and newline_count <= limit:
				read_size = min(4096, position, max_bytes - bytes_read)
				position -= read_size
				handle.seek(position)
				chunk = handle.read(read_size)
				chunks.insert(0, chunk)
				bytes_read += len(chunk)
				newline_count += chunk.count(b"\n")
	except OSError:
		return []

	text = b"".join(chunks).decode("utf-8", errors="replace")
	return [line for line in text.splitlines() if line.strip()][-limit:]


def bounded_labeled_log_lines(
	sections: List[tuple[str, List[str]]],
	limit: int,
) -> List[str]:
	"""Keep a fair, bounded recent slice from each non-empty log source."""
	limit = max(1, min(int(limit), RECENT_LOG_MAX_LINES))
	normalized = [
		(label, [str(line) for line in lines if str(line).strip()])
		for label, lines in sections
	]
	normalized = [(label, lines) for label, lines in normalized if lines]
	if not normalized:
		return []

	counts = [0 for _ in normalized]
	remaining = limit
	while remaining > 0:
		advanced = False
		for index, (_, lines) in enumerate(normalized):
			if remaining <= 0:
				break
			if counts[index] < len(lines):
				counts[index] += 1
				remaining -= 1
				advanced = True
		if not advanced:
			break

	result: List[str] = []
	for (label, lines), count in zip(normalized, counts):
		if count:
			result.extend(f"[{label}] {line}" for line in lines[-count:])
	return result


def create_app(*, licence_factory=None, usage_facts=None, runtime_paths=None, integrity_verify=None, integrity_timeout=60) -> FastAPI:
	startup_started = time.perf_counter()
	paths = runtime_paths or RuntimePaths()
	paths.prepare()
	config = AgentConfig(paths=paths)
	ensure_directories(config)
	project_root = paths.resources
	gemini_config_path = paths.gemini_settings()
	app = FastAPI(title="CRATOR Local Agent", version=APP_VERSION)
	from src.build_info import licensing_enforced
	from agent.licence import build_licence_router, licence_error
	from src.licensing.client import LicenceError

	from src.build_info import BUILD_ID
	from src.licensing.integrity import IntegrityCheck, verify_payload

	app.state.runtime_paths = paths
	app.state.integrity = IntegrityCheck(
		paths.payload, enabled=paths.packaged and licensing_enforced(),
		version=APP_VERSION, build=BUILD_ID, verify=integrity_verify or verify_payload, timeout=integrity_timeout,
	)
	app.router.add_event_handler("startup", app.state.integrity.start)
	app.state.licence_manager = None
	licence_manager_lock = threading.Lock()

	def licence_manager():
		with licence_manager_lock:
			if app.state.licence_manager is None:
				from src.licensing.manager import LicenceManager

				app.state.licence_manager = (licence_factory or LicenceManager)()
				app.state.licence_manager.integrity = app.state.integrity
				if app.state.licence_manager.enforced:
					from src.licensing import metrics
					from src.licensing.usage import UsageRecorder
					from src.licensing.computer import computer_facts
					from src.build_info import BUILD_ID, CHANNEL

					manager = app.state.licence_manager
					manager._usage_started = startup_started
					manager.usage = UsageRecorder(
						manager._store.folder / "usage", enabled=manager.statistics_enabled,
						app={"version": APP_VERSION, "build": BUILD_ID,
						     "channel": "development" if CHANNEL == "dev" else CHANNEL},
						facts=lambda: (usage_facts or computer_facts)((manager._fp or {}).get("vm")),
						now=manager._now,
					)
					metrics.recorder = manager.usage
					from src.licensing.crashes import install

					manager._restore_crash_hooks = install(manager.usage)
			return app.state.licence_manager

	if licensing_enforced():
		licence_manager().start()
	app.add_exception_handler(LicenceError, licence_error)
	if licensing_enforced():
		from fastapi.exception_handlers import http_exception_handler
		from starlette.exceptions import HTTPException as StarletteHTTPException

		async def record_http_error(request: Request, error: StarletteHTTPException):
			metrics.fault(error, request.scope.get("endpoint") or record_http_error)
			return await http_exception_handler(request, error)

		app.add_exception_handler(StarletteHTTPException, record_http_error)
	app.include_router(build_licence_router(licence_manager))
	from agent.usage import build_usage_router

	app.include_router(build_usage_router(licence_manager))
	from agent.notices import build_notices_router

	app.include_router(build_notices_router())

	def close_licence_manager():
		if app.state.licence_manager is not None:
			app.state.licence_manager.close()
			if app.state.licence_manager.usage:
				try:
					app.state.licence_manager.usage.flush(force=True)
				except Exception:
					pass
				app.state.licence_manager.usage.discard()
				app.state.licence_manager._restore_crash_hooks()
				from src.licensing import metrics

				if metrics.recorder is app.state.licence_manager.usage:
					metrics.recorder = None


	from src.generic.model_assets import ModelFileError

	@app.exception_handler(ModelFileError)
	async def damaged_model_error(request: Request, exc: ModelFileError):
		return JSONResponse(status_code=400, content={"detail": str(exc)})

	@app.exception_handler(TemplateLocked)
	async def protected_template_error(request: Request, exc: TemplateLocked):
		metrics.fault(exc, protected_template_error)
		return JSONResponse(status_code=400, content={"detail": str(exc)})

	def resource_path(*parts: str) -> Path:
		return project_root.joinpath(*parts).resolve()

	allowed_origins = set(config.allowed_origins)
	gemini_credential_target = "CRATOR/GeminiAPIKey"

	def origin_is_allowed(origin: Optional[str]) -> bool:
		return not origin or origin in allowed_origins

	@app.middleware("http")
	async def reject_untrusted_state_changing_origins(request: Request, call_next):
		origin = request.headers.get("origin")
		if (
			request.method not in {"GET", "HEAD", "OPTIONS"}
			and not origin_is_allowed(origin)
		):
			return JSONResponse(
				status_code=403,
				content={"detail": "Origin is not allowed for this CRATOR agent."},
			)
		try:
			if app.state.integrity.enabled and request.method not in {"GET", "HEAD", "OPTIONS"}:
				from starlette.concurrency import run_in_threadpool

				path = request.url.path
				housekeeping = (
					path == "/session" or path.startswith(("/api/licence", "/api/usage", "/updates", "/gemini/settings", "/browser/"))
					or path.endswith(("/stop", "/cancel", "/close", "/open"))
				)
				if not housekeeping:
					try:
						await run_in_threadpool(app.state.integrity.require_ok)
					except LicenceError as error:
						return await licence_error(request, error)
			return await call_next(request)
		except Exception as exc:
			metrics.fault(exc, request.scope.get("endpoint") or reject_untrusted_state_changing_origins)
			raise

	def clamp_info_threads(value: Optional[int]) -> int:
		from src.utils.ai_rate import clamp_at_once

		return clamp_at_once(value if value is not None else 4, default=4)

	def get_gemini_api_key() -> tuple[str, str]:
		for env_name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
			env_value = os.environ.get(env_name, "").strip()
			if env_value:
				return env_value, "environment"
		# Mac keeps Keychain-only credentials. On Windows the newer of the settings file and
		# Credential Manager wins: a key pasted in Settings replaces the file's, and the owner's
		# daily gemini_config.json rotation replaces an older stored key (installed and source alike).
		if sys.platform == "darwin":
			try:
				from macos.platform import read_keychain_secret

				value = read_keychain_secret()
				if value:
					return value, "macos_keychain"
			except Exception:
				pass
			# macOS credentials are deliberately restricted to the environment or
			# login Keychain.  In particular, a source launch must never fall
			# through to the repository-root Windows gemini_config.json.
			return "", "none"
		config_value, config_time = "", 0.0
		try:
			config_payload = json.loads(gemini_config_path.read_text(encoding="utf-8"))
			config_value = (
				str(config_payload.get("gemini_api_key", "")).strip()
				if isinstance(config_payload, dict)
				else ""
			)
			config_time = gemini_config_path.stat().st_mtime if config_value else 0.0
		except (OSError, ValueError, TypeError):
			pass
		stored, stored_time = windows_gemini_credential()
		# A tie (both save times unknown) keeps the file, as before.
		if stored and (not config_value or stored_time > config_time):
			return stored, "windows_credential"
		if config_value:
			return config_value, "config_file"
		return "", "none"

	def windows_gemini_credential() -> tuple[str, float]:
		"""The key in Credential Manager and when it was saved (seconds since 1970), or ("", 0)."""
		if os.name == "nt":
			try:
				import win32cred

				credential = win32cred.CredRead(
					gemini_credential_target, win32cred.CRED_TYPE_GENERIC, 0
				)
				value = decode_credential_blob(credential.get("CredentialBlob"))
				try:
					written = float(credential["LastWritten"].timestamp())
				except Exception:
					written = 0.0
				return value, written
			except Exception:
				pass
		return "", 0.0

	def save_gemini_api_key(api_key: str) -> None:
		if sys.platform == "darwin":
			from macos.platform import save_keychain_secret

			save_keychain_secret(api_key)
			return
		if os.name != "nt":
			raise RuntimeError("Secure Gemini key storage is unavailable on this platform")
		import win32cred

		# The key as text: pywin32 refuses bytes ("Objects of type 'bytes' can not be converted to
		# Unicode", the owner's office PC, 10 November 2026) and stores text as UTF-16.
		win32cred.CredWrite(
			{
				"Type": win32cred.CRED_TYPE_GENERIC,
				"TargetName": gemini_credential_target,
				"UserName": "CRATOR",
				"CredentialBlob": api_key,
				"Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE,
			},
			0,
		)
		# Read it back: a key Windows keeps differently from what was pasted is never reported as saved.
		stored, _written = windows_gemini_credential()
		if stored != api_key:
			raise RuntimeError("Windows did not keep the key exactly as it was pasted. Paste it again.")

	def delete_gemini_api_key() -> None:
		if sys.platform == "darwin":
			from macos.platform import delete_keychain_secret

			delete_keychain_secret()
			return
		if os.name != "nt":
			return
		try:
			import win32cred

			win32cred.CredDelete(
				gemini_credential_target, win32cred.CRED_TYPE_GENERIC, 0
			)
		except Exception:
			# Deleting a credential that is already absent is idempotent.
			pass

	def resolve_template_path(kind: Optional[str] = None) -> Path:
		kind_normalized = (kind or "").lower()
		if kind_normalized in {"default", "no-marker", "nomarker"}:
			folder = resource_path("templates", "default")
		else:
			folder = resource_path("templates", "main")
		try:
			return template_file(folder)
		except FileNotFoundError:
			return folder / PLAIN_NAME

	def is_single_template_kind(kind: Optional[str] = None) -> bool:
		kind_normalized = (kind or "").lower()
		return kind_normalized in {"", "main", "default", "no-marker", "nomarker"}

	def is_default_template_kind(kind: Optional[str] = None) -> bool:
		return (kind or "").lower() in {"default", "no-marker", "nomarker"}

	def detect_new_omr_dimensions() -> List[int]:
		new_omr_path = resource_path("inputs", "New_OMR.jpg")
		if new_omr_path.exists():
			try:
				from PIL import Image

				with Image.open(new_omr_path) as image:
					return [int(image.width), int(image.height)]
			except Exception:
				pass
		return [2481, 3508]

	def starter_template_json(kind: Optional[str] = None) -> str:
		pre_processors: List[Dict[str, Any]] = []
		if not is_default_template_kind(kind):
			pre_processors = [
				{
					"name": "CropOnMarkers",
					"options": {
						"relativePath": "omr_marker.jpg",
						"sheetToMarkerWidthRatio": 18,
					},
				}
			]
		template = {
			"pageDimensions": detect_new_omr_dimensions(),
			"bubbleDimensions": [40, 40],
			"customLabels": {},
			"fieldBlocks": {},
			"outputColumns": [],
			"preProcessors": pre_processors,
			"emptyValue": "",
		}
		return format_template_json(template)

	def json_atom(value: Any) -> str:
		return json.dumps(value, ensure_ascii=False)

	def is_json_atom(value: Any) -> bool:
		return value is None or isinstance(value, (str, int, float, bool))

	def format_json_value(value: Any, indent: int = 0, key: Optional[str] = None) -> str:
		space = " " * indent
		inner = " " * (indent + 2)

		if isinstance(value, dict):
			if not value:
				return "{}"
			if key == "customLabels":
				lines = ["{"]
				items = list(value.items())
				for index, (child_key, child_value) in enumerate(items):
					lines.append(f"{inner}{json_atom(child_key)}: [")
					for value_index, label in enumerate(child_value):
						suffix = "," if value_index < len(child_value) - 1 else ""
						lines.append(f"{' ' * (indent + 4)}{json_atom(label)}{suffix}")
					lines.append(f"{inner}]" + ("," if index < len(items) - 1 else ""))
					if index < len(items) - 1:
						lines.append("")
				lines.append(f"{space}}}")
				return "\n".join(lines)
			lines = ["{"]
			items = list(value.items())
			for index, (child_key, child_value) in enumerate(items):
				lines.extend(format_json_property(child_key, child_value, indent + 2, index < len(items) - 1))
			lines.append(f"{space}}}")
			return "\n".join(lines)

		if isinstance(value, list):
			if not value:
				return "[]"
			if all(is_json_atom(item) for item in value):
				inline = "[" + ", ".join(json_atom(item) for item in value) + "]"
				if len(value) <= 10 and len(inline) + indent <= 160:
					return inline
				lines = ["["]
				chunk_size = 10
				for start in range(0, len(value), chunk_size):
					chunk = value[start : start + chunk_size]
					suffix = "," if start + chunk_size < len(value) else ""
					lines.append(f"{inner}{', '.join(json_atom(item) for item in chunk)}{suffix}")
				lines.append(f"{space}]")
				return "\n".join(lines)

			lines = ["["]
			for index, item in enumerate(value):
				rendered = format_json_value(item, indent + 2, key).splitlines()
				if index < len(value) - 1:
					rendered[-1] += ","
				lines.extend(rendered)
			lines.append(f"{space}]")
			return "\n".join(lines)

		return json_atom(value)

	def format_json_property(key: str, value: Any, indent: int, comma: bool) -> List[str]:
		space = " " * indent
		rendered = format_json_value(value, indent, key).splitlines()
		lines = [f"{space}{json_atom(key)}: {rendered[0]}"]
		lines.extend(rendered[1:])
		if comma:
			lines[-1] += ","
		return lines

	def format_template_json(template: Dict[str, Any]) -> str:
		lines = ["{"]
		items = list(template.items())
		section_break_after = {"bubbleDimensions", "preProcessors", "fieldBlocks", "outputColumns", "customLabels"}
		for index, (key, value) in enumerate(items):
			is_last = index == len(items) - 1
			lines.extend(format_json_property(key, value, 2, not is_last))
			if not is_last and key in section_break_after:
				lines.append("")
		lines.append("}")
		return "\n".join(lines) + "\n"

	def template_has_field_blocks(template_path: Path) -> bool:
		data = read_template(template_path)
		field_blocks = data.get("fieldBlocks")
		return isinstance(field_blocks, dict) and len(field_blocks) > 0

	def template_has_contact_region(template_path: Path) -> bool:
		data = read_template(template_path)
		region = (data.get("infoExtraction") or {}).get("region") or {}
		try:
			return (
				int(region.get("x", -1)) >= 0
				and int(region.get("y", -1)) >= 0
				and int(region.get("width", 0)) > 0
				and int(region.get("height", 0)) > 0
			)
		except (TypeError, ValueError):
			return False

	def first_image_in_dir(folder: Path) -> Optional[Path]:
		if not folder.exists() or not folder.is_dir():
			return None
		image_suffixes = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}
		for root, directory_names, file_names in os.walk(folder):
			directory_names[:] = sorted(
				name
				for name in directory_names
				if not is_macos_system_directory_name(name)
			)
			for file_name in sorted(file_names):
				if is_macos_metadata_file_name(file_name):
					continue
				path = Path(root) / file_name
				if path.suffix.lower() in image_suffixes and path.name.lower() != "omr_marker.jpg":
					return path
		return None

	def preview_image_path(input_dir_path: Optional[str] = None) -> Path:
		if input_dir_path:
			selected = first_image_in_dir(Path(input_dir_path).expanduser())
			if selected:
				return selected
		new_omr_path = resource_path("inputs", "New_OMR.jpg")
		if new_omr_path.exists():
			return new_omr_path
		inputs_image = first_image_in_dir(resource_path("inputs"))
		if inputs_image:
			return inputs_image
		raise HTTPException(status_code=404, detail="No preview image found. Pick an input folder or add inputs/New_OMR.jpg.")

	def config_for_preview():
		from src.engine.settings import load_settings

		for candidate in (
			resource_path("templates", "config.json"),
			resource_path("inputs", "config.json"),
		):
			if candidate.exists():
				return load_settings(candidate)
		raise HTTPException(status_code=404, detail="No config.json found for template preview.")

	def render_template_preview(content: str, kind: Optional[str], input_dir_path: Optional[str]) -> Dict[str, Any]:
		try:
			json.loads(content)
		except Exception as e:
			raise HTTPException(status_code=400, detail=f"Template JSON is invalid: {e}")

		try:
			import cv2
			from src.engine import SheetTemplate
			from src.engine.imaging import scale_to_height
		except Exception as e:
			raise HTTPException(status_code=500, detail=f"Preview dependencies could not be loaded: {e}")

		image_path = preview_image_path(input_dir_path)
		source_image = cv2.imread(str(image_path), cv2.IMREAD_GRAYSCALE)
		if source_image is None:
			raise HTTPException(status_code=400, detail=f"Could not read preview image: {image_path}")

		warning = None
		try:
			tuning_config = config_for_preview()
			with tempfile.TemporaryDirectory(prefix="crator_template_preview_") as temp_dir_name:
				temp_dir = Path(temp_dir_name)
				temp_template = write_template(temp_dir, json.loads(content), protect=False, serialized=content)
				copy_if_missing(
					temp_dir / "omr_marker.jpg",
					[
						resolve_template_path(kind=kind).parent / "omr_marker.jpg",
						resource_path("templates", "omr_marker.jpg"),
						resource_path("inputs", "omr_marker.jpg"),
					],
				)
				template = SheetTemplate(temp_template, tuning_config)
				straightened = template.straighten(source_image, image_path)
				if straightened is None:
					warning = "Preprocessing failed, so the preview is drawn on the uncropped image."
					processed_image = source_image
				else:
					processed_image = straightened.page
				layout = template.draw_layout(processed_image)
		except HTTPException:
			raise
		except Exception as e:
			raise HTTPException(status_code=400, detail=f"Preview failed: {e}") from None

		height, width = layout.shape[:2]
		max_height = 1600
		if height > max_height:
			layout = scale_to_height(layout, max_height)
			height, width = layout.shape[:2]
		ok, encoded = cv2.imencode(".jpg", layout, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
		if not ok:
			raise HTTPException(status_code=500, detail="Failed to encode template preview image.")
		image_data = base64.b64encode(encoded.tobytes()).decode("ascii")
		return {
			"image": f"data:image/jpeg;base64,{image_data}",
			"imagePath": str(image_path),
			"width": width,
			"height": height,
			"warning": warning,
		}

	def copy_if_missing(target: Path, candidates: List[Path]) -> None:
		if target.exists():
			return
		for candidate in candidates:
			if candidate.exists():
				target.parent.mkdir(parents=True, exist_ok=True)
				shutil.copyfile(str(candidate), str(target))
				return

	def ensure_marker_for_template(template_path: Path) -> None:
		marker_target = template_path.parent / "omr_marker.jpg"
		copy_if_missing(
			marker_target,
			[
				resource_path("templates", "omr_marker.jpg"),
				resource_path("inputs", "omr_marker.jpg"),
			],
		)

	def ensure_editable_template_file(tpl: Path, kind: Optional[str] = None) -> bool:
		if tpl.exists() or not is_single_template_kind(kind=kind):
			return False
		tpl.parent.mkdir(parents=True, exist_ok=True)
		content = starter_template_json(kind)
		write_template(tpl.parent, json.loads(content), serialized=content)
		if not is_default_template_kind(kind):
			ensure_marker_for_template(tpl)
		return True

	# CORS for the hosted UI and local development UI.
	app.add_middleware(
		CORSMiddleware,
		allow_origins=config.allowed_origins,
		allow_credentials=False,
		allow_methods=["*"],
		allow_headers=["*"],
	)

	session_store = InMemorySessionStore()
	jobs = JobManager()
	template_library = TemplateLibrary(resource_path("templates", "library"))
	run_registry = RunRegistry()
	app.state.jobs = jobs
	app.state.template_library = template_library
	app.state.run_registry = run_registry
	processes: Dict[str, Dict[str, Any]] = {}
	processes_lock = threading.Lock()
	compress_jobs: Dict[str, Dict[str, Any]] = {}
	compress_jobs_lock = threading.Lock()
	progress_cache: Dict[str, Dict[str, Any]] = {}
	progress_cache_lock = threading.Lock()
	worker_process_group_options = {}
	if sys.platform == "darwin":
		worker_process_group_options["start_new_session"] = True
	elif os.name == "nt":
		worker_process_group_options.update(creationflags=subprocess.CREATE_NO_WINDOW, stdin=subprocess.DEVNULL)
	shutdown_started = threading.Event()
	shutdown_cleanup_lock = threading.Lock()
	shutdown_cleanup_complete = threading.Event()
	watcher_ready_timeout_seconds = 2.0
	watcher_shutdown_timeout_seconds = 15.0

	def process_record_is_active(proc_info: Optional[Dict[str, Any]]) -> bool:
		if not proc_info:
			return False
		if proc_info.get("state") in {"starting", "running", "finalizing", "stopping"}:
			return True
		for child in (proc_info.get("proc"), proc_info.get("contact_proc")):
			if not child:
				continue
			try:
				if child.poll() is None:
					return True
			except Exception:
				# A process object that cannot be polled must not be replaced by a
				# second run.  Cleanup can still make a best-effort termination.
				return True
		return False

	def request_process_record_stop(proc_info: Dict[str, Any]) -> None:
		proc_info["stop_requested"] = True
		cancel_event = proc_info.get("finalizer_cancel_event")
		if cancel_event:
			cancel_event.set()

	def join_process_record_watcher(
		proc_info: Dict[str, Any],
		deadline: float,
	) -> bool:
		ready_event = proc_info.get("watcher_ready")
		if ready_event and not ready_event.is_set():
			ready_event.wait(
				timeout=max(
					0.0,
					min(watcher_ready_timeout_seconds, deadline - time.monotonic()),
				)
			)
		watcher_thread = proc_info.get("watcher")
		if not watcher_thread or watcher_thread is threading.current_thread():
			return True
		watcher_thread.join(timeout=max(0.0, deadline - time.monotonic()))
		return not watcher_thread.is_alive()

	@app.middleware("http")
	async def reserve_sheet_run(request: Request, call_next):
		"""Atomically reserve a session before a sheet run mutates any files."""
		match = (
			re.fullmatch(r"/session/([^/]+)/run", request.url.path)
			if request.method == "POST"
			else None
		)
		if not match:
			return await call_next(request)

		session_id = match.group(1)
		reservation = object()
		with processes_lock:
			if shutdown_started.is_set():
				return JSONResponse(
					status_code=503,
					content={"detail": "CRATOR is shutting down and cannot start new work."},
				)
			existing = processes.get(session_id)
			if process_record_is_active(existing):
				return JSONResponse(
					status_code=409,
					content={"detail": "Sheet processing is already running for this session."},
				)
			processes[session_id] = {
				"state": "starting",
				"reservation": reservation,
				"proc": None,
				"contact_proc": None,
			}
		request.state.crator_run_reservation = reservation
		try:
			return await call_next(request)
		finally:
			# Validation/startup failures leave the reservation in place.  A
			# successful launch replaces it with the real process record.
			with processes_lock:
				current = processes.get(session_id)
				if current and current.get("reservation") is reservation:
					processes.pop(session_id, None)

	def kill_windows_process_tree(pid: int) -> None:
		"""The generic runner owns a worker-process pool; stop the whole tree."""
		try:
			subprocess.run(
				["taskkill", "/PID", str(int(pid)), "/T", "/F"],
				capture_output=True,
				timeout=10,
				creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
			)
		except Exception:
			pass

	def terminate_child(proc: Any, wait_for_exit: bool = True) -> None:
		if not proc or proc.poll() is not None:
			return

		def signal_process_tree(sig: int) -> None:
			if sys.platform == "darwin":
				# Workers are session leaders on macOS, so this also stops transient
				# descendants such as the Java/Jackcess Access exporter and the
				# generic runner's worker-process pool.
				os.killpg(proc.pid, sig)
			elif os.name == "nt":
				kill_windows_process_tree(proc.pid)
				if proc.poll() is None:
					proc.kill()
			elif sig == signal.SIGTERM:
				proc.terminate()
			else:
				proc.kill()

		try:
			signal_process_tree(signal.SIGTERM)
			if wait_for_exit:
				try:
					proc.wait(timeout=5)
				except subprocess.TimeoutExpired:
					if sys.platform == "darwin":
						signal_process_tree(signal.SIGKILL)
					else:
						proc.kill()
					try:
						proc.wait(timeout=2)
					except subprocess.TimeoutExpired:
						pass
		except Exception:
			pass

	def stop_all_work_for_shutdown() -> None:
		"""Idempotently stop all tracked work before closing the local agent."""
		shutdown_started.set()
		with shutdown_cleanup_lock:
			if shutdown_cleanup_complete.is_set():
				return
			try:
				jobs.cancel_all()
				with compress_jobs_lock:
					compress_jobs_snapshot = list(compress_jobs.values())
					for job in compress_jobs_snapshot:
						if job.get("state") in {"queued", "running", "stopping"}:
							job["state"] = "stopping"
							stop_event = job.get("stop_event")
							if stop_event:
								stop_event.set()

				for job in compress_jobs_snapshot:
					thread = job.get("thread")
					if thread:
						try:
							thread.join(timeout=2)
						except Exception:
							pass
				with processes_lock:
					processes_snapshot = list(processes.values())
					for proc_info in processes_snapshot:
						request_process_record_stop(proc_info)
				for proc_info in processes_snapshot:
					terminate_child(proc_info.get("proc"))
					terminate_child(proc_info.get("contact_proc"))
				watcher_deadline = time.monotonic() + watcher_shutdown_timeout_seconds
				for proc_info in processes_snapshot:
					join_process_record_watcher(proc_info, watcher_deadline)
			finally:
				try:
					close_licence_manager()
				finally:
					shutdown_cleanup_complete.set()

	app.router.add_event_handler("shutdown", stop_all_work_for_shutdown)
	app.state.stop_all_work_for_shutdown = stop_all_work_for_shutdown
	app.state.shutdown_started = shutdown_started

	def stop_session_work(session_id: str, wait_for_exit: bool = True) -> None:
		with compress_jobs_lock:
			compress_job = compress_jobs.get(session_id)
			if compress_job and compress_job.get("state") in {"queued", "running", "stopping"}:
				compress_job["state"] = "stopping"
				stop_event = compress_job.get("stop_event")
				if stop_event:
					stop_event.set()
			else:
				compress_job = None

		if wait_for_exit and compress_job:
			thread = compress_job.get("thread")
			if thread:
				try:
					thread.join(timeout=2)
				except Exception:
					pass
			with compress_jobs_lock:
				current = compress_jobs.get(session_id)
				if current is compress_job and current.get("state") in {"stopped", "done", "error", "stopping"}:
					compress_jobs.pop(session_id, None)

		with processes_lock:
			proc_info = processes.get(session_id)
			if proc_info:
				request_process_record_stop(proc_info)
		if proc_info:
			terminate_child(proc_info.get("proc"), wait_for_exit)
			terminate_child(proc_info.get("contact_proc"), wait_for_exit)
			if wait_for_exit:
				join_process_record_watcher(
					proc_info,
					time.monotonic() + watcher_shutdown_timeout_seconds,
				)

	def exit_after_response() -> None:
		shutdown_started.set()

		def shutdown_worker() -> None:
			time.sleep(0.75)
			stop_all_work_for_shutdown()
			os._exit(0)

		threading.Thread(target=shutdown_worker, daemon=True).start()

	def updater_has_active_work() -> bool:
		if jobs.active():
			return True
		with processes_lock:
			if any(process_record_is_active(proc_info) for proc_info in processes.values()):
				return True
		with compress_jobs_lock:
			return any(
				job.get("state") in {"queued", "running", "stopping"}
				for job in compress_jobs.values()
			)

	app.state.updater_has_active_work = updater_has_active_work

	updater_disabled = os.environ.get("CRATOR_DISABLE_UPDATER") == "1"
	platform_name = "windows" if os.name == "nt" else ("macos" if sys.platform == "darwin" else sys.platform)
	if sys.platform == "darwin" and not updater_disabled:
		update_manager = MacUpdateManager(
			updater_has_active_work, licence_status=lambda: licence_manager().status()
		)
	else:
		update_manager = UpdateManager(
			updater_has_active_work,
			supported=os.name == "nt" and not updater_disabled,
			platform_name=platform_name,
			licence_status=lambda: licence_manager().status(),
		)

	progress_pattern = re.compile(
		r"CRATOR_PROGRESS processed=(\d+) total=(\d+)(?: status=([^\s]+))?(?: file=(.*))?"
	)
	contact_progress_pattern = CONTACT_PROGRESS_PATTERN
	progress_total_pattern = re.compile(r"CRATOR_PROGRESS_TOTAL total=(\d+)")
	stage_pattern = re.compile(r"CRATOR_STAGE status=([^\s]+)(?: message=(.*))?")
	warning_pattern = re.compile(r"^CRATOR_WARNING message=(.*)$", re.MULTILINE)
	total_pattern = re.compile(r"Processing\s+(\d+)\s+files?")
	omr_image_extensions = {".png", ".jpg", ".jpeg", ".tif", ".tiff"}

	def path_is_same_or_inside(path: Path, parent: Path) -> bool:
		try:
			path.resolve().relative_to(parent.resolve())
			return True
		except ValueError:
			return False

	def open_with_default_application(path: Path) -> None:
		"""Open a file/folder without changing the existing Windows behavior."""
		if os.name == "nt":
			os.startfile(str(path))  # type: ignore[attr-defined]
			return
		if sys.platform == "darwin":
			from macos.platform import open_path

			open_path(path)
			return
		raise RuntimeError("Opening files is unsupported on this platform.")

	def pick_folder_with_windows_dialog(title: str) -> str:
		"""Open the platform-native folder picker outside the agent process.

		Tkinter can crash the agent under FastAPI's worker threads with
		`Tcl_AsyncDelete: async handler deleted by the wrong thread`, so the
		picker always runs in a short-lived child process. macOS uses AppleScript;
		Windows keeps its STA PowerShell Common Item Dialog implementation.
		"""
		if sys.platform == "darwin":
			from macos.platform import pick_folder

			return pick_folder(title)
		if os.name != "nt":
			raise RuntimeError("Folder selection is unsupported on this platform.")
		script = WINDOWS_FOLDER_PICKER
		env = os.environ.copy()
		env["CRATOR_PICKER_TITLE"] = title
		creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
		try:
			result = subprocess.run(
				[
					"powershell.exe",
					"-NoProfile",
					"-STA",
					"-ExecutionPolicy",
					"Bypass",
					"-Command",
					script,
				],
				capture_output=True,
				text=True,
				encoding="utf-8",
				errors="replace",
				env=env,
				creationflags=creation_flags,
			)
		except FileNotFoundError as exc:
			raise RuntimeError("PowerShell is required to open the folder picker.") from exc

		if result.returncode != 0:
			error_text = (result.stderr or result.stdout or "").strip()
			raise RuntimeError(error_text or "Windows folder picker failed.")

		lines = [line.strip() for line in result.stdout.splitlines() if line.strip()]
		return lines[-1] if lines else ""

	# Every folder window goes through this: one at a time (agent.folder_window).
	pick_folder = OneFolderWindow(pick_folder_with_windows_dialog)

	def count_omr_input_files(input_dir: Path) -> int:
		# Same discovery rules as the generic runner so the progress total
		# matches the sheets it actually reads.
		from src.generic.runner import discover_sheets

		return len(discover_sheets(input_dir))

	def cleanup_old_session_dirs(max_age_seconds: int = 7 * 24 * 60 * 60) -> None:
		now = time.time()
		base_dir = config.base_work_dir
		try:
			for child in base_dir.iterdir():
				if not child.is_dir():
					continue
				try:
					if now - child.stat().st_mtime > max_age_seconds:
						shutil.rmtree(child, ignore_errors=True)
				except OSError:
					continue
		except OSError:
			pass

	def path_stays_inside(path: Path, parent: Path) -> bool:
		try:
			path.resolve().relative_to(parent.resolve())
			return True
		except ValueError:
			return False

	def looks_like_crator_generated_dir(path: Path) -> bool:
		name = path.name.lower()
		try:
			child_names = {child.name.lower() for child in path.iterdir()}
		except OSError:
			return False
		if name == "results":
			return any(child.startswith("results_") and child.endswith(".csv") for child in child_names)
		if name == "manual":
			return bool(child_names.intersection({"errorfiles", "multimarkedfiles", "errorfiles.csv", "multimarkedfiles.csv"}))
		if name == "checkedomrs":
			return bool(child_names.intersection({"stack", "_multi_"}))
		if name == "evaluation":
			return not child_names or all(child.endswith(".csv") for child in child_names)
		return False

	def cleanup_previous_run_artifacts(output_dir: Path) -> None:
		output_root = output_dir.resolve()
		generated_names = {"results", "manual", "checkedomrs", "evaluation"}
		for root, dir_names, _ in os.walk(output_root, topdown=False):
			for dir_name in list(dir_names):
				if dir_name.lower() not in generated_names:
					continue
				candidate = Path(root) / dir_name
				if candidate.is_symlink() or not path_stays_inside(candidate, output_root):
					continue
				if not looks_like_crator_generated_dir(candidate):
					continue
				shutil.rmtree(candidate, ignore_errors=True)

	def is_output_artifact(path: Path) -> bool:
		return path.suffix.lower() in {".csv", ".xlsx", ".xls", ".accdb"} or path.name.endswith(
			"_ACCESS_EXPORT_WARNING.txt"
		)

	def output_artifact_signature(path: Path) -> tuple[int, int, int, int]:
		stat = path.stat()
		return (
			int(stat.st_size),
			int(stat.st_mtime_ns),
			int(stat.st_ctime_ns),
			int(getattr(stat, "st_ino", 0)),
		)

	def snapshot_files(paths: List[Path]) -> Dict[str, tuple[int, int, int, int]]:
		"""``snapshot_output_artifacts`` of these files (those that exist)."""
		snapshot: Dict[str, tuple[int, int, int, int]] = {}
		for path in paths:
			try:
				if path.is_file():
					snapshot[os.path.normcase(str(path.resolve()))] = output_artifact_signature(path)
			except OSError:
				continue
		return snapshot

	def snapshot_output_artifacts(output_dir: Path) -> Dict[str, tuple[int, int, int, int]]:
		snapshot: Dict[str, tuple[int, int, int, int]] = {}
		if not output_dir.is_dir():
			return snapshot
		try:
			for path in output_dir.rglob("*"):
				if not path.is_file() or not is_output_artifact(path):
					continue
				try:
					snapshot[os.path.normcase(str(path.resolve()))] = output_artifact_signature(path)
				except OSError:
					continue
		except OSError:
			pass
		return snapshot

	cleanup_old_session_dirs()

	def read_run_progress(log_path: Path, force_done: bool = False) -> Dict[str, Any]:
		processed = 0
		total = 0
		total_override = 0
		item_status = ""
		item_file = ""
		stage = ""
		stage_message = ""
		try:
			stat = log_path.stat()
			cache_signature = (stat.st_mtime_ns, stat.st_size, bool(force_done))
		except OSError:
			cache_signature = (0, 0, bool(force_done))
		cache_key = str(log_path.resolve())
		with progress_cache_lock:
			cached = progress_cache.get(cache_key)
			if cached and cached.get("signature") == cache_signature:
				return dict(cached["progress"])

		try:
			text = log_path.read_text(encoding="utf-8", errors="ignore")
		except Exception:
			text = ""

		for match in progress_total_pattern.finditer(text):
			total_override = int(match.group(1))

		group_completed = 0
		current_group_processed = 0
		current_group_total = 0
		seen_group = False
		for match in progress_pattern.finditer(text):
			match_processed = int(match.group(1))
			match_total = int(match.group(2))
			match_status = match.group(3) or ""
			match_file = (match.group(4) or "").strip()
			if total_override > 0:
				is_group_start = match_status == "start" or (
					match_processed == 0 and match_total > 0
				)
				if is_group_start:
					if seen_group:
						group_completed += current_group_total or current_group_processed
					seen_group = True
					current_group_processed = match_processed
					current_group_total = match_total
				else:
					if not seen_group:
						seen_group = True
					current_group_processed = max(current_group_processed, match_processed)
					current_group_total = match_total or current_group_total
			if match_total > 0:
				processed = match_processed
				total = match_total
			if match_status:
				item_status = match_status
			if match_file:
				item_file = match_file

		if total_override > 0:
			total = total_override
			processed = group_completed + current_group_processed

		for match in stage_pattern.finditer(text):
			stage = match.group(1)
			stage_message = (match.group(2) or "").strip()

		if total == 0:
			total_match = total_pattern.search(text)
			if total_match:
				total = int(total_match.group(1))

		if force_done and total > 0:
			processed = max(processed, total)

		processed = max(0, min(processed, total)) if total > 0 else max(0, processed)
		remaining = max(total - processed, 0) if total > 0 else 0
		percent = round((processed / total) * 100, 1) if total > 0 else 0
		if (
			not force_done
			and total > 0
			and processed >= total
			and stage in {"extracting_contact_info", "merging_csv", "creating_access", "access_done", "access_warning", "cleaning_outputs"}
		):
			percent = min(percent, 99)
		progress = {
			"processed": processed,
			"total": total,
			"remaining": remaining,
			"percent": percent,
			"status": item_status,
			"file": item_file,
			"stage": stage,
			"message": stage_message,
		}
		with progress_cache_lock:
			progress_cache[cache_key] = {"signature": cache_signature, "progress": dict(progress)}
		return progress

	def read_run_warnings(log_path: Path) -> List[str]:
		"""Warnings the worker printed, such as a result file kept because it was open (inspection E4)."""
		try:
			text = Path(log_path).read_text(encoding="utf-8", errors="replace")
		except OSError:
			return []
		return list(dict.fromkeys(match.group(1).strip() for match in warning_pattern.finditer(text)))

	def attach_progress(session_id: str, status: Dict[str, Any], force_done: bool = False) -> Dict[str, Any]:
		info = session_store.get(session_id)
		if not info:
			return status
		log_path = info.working_dir / "run.log"
		is_done = force_done or status.get("omrState") == "done" or (
			status.get("state") == "done" and status.get("mode") != "contact_only"
		)
		status["progress"] = read_run_progress(log_path, force_done=is_done)
		contact_processed = 0
		contact_total = 0
		contact_failed = 0
		contact_status = ""
		contact_log_path = info.working_dir / "contact_run.log"
		progress_source = contact_log_path if contact_log_path.exists() else log_path
		try:
			log_text = progress_source.read_text(encoding="utf-8", errors="ignore")
		except Exception:
			log_text = ""
		for match in contact_progress_pattern.finditer(log_text):
			contact_processed = int(match.group(1))
			contact_total = int(match.group(2))
			contact_failed = int(match.group(3))
			contact_status = match.group(4) or contact_status
		if status.get("contactState") == "done" and contact_total > 0:
			contact_processed = max(contact_processed, contact_total)
		contact_processed = (
			max(0, min(contact_processed, contact_total))
			if contact_total > 0
			else max(0, contact_processed)
		)
		status["contactProgress"] = {
			"enabled": contact_total > 0,
			"processed": contact_processed,
			"total": contact_total,
			"remaining": max(contact_total - contact_processed, 0),
			"percent": round((contact_processed / contact_total) * 100, 1)
			if contact_total > 0
			else 0,
			"failed": contact_failed,
			"status": contact_status,
			"device": hw_device_message(log_text),
		}
		return status

	def default_compress_output_dir(output_dir_name: Optional[str] = None) -> Path:
		downloads = Path(os.path.join(os.path.expanduser("~"), "Downloads")).resolve()
		return downloads / (output_dir_name or "CRATOR-Compressed-JPG")

	def default_omr_output_dir(output_dir_name: Optional[str] = None) -> Path:
		downloads = Path(os.path.join(os.path.expanduser("~"), "Downloads")).resolve()
		return downloads / (output_dir_name or "CRATOR-Outputs")

	def normalize_output_open_target(path: Path) -> Path:
		if path.exists() and path.is_file():
			return path.parent
		return path

	def allowed_output_roots(session_id: str, info) -> List[Path]:
		roots = [
			default_omr_output_dir(),
			default_compress_output_dir(),
		]
		for candidate in (info.selected_output_dir, info.selected_compress_output_dir, info.last_output_dir):
			if candidate:
				roots.append(Path(candidate))
		with processes_lock:
			proc_info = processes.get(session_id)
			if proc_info and proc_info.get("outputs_dir"):
				roots.append(Path(proc_info["outputs_dir"]))  # type: ignore[arg-type]
			if proc_info and proc_info.get("output_root"):
				roots.append(Path(proc_info["output_root"]))  # type: ignore[arg-type]
		with compress_jobs_lock:
			compress_job = compress_jobs.get(session_id)
			if compress_job and compress_job.get("outputPath"):
				roots.append(Path(compress_job["outputPath"]))
		return roots

	def output_path_is_allowed(session_id: str, info, output_dir: Path) -> bool:
		output_dir = normalize_output_open_target(output_dir)
		for root in allowed_output_roots(session_id, info):
			try:
				resolved_output = output_dir.resolve()
				resolved_root = Path(root).resolve()
			except OSError:
				continue
			if resolved_output == resolved_root or path_is_same_or_inside(resolved_output, resolved_root):
				return True
		return False

	def public_compress_status(
		job: Optional[Dict[str, Any]],
		include_logs: bool = True,
	) -> Dict[str, Any]:
		if not job:
			return {
				"state": "idle",
				"progress": {"processed": 0, "total": 0, "remaining": 0, "percent": 0},
				"messages": [],
				"errors": [],
			}
		total = int(job.get("total", 0))
		processed = int(job.get("processed", 0))
		remaining = max(total - processed, 0) if total > 0 else 0
		percent = round((processed / total) * 100, 1) if total > 0 else 0
		messages = list(job.get("messages", []))
		errors = list(job.get("errors", []))
		return {
			"state": job.get("state", "idle"),
			"inputPath": job.get("inputPath"),
			"outputPath": job.get("outputPath"),
			"workers": job.get("workers"),
			"progress": {
				"processed": processed,
				"total": total,
				"remaining": remaining,
				"percent": percent,
			},
			"messages": messages[-80:] if include_logs else [],
			# Keep one structured error available to the always-visible error notice;
			# the rest are fetched only through the bounded recent-log endpoint.
			"errors": errors[-80:] if include_logs else errors[-1:],
		}

	def compress_only_workers() -> int:
		"""JPG compression with no sheets being read (Process, compress only): every processor but one, at most 8."""
		return max(1, min(8, (os.cpu_count() or 2) - 1))

	def run_compressor_job(
		session_id: str,
		source_dir: Path,
		dest_dir: Path,
		stop_event: threading.Event,
		workers: Optional[int] = None,
		loose_into: Optional[str] = None,
		under: Optional[str] = None,
	) -> None:
		with compress_jobs_lock:
			job = compress_jobs.get(session_id)
			if not job:
				return
			job["state"] = "running"
			job["messages"].append("Scanning for TIFF/JPEG files...")

		try:
			scan_errors: List[str] = []
			tasks = get_compression_tasks(source_dir, dest_dir, scan_errors=scan_errors, loose_into=loose_into, under=under)
		except Exception as e:
			with compress_jobs_lock:
				job = compress_jobs.get(session_id)
				if job:
					job["state"] = "error"
					job["errors"].append(f"Failed to scan input folder: {e}")
			return

		with compress_jobs_lock:
			job = compress_jobs.get(session_id)
			if not job:
				return
			job["total"] = len(tasks)
			job["messages"].append(f"Found {len(tasks)} image(s) to compress.")
			for scan_error in scan_errors[:20]:
				job["errors"].append(f"Scan warning: {scan_error}")
			if len(tasks) == 0:
				job["state"] = "error" if scan_errors else "done"
				return

		# Beside a batch being read: the workers the CPU budget keeps for JPG work (cpu_budget.jpg_worker_reserve);
		# alone: compress_only_workers(); from an older client: four, as before.
		wanted = workers if workers else min(4, max(1, os.cpu_count() or 4))
		max_workers = max(1, min(int(wanted), len(tasks)))
		task_iter = iter(tasks)
		pending = set()

		def submit_next(executor: ThreadPoolExecutor) -> bool:
			if stop_event.is_set():
				return False
			try:
				task = next(task_iter)
			except StopIteration:
				return False
			pending.add(
				executor.submit(
					compress_image_file,
					task[0],
					task[1],
					stop_event,
				)
			)
			return True

		def record_completed_future(future) -> None:
			error_text = None
			try:
				future.result()
			except InterruptedError:
				if stop_event.is_set():
					return  # an image left half-way by Stop is neither done nor an error
				error_text = "JPG compression was interrupted"
			except Exception as e:
				error_text = str(e)

			with compress_jobs_lock:
				job = compress_jobs.get(session_id)
				if not job:
					return
				job["processed"] += 1
				if error_text:
					job["errors"].append(error_text)
				else:
					job["messages"].append(
						f"Compressed {job['processed']} of {job['total']} image(s)."
					)

		try:
			with ThreadPoolExecutor(max_workers=max_workers) as executor:
				for _ in range(max_workers):
					if not submit_next(executor):
						break

				while pending:
					done, pending = wait(pending, timeout=0.25, return_when=FIRST_COMPLETED)
					for future in done:
						record_completed_future(future)

						while len(pending) < max_workers and submit_next(executor):
							pass
					if stop_event.is_set():
						for future in pending:
							future.cancel()
						break

			for future in list(pending):
				if future.cancelled():
					continue
				if future.done():
					record_completed_future(future)

			with compress_jobs_lock:
				job = compress_jobs.get(session_id)
				if not job:
					return
				if stop_event.is_set():
					job["state"] = "stopped"
					job["messages"].append("JPG compression stopped.")
				elif job.get("errors"):
					job["state"] = "error"
				else:
					job["state"] = "done"
					job["messages"].append("Compression completed.")
		except Exception as e:
			with compress_jobs_lock:
				job = compress_jobs.get(session_id)
				if job:
					job["state"] = "error"
					job["errors"].append(str(e))

	# Serve UI files if they exist (for offline/local use)
	ui_dir = None
	if paths.packaged:
		# When running as EXE, look for ui/ in the package resource root.
		candidate = project_root / "ui"
		if candidate.exists() and (candidate / "index.html").exists():
			ui_dir = candidate
	else:
		# When running from source, check if web/dist exists
		candidate = project_root / "web" / "dist"
		if candidate.exists() and (candidate / "index.html").exists():
			ui_dir = candidate

	if ui_dir:
		# Mount static files (assets, etc.) with cache control
		app.mount("/assets", StaticFiles(directory=str(ui_dir / "assets")), name="assets")
		
		# Serve index.html for root and all other routes (SPA fallback)
		# Add cache-busting headers to prevent stale UI
		@app.get("/")
		def root():
			response = FileResponse(str(ui_dir / "index.html"))
			response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
			response.headers["Pragma"] = "no-cache"
			response.headers["Expires"] = "0"
			return response

		@app.get("/icon.png")
		def icon_png():
			icon_path = ui_dir / "icon.png"
			if not icon_path.exists():
				raise HTTPException(status_code=404, detail="icon.png not found")
			return FileResponse(str(icon_path))

		@app.get("/icon.ico")
		def icon_ico():
			icon_path = ui_dir / "icon.ico"
			if not icon_path.exists():
				raise HTTPException(status_code=404, detail="icon.ico not found")
			return FileResponse(str(icon_path))

		@app.get("/logo.png")
		def logo_png():
			logo_path = ui_dir / "logo.png"
			if not logo_path.exists():
				raise HTTPException(status_code=404, detail="logo.png not found")
			return FileResponse(str(logo_path))
	else:
		# No UI found, return API info
		@app.get("/")
		def root():
			return {"service": "CRATOR Local Agent", "health": "/health", "ui": "not found"}

	# The browser tab this agent opens when started (agent.run_server): a tab about to open, and when it
	# opened. A second start of CRATOR reads it and does not open another one (owner, 10 November 2026).
	app.state.browser = {"pending": False, "openedAt": None}
	app.state.browser_lock = threading.Lock()

	@app.post("/browser/claim")
	def claim_browser_tab():
		"""Another start of CRATOR (a click on its icon) asks whether to open a tab: yes, unless this agent is
		opening one or one was opened in the last RECENT_TAB_SECONDS (a double click). A yes counts as a tab
		opened now, so two clicks at the same moment open one tab."""
		with app.state.browser_lock:
			browser = app.state.browser
			now = time.time()
			opened = browser.get("openedAt")
			if browser.get("pending") or (isinstance(opened, (int, float)) and opened >= now - RECENT_TAB_SECONDS):
				return {"open": False}
			browser["openedAt"] = now
			return {"open": True}

	@app.get("/health")
	def health():
		browser = app.state.browser
		return {"status": "ok", "appId": APP_ID, "version": APP_VERSION, "build": BUILD_ID,
		        "integrity": app.state.integrity.state, "nonce": os.environ.get("CRATOR_UPDATE_NONCE", ""),
		        "pid": os.getpid(), "browser": {"pending": bool(browser.get("pending")), "openedAt": browser.get("openedAt")}}

	@app.get("/gemini/settings")
	def get_gemini_settings():
		api_key, source = get_gemini_api_key()
		return {
			"configured": bool(api_key),
			"source": source,
			"model": "gemini-3.1-flash-lite",
			# Where the Windows build reads the key (Settings shows it); macOS uses the Keychain.
			"configPath": None if sys.platform == "darwin" else str(gemini_config_path),
		}

	@app.put("/gemini/settings")
	async def put_gemini_settings(request: Request):
		body = await request.json()
		api_key = str(body.get("apiKey", "")).strip() if isinstance(body, dict) else ""
		if len(api_key) < 16 or len(api_key) > 512 or any(ch.isspace() for ch in api_key):
			raise HTTPException(status_code=400, detail="Enter a valid Gemini API key.")
		try:
			save_gemini_api_key(api_key)
		except Exception as exc:
			raise HTTPException(
				status_code=500,
				detail=f"Could not store the Gemini API key securely: {exc}",
			) from exc
		return {
			"configured": True,
			"source": "macos_keychain" if sys.platform == "darwin" else "windows_credential",
			"model": "gemini-3.1-flash-lite",
		}

	@app.delete("/gemini/settings")
	def remove_gemini_settings():
		try:
			delete_gemini_api_key()
		except Exception as exc:
			raise HTTPException(
				status_code=500,
				detail=f"Could not remove the Gemini API key securely: {exc}",
			) from exc
		api_key, source = get_gemini_api_key()
		return {
			"configured": bool(api_key),
			"source": source,
			"model": "gemini-3.1-flash-lite",
		}

	@app.post("/shutdown")
	def shutdown():
		exit_after_response()
		return {"ok": True, "message": "CRATOR is closing."}

	@app.get("/updater/status")
	def updater_status():
		return update_manager.status()

	@app.put("/updater/settings")
	def updater_settings(body: dict):
		if set(body) != {"disableUpdates"} or type(body["disableUpdates"]) is not bool:
			raise HTTPException(status_code=400, detail="Choose whether IT staff manage updates.")
		try:
			return update_manager.save_settings(body["disableUpdates"])
		except UpdateError as exc:
			raise HTTPException(status_code=400, detail=str(exc)) from None

	@app.post("/updater/check")
	def updater_check():
		try:
			return update_manager.check()
		except UpdateError as exc:
			raise HTTPException(
				status_code=409 if updater_has_active_work() else 400,
				detail=str(exc),
			) from None

	@app.post("/updater/install")
	def updater_install():
		try:
			install_root = Path(sys.executable).resolve().parent
			result = update_manager.prepare_and_launch(
				install_root,
				str(AgentConfig.host),  # type: ignore[attr-defined]
				int(AgentConfig.port),  # type: ignore[attr-defined]
			)
		except UpdateError as exc:
			raise HTTPException(
				status_code=409 if updater_has_active_work() else 400,
				detail=str(exc),
			) from None
		# Windows launches a detached replacement helper and must exit. The Mac
		# assisted updater only downloads and opens a verified ZIP, leaving the
		# current known-good app running until the user replaces it.
		if result.get("started"):
			exit_after_response()
		return result

	@app.get("/system/paths")
	def system_paths(
		geminiEnabled: bool = False,
		jpgEnabled: bool = False,
		offlineHandwriting: bool = False,
	):
		downloads = Path(os.path.join(os.path.expanduser("~"), "Downloads")).resolve()
		budget = calculate_cpu_budget(
			gemini_enabled=geminiEnabled,
			jpg_enabled=jpgEnabled,
			offline_handwriting=offlineHandwriting,
		)
		platform_name = "windows" if os.name == "nt" else ("macos" if sys.platform == "darwin" else sys.platform)
		return {
			"downloadsPath": str(downloads),
			"defaultOmrOutputPath": str(default_omr_output_dir()),
			"defaultCompressOutputPath": str(default_compress_output_dir()),
			"pathSeparator": os.sep,
			"platform": platform_name,
			# What POST /session/{id}/run understands beyond the original contract (a newer
			# published UI must not rely on an older agent for these).
			# "handwritingTemplate": handwritingEngine takes "template" (each box as set in the template).
			# "aiUnsureAfter": after a batch read offline, its unsure handwriting is sent to AI.
			# "aiBatch": ... or every sheet's AI boxes in a Google batch (aiAfter=batch); "runLabel": a batch's name.
			# "bundleLayout": batches named after their bundles, in the output folder's CSV, Excel and Access folders
			# (GET /api/batches/plan); "processCompress": JPG copies with the run (compressJpg) or alone
			# (compress/start bundleLayout) into its Compressed Files folder (SilverZone, 11 November 2026).
			"features": ["handwritingEngine", "handwritingTemplate", "newFolderPerRun", "aiUnsureAfter", "aiBatch", "runLabel",
			             "bundleLayout", "processCompress"],
			"jpgOnlyWorkers": compress_only_workers(),
			**budget.as_dict(),
		}

	@app.get("/sessions/active")
	def list_active_sessions():
		"""List all sessions that have active runs (running or queued)"""
		active = []
		for info in session_store.list():
			session_id = info.session_id
			active_state = None
			omr_state = None
			contact_state = None
			mode = None
			compress_state = None
			omr_input_path = None
			compress_input_path = None
			status_file = info.working_dir / "status.json"
			if status_file.exists():
				try:
					status = json.loads(status_file.read_text(encoding="utf-8"))
					if status.get("state") in ("running", "queued"):
						mode = status.get("mode")
						omr_state = status.get("omrState", status.get("state"))
						contact_state = status.get("contactState")
						active_state = status.get("state")
				except Exception:
					pass
			with processes_lock:
				proc_info = processes.get(session_id)
				if proc_info and proc_info.get("input_dir"):
					omr_input_path = proc_info.get("input_dir")
					mode = proc_info.get("mode", mode)
			with compress_jobs_lock:
				compress_job = compress_jobs.get(session_id)
				if compress_job and compress_job.get("state") in {"queued", "running", "stopping"}:
					compress_state = compress_job.get("state")
					active_state = active_state or compress_state
					compress_input_path = compress_job.get("inputPath")
					if not info.selected_input_dir and compress_job.get("inputPath"):
						info.selected_input_dir = Path(compress_job["inputPath"])
			if active_state:
				output_path = info.selected_output_dir or info.last_output_dir
				active.append({
					"sessionId": session_id,
					"state": active_state,
					"omrState": omr_state,
					"contactState": contact_state,
					"mode": mode,
					"numThreads": proc_info.get("num_threads") if proc_info else None,
					"infoThreads": proc_info.get("info_threads") if proc_info else None,
					"startedAt": proc_info.get("started_at") if proc_info else None,
					"compressState": compress_state,
					"inputPath": str(info.selected_input_dir) if info.selected_input_dir else None,
					"omrInputPath": str(omr_input_path) if omr_input_path else None,
					"compressInputPath": str(compress_input_path) if compress_input_path else None,
					"outputPath": str(output_path) if output_path else None,
				})
		return {"sessions": active}

	@app.post("/session")
	def create_session():
		info = session_store.create(config.base_work_dir)
		return {"sessionId": info.session_id}

	@app.get("/session/{session_id}")
	def get_session(session_id: str):
		info = session_store.get(session_id)
		if not info:
			raise HTTPException(status_code=404, detail="Session not found")
		return {"sessionId": info.session_id, "workingDir": str(info.working_dir)}

	@app.delete("/session/{session_id}")
	def delete_session(session_id: str):
		try:
			stop_session_work(session_id, wait_for_exit=True)
		except Exception as e:
			raise HTTPException(status_code=500, detail=f"Failed to stop active session work: {e}")
		ok = session_store.delete(session_id)
		if not ok:
			raise HTTPException(status_code=404, detail="Session not found")
		return {"ok": True}

	@app.post("/session/{session_id}/pick_input_dir")
	def pick_input_dir(session_id: str):
		info = session_store.get(session_id)
		if not info:
			raise HTTPException(status_code=404, detail="Session not found")
		try:
			path = pick_folder("Select input folder")
		except FolderWindowOpen as e:
			raise HTTPException(status_code=409, detail=str(e))
		except Exception as e:
			raise HTTPException(status_code=500, detail=f"Failed to open dialog: {e}")
		if not path:
			raise HTTPException(status_code=400, detail="No folder selected")
		info.selected_input_dir = Path(path)
		return {"ok": True, "path": str(info.selected_input_dir)}

	@app.post("/session/{session_id}/pick_output_dir")
	def pick_output_dir(session_id: str, purpose: str = "omr"):
		info = session_store.get(session_id)
		if not info:
			raise HTTPException(status_code=404, detail="Session not found")
		try:
			path = pick_folder("Select output folder")
		except FolderWindowOpen as e:
			raise HTTPException(status_code=409, detail=str(e))
		except Exception as e:
			raise HTTPException(status_code=500, detail=f"Failed to open dialog: {e}")
		if not path:
			raise HTTPException(status_code=400, detail="No folder selected")
		selected = Path(path)
		if purpose == "jpg":
			info.selected_compress_output_dir = selected
		else:
			info.selected_output_dir = selected
		return {"ok": True, "path": str(selected)}

	@app.post("/session/{session_id}/file_match/run")
	def run_file_match(
		session_id: str,
		inputDirPath: Optional[str] = Form(default=None),
	):
		info = session_store.get(session_id)
		if not info:
			raise HTTPException(status_code=404, detail="Session not found")
		inputs_dir = Path(inputDirPath) if inputDirPath else info.selected_input_dir
		if not inputs_dir:
			raise HTTPException(status_code=400, detail="No input folder selected.")
		try:
			result = analyze_folder_file_match(Path(inputs_dir))
		except Exception as e:
			raise HTTPException(status_code=400, detail=str(e)) from None
		return result

	@app.post("/session/{session_id}/compress/start")
	def start_compression(
		session_id: str,
		inputDirPath: Optional[str] = Form(default=None),
		outputDirPath: Optional[str] = Form(default=None),
		outputDirName: Optional[str] = Form(default=None),
		bundleLayout: bool = Form(default=False),
	):
		info = session_store.get(session_id)
		if not info:
			raise HTTPException(status_code=404, detail="Session not found")

		inputs_dir = Path(inputDirPath) if inputDirPath else info.selected_input_dir
		if not inputs_dir:
			raise HTTPException(status_code=400, detail="No input folder selected.")
		if not Path(inputs_dir).exists() or not Path(inputs_dir).is_dir():
			raise HTTPException(status_code=400, detail=f"Input folder does not exist: {inputs_dir}")

		workers: Optional[int] = None
		layout: Dict[str, str] = {}
		if bundleLayout:
			# Process, compress only (SilverZone, 11 November 2026): <output folder>/Compressed Files, one
			# folder per bundle (a scans folder that is a bundle itself: every copy under its name; bundles.copies_layout).
			if not outputDirPath:
				raise HTTPException(status_code=400, detail="Choose the output folder first.")
			root = Path(outputDirPath)
			if not root.is_absolute():
				raise HTTPException(status_code=400, detail="Choose a full output folder path (for example D:\\Results\\Exam).")
			from src.generic.result_files import output_folder_problem

			folder_problem = output_folder_problem(root)
			if folder_problem:
				raise HTTPException(status_code=400, detail=folder_problem)
			outputs_dir = compressed_folder(root)
			workers = compress_only_workers()
			from src.generic.bundles import copies_layout

			layout = copies_layout(Path(inputs_dir))
			info.selected_output_dir = root
		else:
			outputs_dir = Path(outputDirPath) if outputDirPath else default_compress_output_dir(outputDirName)
		refuse_compression_folders(Path(inputs_dir), outputs_dir, check_inside=bundleLayout)
		outputs_dir.mkdir(parents=True, exist_ok=True)
		info.selected_input_dir = Path(inputs_dir)
		with compress_jobs_lock:
			if compression_active(session_id):
				raise HTTPException(status_code=409, detail="JPG compression is already running.")
		return public_compress_status(begin_compression(session_id, Path(inputs_dir), outputs_dir, workers, **layout))

	def compression_active(session_id: str) -> bool:
		"""Whether this session's JPG compression is still going (call with compress_jobs_lock held)."""
		existing = compress_jobs.get(session_id)
		return bool(existing and existing.get("state") in {"queued", "running", "stopping"})

	def refuse_compression_folders(inputs_dir: Path, outputs_dir: Path, check_inside: bool = True) -> None:
		if path_is_same_or_inside(outputs_dir, inputs_dir):
			raise HTTPException(status_code=400, detail="JPG output folder cannot be the input folder or inside the input folder.")
		if check_inside and path_is_same_or_inside(inputs_dir, outputs_dir):
			raise HTTPException(
				status_code=400,
				detail=f"The scans folder is inside \u201c{outputs_dir.name}\u201d, where the JPGs are saved: choose the folder with the original scans.",
			)

	def begin_compression(
		session_id: str,
		inputs_dir: Path,
		outputs_dir: Path,
		workers: Optional[int] = None,
		loose_into: Optional[str] = None,
		under: Optional[str] = None,
		done_marker: Optional[Path] = None,
	) -> Dict[str, Any]:
		"""Start this session's JPG compression job (409 while one is going). ``loose_into`` / ``under``: where the
		copies go in Compressed Files (``bundles.copies_layout``). ``done_marker``: written when the job ends, however
		it ends (the run's handwriting reader then takes the JPG workers' processors too, ADR-059)."""
		with compress_jobs_lock:
			if compression_active(session_id):
				raise HTTPException(status_code=409, detail="JPG compression is already running.")
			stop_event = threading.Event()
			job = {
				"state": "queued",
				"inputPath": str(inputs_dir),
				"outputPath": str(outputs_dir),
				"processed": 0,
				"total": 0,
				"workers": workers,
				"messages": deque(maxlen=COMPRESS_LOG_HISTORY_LINES),
				"errors": deque(maxlen=COMPRESS_LOG_HISTORY_LINES),
				"stop_event": stop_event,
			}
			compress_jobs[session_id] = job

		def compress_then_mark(*args) -> None:
			try:
				run_compressor_job(*args)
			finally:
				if done_marker is not None:
					mark_done(done_marker)

		thread = threading.Thread(
			target=compress_then_mark,
			args=(session_id, Path(inputs_dir), outputs_dir, stop_event, workers, loose_into, under),
			daemon=True,
		)
		job["thread"] = thread
		thread.start()
		return job

	@app.get("/session/{session_id}/compress/status")
	def get_compression_status(session_id: str, includeLogs: bool = True):
		info = session_store.get(session_id)
		if not info:
			raise HTTPException(status_code=404, detail="Session not found")
		with compress_jobs_lock:
			job = compress_jobs.get(session_id)
			return public_compress_status(job, include_logs=includeLogs)

	@app.post("/session/{session_id}/compress/stop")
	def stop_compression(session_id: str):
		info = session_store.get(session_id)
		if not info:
			raise HTTPException(status_code=404, detail="Session not found")
		with compress_jobs_lock:
			job = compress_jobs.get(session_id)
			if not job or job.get("state") not in {"queued", "running"}:
				return public_compress_status(job)
			job["state"] = "stopping"
			job["messages"].append("Stop requested for JPG compression.")
			stop_event = job.get("stop_event")
			if stop_event:
				stop_event.set()
			return public_compress_status(job)

	@app.post("/session/{session_id}/stop")
	def stop_run(session_id: str):
		info = session_store.get(session_id)
		if not info:
			raise HTTPException(status_code=404, detail="Session not found")
		with processes_lock:
			proc_info = processes.get(session_id)
			if proc_info:
				request_process_record_stop(proc_info)
		if not proc_info:
			try:
				status = json.loads(
					(info.working_dir / "status.json").read_text(encoding="utf-8")
				)
				if status.get("state") in {"done", "error", "stopped"}:
					return attach_progress(session_id, status)
			except Exception:
				pass
			return attach_progress(session_id, {"state": "idle"})
		terminate_child(proc_info.get("proc"), wait_for_exit=False)
		terminate_child(proc_info.get("contact_proc"), wait_for_exit=False)
		mode = proc_info.get("mode")
		status = attach_progress(session_id, {
			"state": "stopped", "mode": mode,
			"omrState": None if mode == "contact_only" else "stopped",
			"contactState": (
				"stopped"
				if mode == "contact_only" or proc_info.get("contact_proc")
				else None
			),
		})
		return status

	@app.post("/session/{session_id}/contact/stop")
	def stop_contact_run(session_id: str):
		info = session_store.get(session_id)
		if not info:
			raise HTTPException(status_code=404, detail="Session not found")
		with processes_lock:
			proc_info = processes.get(session_id)
			if not proc_info or not proc_info.get("contact_proc"):
				return attach_progress(session_id, {"state": "idle", "contactState": "idle"})
			proc_info["contact_stop_requested"] = True
			contact_proc = proc_info.get("contact_proc")
		terminate_child(contact_proc, wait_for_exit=False)
		try:
			status = json.loads((info.working_dir / "status.json").read_text(encoding="utf-8"))
		except Exception:
			status = {"state": "running", "mode": "combined", "omrState": "running"}
		status["contactState"] = "stopping"
		status["warnings"] = ["Handwriting stop requested; sheets already read are kept and the rest left blank."]
		(info.working_dir / "status.json").write_text(json.dumps(status), encoding="utf-8")
		return attach_progress(session_id, status)

	def require_template_export():
		if licensing_enforced() and licence_manager().status()["type"] == "demo":
			from src.licensing.client import LicenceError

			raise LicenceError("template_export_demo")

	@app.post("/session/{session_id}/open_template")
	def open_template(
		session_id: str,
		kind: Optional[str] = Form(default=None),
	):
		require_template_export()
		tpl = resolve_template_path(kind=kind)
		created = ensure_editable_template_file(tpl, kind=kind)
		if created:
			tpl = resolve_template_path(kind=kind)
		if not tpl.exists():
			raise HTTPException(status_code=404, detail=f"Template not found at {tpl}")
		try:
			open_with_default_application(tpl)
		except Exception as e:
			raise HTTPException(status_code=500, detail=f"Failed to open template: {e}")
		return {"ok": True, "path": str(tpl), "created": created}

	@app.get("/templates")
	def get_template(kind: Optional[str] = None):
		require_template_export()
		tpl = resolve_template_path(kind=kind)
		if not tpl.exists():
			if is_single_template_kind(kind=kind):
				return JSONResponse(
					content={
						"path": str(tpl),
						"content": starter_template_json(kind),
						"exists": False,
						"starter": True,
					}
				)
		if not tpl.exists():
			raise HTTPException(status_code=404, detail=f"Template not found at {tpl}. Create templates/main/template.json and templates/default/template.json for the new single-template workflow.")
		try:
			content = read_template_text(tpl, encoding="utf-8")
		except TemplateLocked:
			raise
		except Exception as e:
			raise HTTPException(status_code=500, detail=f"Failed to read template: {e}")
		return JSONResponse(content={"path": str(tpl), "content": content, "exists": True, "starter": False})

	@app.post("/templates")
	def save_template(
		content: str = Form(...),
		kind: Optional[str] = Form(default=None),
	):
		from src.licensing.client import LicenceError

		tpl = resolve_template_path(kind=kind)
		with processes_lock:
			if any(process_record_is_active(proc_info) for proc_info in processes.values()):
				raise HTTPException(
					status_code=409,
					detail="Templates cannot be changed while sheet processing is active.",
				)
			try:
				parsed_content = json.loads(content)
				if not isinstance(parsed_content, dict):
					raise HTTPException(status_code=400, detail="Template JSON must be an object.")
				normalized_content = format_template_json(parsed_content)
				tpl.parent.mkdir(parents=True, exist_ok=True)
				tpl = write_template(tpl.parent, parsed_content, serialized=normalized_content, newline="\n")
			except json.JSONDecodeError as e:
				raise HTTPException(status_code=400, detail=f"Template JSON is invalid: {e}") from None
			except (HTTPException, TemplateLocked, LicenceError):
				raise
			except Exception as e:
				raise HTTPException(status_code=500, detail=f"Failed to write template: {e}")
		return {"ok": True, "path": str(tpl), "content": normalized_content}

	@app.post("/templates/open_folder")
	def open_templates_folder():
		"""Reveal the active, writable macOS templates directory in Finder."""

		if sys.platform != "darwin":
			raise HTTPException(
				status_code=404,
				detail="Opening the templates folder from CRATOR is available on macOS only.",
			)
		templates_dir = resource_path("templates")
		try:
			templates_dir.mkdir(parents=True, exist_ok=True)
			open_with_default_application(templates_dir)
		except Exception as e:
			raise HTTPException(
				status_code=500,
				detail=f"Failed to open templates folder: {e}",
			) from e
		return {"ok": True, "path": str(templates_dir)}

	@app.post("/templates/preview")
	def preview_template(
		content: str = Form(...),
		kind: Optional[str] = Form(default=None),
		inputDirPath: Optional[str] = Form(default=None),
	):
		return render_template_preview(content, kind, inputDirPath)

	def worker_base_command() -> List[str]:
		"""How to launch a CRATOR worker: packaged runner or source main.py."""
		if paths.packaged:
			if (sys.platform == "darwin" or not licensing_enforced()) and os.environ.get("CRATOR_RUNNER_MODE") == "same-executable":
				return [str(Path(sys.executable).resolve()), "--crator-worker"]
			for candidate in (paths.payload / "CRATORRunner.exe", paths.payload / "CRATORRunner",
			                  project_root / "CRATORRunner.exe", project_root / "CRATORRunner"):
				if candidate.exists():
					return [str(candidate)]
			raise HTTPException(status_code=500, detail="The CRATOR reader is missing. Download CRATOR again.")
		main_py = resource_path("main.py")
		if not main_py.exists():
			raise HTTPException(status_code=500, detail=f"main.py not found at {main_py}")
		return [sys.executable, str(main_py)]

	def parse_output_formats(value: Optional[str]) -> List[str]:
		requested = [item.strip().lower() for item in str(value or "csv,xlsx").split(",") if item.strip()]
		formats = [item for item in ("csv", "xlsx", "accdb") if item in requested]
		if "csv" not in formats:
			formats.insert(0, "csv")
		return formats

	def read_run_counts(outputs_dir: Path) -> Dict[str, Any]:
		try:
			summary = json.loads((outputs_dir / ".crator" / "run.json").read_text(encoding="utf-8"))
		except Exception:
			return {}
		from src.generic.runstore import current_counts

		return {
			# Counts after handwriting is merged (unclear handwriting flags a sheet).
			"counts": current_counts(outputs_dir, summary),
			"rate": summary.get("sheetsPerMinute"),
			"seconds": summary.get("seconds"),
			"workers": summary.get("workers"),
		}

	@app.post("/session/{session_id}/run")
	def start_run(
		session_id: str,
		request: Request,
		templateId: Optional[str] = Form(default=None),
		setLayout: bool = Form(default=False),
		inputDirName: Optional[str] = Form(default=None),
		outputDirName: Optional[str] = Form(default=None),
		inputDirPath: Optional[str] = Form(default=None),
		outputDirPath: Optional[str] = Form(default=None),
		numThreads: Optional[int] = Form(default=None),
		extractContactInfo: bool = Form(default=False),
		contactInfoOnly: bool = Form(default=False),
		infoThreads: Optional[int] = Form(default=8),
		reserveForJpg: bool = Form(default=False),
		outputFormats: Optional[str] = Form(default=None),
		handwritingEngine: Optional[str] = Form(default=None),
		newFolderPerRun: bool = Form(default=False),
		aiUnsureAfter: bool = Form(default=False),
		aiAfter: Optional[str] = Form(default=None),
		runLabel: Optional[str] = Form(default=None),
		bundleLayout: bool = Form(default=False),
		batchName: Optional[str] = Form(default=None),
		compressJpg: bool = Form(default=False),
		handwritingDevice: Optional[str] = Form(default=None),
	):
		"""Process sheets. ``bundleLayout`` (SilverZone, 11 November 2026): ``outputDirPath`` is the output
		folder; the batch is named after the bundle folders of the scans folder (``src/generic/bundles.py``,
		refused when one is not a bundle), its record is <output>/Batches/<batch> and its result files go to the
		output folder's CSV, Excel and Access folders (``src/generic/result_files.py``). ``batchName``: the name
		chosen when that batch is already there, the batch's own or a copy of it ("E2_E4 (2)"). ``compressJpg``:
		JPG copies of the scans go to <output>/Compressed Files at the same time, with workers of their own."""
		from agent.licence import require_scan

		require_scan(request, check_demo_balance=bool(templateId and (inputDirPath or inputDirName)))
		if paths.packaged:
			from src.generic.model_assets import validate_encrypted_models

			validate_encrypted_models()
		info = session_store.get(session_id)
		if not info:
			raise HTTPException(status_code=404, detail="Session not found")
		if setLayout:
			raise HTTPException(
				status_code=400,
				detail="Layout checks moved to Templates > Test on sample sheets.",
			)
		if contactInfoOnly:
			raise HTTPException(
				status_code=400,
				detail="To read handwriting for sheets that were already processed, open the run in Results and choose Read handwriting.",
			)

		template_id = (templateId or "olympiad-50").strip()
		try:
			template_path = template_library.template_path(template_id)
			template_library.validate_with_engine(template_id)
			document = compile_template(read_template(template_path))
		except FileNotFoundError:
			raise HTTPException(status_code=400, detail=f"Template '{template_id}' was not found. Choose a template first.") from None
		except TemplateLocked:
			raise
		except TemplateModelError as exc:
			raise HTTPException(status_code=400, detail=str(exc)) from None
		except Exception as exc:
			raise HTTPException(status_code=400, detail=f"Template cannot be used: {exc}") from None
		meta = document.get("crator") or {}
		if not document.get("fieldBlocks") and not meta.get("zones"):
			raise HTTPException(
				status_code=400,
				detail="This template has no fields or zones yet. Add them in the Templates screen first.",
			)

		# Determine input directory
		if inputDirPath:
			inputs_dir = Path(inputDirPath)
			info.selected_input_dir = inputs_dir
		elif info.selected_input_dir:
			inputs_dir = info.selected_input_dir
		else:
			raise HTTPException(status_code=400, detail="No input folder selected. Please pick an input folder before running.")

		# Determine output directory
		if outputDirPath:
			outputs_dir = Path(outputDirPath)
			info.selected_output_dir = outputs_dir
		elif outputDirName:
			outputs_dir = default_omr_output_dir(outputDirName)
		elif info.selected_output_dir:
			outputs_dir = info.selected_output_dir
		else:
			outputs_dir = default_omr_output_dir()
		# Never one of CRATOR's own folders (a batch's .crator / .crator.prev, or an output folder's CSV, Batches ...):
		# the folder window returns a folder highlighted in its list (owner, 11 November 2026: Output\.crator.prev).
		from src.generic.result_files import output_folder_problem

		folder_problem = output_folder_problem(outputs_dir)
		if folder_problem:
			raise HTTPException(status_code=400, detail=folder_problem)
		dated_base: Optional[Path] = None
		dated_when = None
		result_files: Optional[str] = None
		bundle_root: Optional[Path] = None
		bundle_name: Optional[str] = None
		bundle_plan = None
		if compressJpg and not bundleLayout:
			raise HTTPException(status_code=400, detail="JPG copies are saved with the bundle layout only (bundleLayout).")
		if bundleLayout:
			from src.generic.bundles import plan_batch
			from src.generic.result_files import SHARED, batch_folder, same_batch_or_copy

			if not inputs_dir.exists() or not inputs_dir.is_dir():
				raise HTTPException(status_code=400, detail=f"Given input directory does not exist: '{inputs_dir}'")
			if not outputs_dir.is_absolute():
				raise HTTPException(status_code=400, detail="Choose a full output folder path (for example D:\\Results\\Exam).")
			if path_is_same_or_inside(outputs_dir, inputs_dir):
				raise HTTPException(status_code=400, detail="Sheet output folder cannot be the input folder or inside the input folder. Pick a separate output folder.")
			plan = plan_batch(inputs_dir)
			bundle_plan = plan
			if plan.problem or not plan.name:
				raise HTTPException(status_code=400, detail=plan.problem or "The batch could not be named after its bundles.")
			bundle_name = plan.name
			if batchName is not None and batchName.strip():
				chosen = batchName.strip()
				if not same_batch_or_copy(chosen, plan.name):
					raise HTTPException(
						status_code=409,
						detail=f"The scans folder now holds the bundles {plan.name}, not {chosen}. Check it and start again.",
					)
				bundle_name = chosen
			bundle_root = outputs_dir
			outputs_dir = batch_folder(bundle_root, bundle_name)
			result_files = SHARED
			if compressJpg:
				refuse_compression_folders(inputs_dir, compressed_folder(bundle_root))
				with compress_jobs_lock:
					if compression_active(session_id):
						raise HTTPException(status_code=409, detail="JPG compression is already running.")

		def shared_result_files() -> List[Path]:
			"""A shared batch's result files (CSV, Excel, Access, then the Access warning), whether or not they exist."""
			from src.generic.result_files import shared_paths

			paths = shared_paths(bundle_root, outputs_dir.name)  # type: ignore[arg-type]
			return [paths["csv"], paths["xlsx"], paths["accdb"],
			        paths["accdb"].with_name(f"{outputs_dir.name}_ACCESS_EXPORT_WARNING.txt")]

		if newFolderPerRun and not bundleLayout:
			# "New dated folder for each run": <results folder>/<scans folder name> YYYY-MM-DD HH.MM,
			# so earlier results are never replaced. Every check below applies to this folder;
			# it is made (atomically, " (2)" if taken meanwhile) just before the run starts.
			import datetime as _datetime

			from src.generic.run_folders import dated_run_folder

			dated_base = outputs_dir
			dated_when = _datetime.datetime.now()
			try:
				outputs_dir = dated_run_folder(outputs_dir, inputs_dir.name, dated_when)
			except OSError as exc:
				raise HTTPException(status_code=400, detail=f"A new results folder could not be made: {exc}") from None

		# Handwriting: the run's choice (Process screen: As set in the template / Offline
		# only / Off). Each box is read the way it is set in the template; Offline only
		# stops the run from using AI. "ai" (older clients) is read as "template": a box
		# set to Offline is never read with AI. Without an AI key, "template" reads
		# offline: a run never fails for lack of a key. A caller that sends no choice
		# keeps the earlier contract: extractContactInfo reads every box as the template
		# sets it. The template itself is never changed (src/generic/handwriting_plan.py).
		from src.generic.handwriting_plan import ai_boxes, normalize_choice, plan_zones, record_in_summary, run_note, run_record, worker_engine

		requested_engine = str(handwritingEngine or "").strip().lower()
		if not requested_engine:
			hw_choice = "template" if extractContactInfo else "off"
		else:
			try:
				hw_choice = normalize_choice(requested_engine)
			except ValueError:
				raise HTTPException(status_code=400, detail="handwritingEngine must be template, local or off.") from None
		gemini_api_key = ""
		if hw_choice == "template" and ai_boxes(meta):
			gemini_api_key, _key_source = get_gemini_api_key()
		hw_engine = worker_engine(hw_choice, ai_ready=bool(gemini_api_key))
		handwriting_zones, offline_zones, _skipped_zones = plan_zones(meta, hw_engine) if hw_engine else ([], [], [])
		handwriting_record = run_record(meta, hw_choice, hw_engine)
		combined_mode = bool(handwriting_zones or offline_zones)
		# After a batch read offline: "now" sends its unsure sheets to AI at once (full price; the older
		# aiUnsureAfter), "batch" every sheet's boxes set to AI in a Google batch (half price, answers
		# later; owner, 9 November 2026). The result files of a batch sent to Google are written when
		# AI's answers are in.
		after_choice = str(aiAfter or "").strip().lower()
		if after_choice not in ("", "now", "batch", "off"):
			raise HTTPException(status_code=400, detail="aiAfter must be now, batch or off.")
		if not after_choice:
			after_choice = "now" if aiUnsureAfter else "off"
		run_label = None
		if runLabel is not None:
			from src.generic.runstore import clean_label

			run_label = clean_label(runLabel)
		uses_gemini = bool(handwriting_zones)
		uses_offline = bool(offline_zones)
		# The boxes not read as the template sets them (no AI key, or only AI can read them).
		skipped_note = run_note(handwriting_record)
		num_threads, cpu_budget = clamp_omr_threads(
			numThreads,
			gemini_enabled=uses_gemini,
			jpg_enabled=reserveForJpg or compressJpg,
			offline_handwriting=uses_offline,
		)
		info_threads = clamp_info_threads(infoThreads)
		formats = parse_output_formats(outputFormats)
		if uses_offline:
			from src.generic.handwriting_local import available as offline_reader_available

			if not offline_reader_available():
				raise HTTPException(
					status_code=400,
					detail="This template reads handwriting offline, but the offline reader is not installed (onnxruntime). Turn handwriting off or reinstall CRATOR.",
				)

		if not inputs_dir.exists() or not inputs_dir.is_dir():
			raise HTTPException(status_code=400, detail=f"Given input directory does not exist: '{inputs_dir}'")
		if not outputs_dir.is_absolute():
			raise HTTPException(status_code=400, detail="Choose a full output folder path (for example D:\\Results\\Exam).")
		if path_is_same_or_inside(outputs_dir, inputs_dir):
			raise HTTPException(status_code=400, detail="Sheet output folder cannot be the input folder or inside the input folder. Pick a separate output folder.")
		# Windows paths over ~260 characters fail mid-run (deep zone-image and
		# record paths are appended to the output folder).
		def path_too_long(path: Path) -> Optional[str]:
			if os.name != "nt":
				return None
			length = len(str(path.resolve()))
			if length <= 180:
				return None
			if bundle_root is not None:
				return (
					f"The output folder path is too long for Windows with this batch's name, \u201c{path.name}\u201d "
					f"({length} characters with \u201cBatches\u201d, at most 180). Process fewer bundles at a time, or choose "
					"an output folder with a shorter path."
				)
			if dated_base is None:
				return "The output folder path is too long for Windows. Pick a shorter folder (under 180 characters)."
			# The dated folder counts too: say what the chosen folder may have.
			added = length - len(str(dated_base.resolve()))
			return (
				f"The output folder path is too long for Windows once the new dated folder is added "
				f"(\u201c{path.name}\u201d adds {added} characters). Pick a results folder whose path is under "
				f"{max(1, 180 - added)} characters (this one has {length - added}), or choose Replace previous results."
			)

		too_long = path_too_long(outputs_dir)
		if too_long:
			raise HTTPException(status_code=400, detail=too_long)
		# Check for sheets before any run state is written, so a refused start
		# never leaves a phantom "Processing" session behind.
		try:
			overall_omr_total = count_omr_input_files(inputs_dir)
		except Exception:
			overall_omr_total = 0
		if overall_omr_total == 0:
			raise HTTPException(status_code=400, detail="No sheet images (JPG, PNG, TIFF, BMP, WEBP) were found in the input folder.")

		demo_envelope = None
		if licensing_enforced():
			import uuid

			demo_envelope = licence_manager().demo_ticket(overall_omr_total, str(uuid.uuid4()))

		def refund_demo_ticket() -> None:
			# A start refused after the demo ticket was reserved gives its scans back: a seal
			# with nothing used (inspection A2, 24 Oct 2026). Never hides the refusal itself.
			if demo_envelope is None:
				return
			try:
				licence_manager().finish_demo(outputs_dir, demo_envelope)
			except Exception as refund_error:
				metrics.fault(refund_error, start_run)

		try:
			if dated_base is not None:
				from src.generic.run_folders import create_dated_run_folder

				try:
					outputs_dir = create_dated_run_folder(dated_base, inputs_dir.name, dated_when)
				except OSError as exc:
					raise HTTPException(status_code=500, detail=f"Failed to prepare the output folder: {exc}") from None
				too_long = path_too_long(outputs_dir)  # " (2)" for a second run in the same minute
				if too_long:
					shutil.rmtree(outputs_dir, ignore_errors=True)
					raise HTTPException(status_code=400, detail=too_long)
			try:
				api_router.ai_batches.supersede(outputs_dir)  # type: ignore[attr-defined]
			except Exception:
				logging.getLogger(__name__).exception("A waiting AI batch of this folder could not be cancelled")
			try:
				outputs_dir.mkdir(parents=True, exist_ok=True)
				cleanup_previous_run_artifacts(outputs_dir)
			except Exception as e:
				raise HTTPException(status_code=500, detail=f"Failed to prepare the output folder: {e}")
			run_start_artifacts = snapshot_output_artifacts(outputs_dir)
			if bundle_root is not None:
				run_start_artifacts.update(snapshot_files(shared_result_files()))

			resource_config = resource_path("templates", "config.json")
			config_args = ["--resourceConfig", str(resource_config)] if resource_config.exists() else []
			base_command = worker_base_command()
			ticket_args = []
			if demo_envelope is not None:
				from src.licensing.store import atomic_json

				ticket_path = info.working_dir / "ticket.json"
				atomic_json(ticket_path, demo_envelope)
				ticket_args = ["--ticket", str(ticket_path)]
			args: List[str] = base_command + [
				"-i", str(inputs_dir), "--outputDir", str(outputs_dir),
				"--template", str(template_path), "--generic",
				"--numThreads", str(num_threads), "--formats", ",".join(formats),
			] + (["--resultFiles", result_files] if result_files else []) + config_args + ticket_args

			# Log files and status are owned by the coordinator. In combined mode the
			# two child processes have equal OS priority and never wait on each other.
			info.working_dir.mkdir(parents=True, exist_ok=True)
			log_file = info.working_dir / "run.log"
			contact_log_file = info.working_dir / "contact_run.log"
			status_file = info.working_dir / "status.json"
			initial_status = {
				"state": "running",
				"mode": "combined" if combined_mode else "omr",
				"omrState": "running",
				"contactState": "running" if combined_mode else None,
				"numThreads": num_threads,
				"infoThreads": info_threads,
				"cpuBudget": cpu_budget.as_dict(),
				"templateId": template_id,
				"templateName": meta.get("name") or template_id,
				"runDir": str(outputs_dir),
				"formats": formats,
				"handwriting": handwriting_record,
			}
			status_file.write_text(json.dumps(initial_status), encoding="utf-8")
			for cache_log in (log_file, contact_log_file):
				with progress_cache_lock:
					progress_cache.pop(str(cache_log.resolve()), None)

			def output_files() -> List[Dict[str, str]]:
				items: List[Dict[str, str]] = []
				try:
					for path in (shared_result_files() if bundle_root is not None else outputs_dir.iterdir()):
						if not path.is_file() or not is_output_artifact(path):
							continue
						try:
							current_signature = output_artifact_signature(path)
						except OSError:
							continue
						original_signature = run_start_artifacts.get(os.path.normcase(str(path.resolve())))
						if original_signature != current_signature:
							items.append({"path": str(path), "type": path.suffix.lower().lstrip(".")})
				except Exception:
					pass
				return items

			log_fh = None
			contact_log_fh = None
			contact_proc = None
			handwriting_stage = info.working_dir / "handwriting_stage"
			finalizer_cancel_event = threading.Event()
			watcher_ready = threading.Event()
			reservation = getattr(request.state, "crator_run_reservation", None)
		except Exception:
			refund_demo_ticket()
			raise
		with processes_lock:
			existing = processes.get(session_id)
			if shutdown_started.is_set():
				refund_demo_ticket()
				raise HTTPException(status_code=503, detail="CRATOR is shutting down and cannot start new work.")
			if existing and existing.get("reservation") is not reservation and process_record_is_active(existing):
				refund_demo_ticket()
				raise HTTPException(status_code=409, detail="Sheet processing is already running for this session.")
			try:
				log_file.unlink(missing_ok=True)
				contact_log_file.unlink(missing_ok=True)
				log_fh = log_file.open("ab", buffering=0)
				log_fh.write(f"CRATOR_PROGRESS_TOTAL total={overall_omr_total}\n".encode("utf-8"))
				base_env = os.environ.copy()
				base_env.pop("GEMINI_API_KEY", None)
				base_env.pop("GOOGLE_API_KEY", None)
				base_env["PYTHONIOENCODING"] = "utf-8"
				if combined_mode:
					shutil.rmtree(handwriting_stage, ignore_errors=True)
					handwriting_stage.mkdir(parents=True, exist_ok=True)
					# The bubble workers leave how they straightened each sheet in this
					# folder, so the handwriting reader does not straighten the sheets
					# a second time (src/generic/handwriting.py, "Sheets straightened by the bubble workers").
					handwriting_boxes = handwriting_stage / "boxes"
					omr_args = args + ["--skipExport", "--hwStage", str(handwriting_boxes)]
					contact_args = base_command + [
						"-i", str(inputs_dir), "--outputDir", str(handwriting_stage),
						"--template", str(template_path), "--handwritingOnly",
						"--hwEngine", hw_engine or "template",
						# ADR-059: offline handwriting on the graphics card unless Settings turned it off (Automatic by default).
						"--hwDevice", "off" if str(handwritingDevice or "").lower() == "off" else "auto",
						"--infoThreads", str(info_threads),
						"--hwProcesses", str(cpu_budget.offline_handwriting_reserve),
						# Once the bubble workers are done their share of the CPU reads handwriting too (owner,
						# 1 November 2026): the reserve plus the bubble workers, at most 16 and below the processors.
						"--hwProcessesAfter", str(max(cpu_budget.offline_handwriting_reserve, min(16, cpu_budget.offline_handwriting_reserve + num_threads, cpu_budget.logical_processors - 1))),
						"--hwCropsFrom", str(handwriting_boxes),
						# ADR-059: once the JPG copies are done as well, the reader takes every processor but one or two.
						"--hwProcessesFinal", str(handwriting_processes_final(cpu_budget, num_threads)),
					] + (["--hwWaitFor", str(handwriting_stage / JPG_DONE)] if compressJpg and bundle_root is not None else []) + config_args + ticket_args
					contact_env = dict(base_env)
					contact_env["GEMINI_API_KEY"] = gemini_api_key
					contact_log_fh = contact_log_file.open("ab", buffering=0)
					proc = subprocess.Popen(
						omr_args, cwd=str(project_root), stdout=log_fh,
						stderr=subprocess.STDOUT, shell=False, close_fds=os.name != "nt", env=base_env,
						**worker_process_group_options,
					)
					contact_proc = subprocess.Popen(
						contact_args, cwd=str(project_root), stdout=contact_log_fh,
						stderr=subprocess.STDOUT, shell=False, close_fds=os.name != "nt", env=contact_env,
						**worker_process_group_options,
					)
				else:
					proc = subprocess.Popen(
						args, cwd=str(project_root), stdout=log_fh,
						stderr=subprocess.STDOUT, shell=False, close_fds=os.name != "nt", env=base_env,
						**worker_process_group_options,
					)

				processes[session_id] = {
					"state": "running",
					"proc": proc,
					"contact_proc": contact_proc,
					"log_file": str(log_file),
					"contact_log_file": str(contact_log_file),
					"outputs_dir": str(outputs_dir),
					"output_root": str(bundle_root) if bundle_root is not None else None,
					"input_dir": str(inputs_dir),
					"mode": initial_status["mode"],
					"num_threads": num_threads,
					"info_threads": info_threads,
					"template_id": template_id,
					"stop_requested": False,
					"contact_stop_requested": False,
					"finalizer_cancel_event": finalizer_cancel_event,
					"watcher_ready": watcher_ready,
					"watcher": None,
					"started_at": time.time(),  # the Process screen's elapsed time after leaving and coming back
				}
			except Exception as exc:
				for child in (locals().get("proc"), contact_proc):
					if child and child.poll() is None:
						terminate_child(child, wait_for_exit=False)
				for handle in (log_fh, contact_log_fh):
					if handle:
						handle.close()
				metrics.fault(exc, start_run)
				metrics.count("use.batches.failed")
				status_file.write_text(json.dumps({"state": "error", "error": str(exc)}), encoding="utf-8")
				if demo_envelope is not None:
					licence_manager().finish_demo(outputs_dir, demo_envelope)
				raise HTTPException(status_code=500, detail=f"Failed to start process: {exc}")

		if metrics.recorder:
			batch_started(read_template(template_path))

		def log_stage(status: str, message: str) -> None:
			try:
				if log_fh:
					log_fh.write(f"CRATOR_STAGE status={status} message={message}\n".encode("utf-8"))
			except Exception:
				pass

		def finalize_outputs(handwriting_rows_path: Optional[Path], write_files: bool = True) -> Dict[str, Any]:
			"""Agent-side finalisation for combined runs: merge handwriting, write files. ``write_files``
			False: the result files wait for AI's answers (a Google batch); the previous run's files in
			the folder are removed, so none from another run stands in for this one meanwhile."""
			from src.generic.export import build_outputs, result_stem

			warnings: List[str] = []
			failed = 0
			stopped_note = False  # a warning already explains a reading that stopped early
			if handwriting_rows_path is not None:
				if handwriting_rows_path.exists():
					target = outputs_dir / ".crator" / "handwriting.jsonl"
					shutil.copyfile(handwriting_rows_path, target)
					try:
						for line in handwriting_rows_path.read_text(encoding="utf-8").splitlines():
							if line.strip() and json.loads(line).get("error"):
								failed += 1
					except Exception:
						pass
				else:
					# Stopped part-way: keep the sheets already read (and their checkpoint, so
					# Results can continue without reading or paying for them again).
					from src.generic.handwriting import keep_partial_results

					try:
						kept, failed = keep_partial_results(handwriting_rows_path.parent, outputs_dir / ".crator")
					except Exception:
						kept, failed = 0, 0
					if kept or failed:
						warnings.append(
							f"Handwriting reading stopped after {kept + failed} sheet(s); what was read is kept. "
							"Continue reading handwriting on the Results screen reads the rest."
						)
					else:
						warnings.append("Handwriting reading did not finish; its columns were left blank.")
					stopped_note = True
			if finalizer_cancel_event.is_set():
				raise RuntimeError("Finalisation was cancelled.")
			if not write_files:
				stem = result_stem(outputs_dir)
				for kind in ("csv", "xlsx", "accdb"):
					old = outputs_dir / f"{stem}.{kind}"
					if bundle_root is not None:
						old = shared_result_files()[("csv", "xlsx", "accdb").index(kind)]
					if old.is_file() and os.path.normcase(str(old.resolve())) in run_start_artifacts:
						try:
							old.unlink()
						except OSError:
							warnings.append(f"{old.name} from an earlier run is open in another program: close it; it is replaced when AI's answers are in.")
				if failed:
					warnings.append(f"Handwriting could not be read on {failed} sheet(s); those cells are blank. The Results screen offers Retry handwriting for sheets that can be read again.")
				return {"warnings": warnings, "written": {}, "handwritingFailed": failed, "handwritingStoppedNote": stopped_note}
			log_stage("writing_outputs", "Writing result files")

			def log_event(event: str) -> None:
				try:
					if log_fh:
						log_fh.write((str(event).replace("\n", " ") + "\n").encode("utf-8"))
				except Exception:
					pass

			written = build_outputs(outputs_dir, formats=formats, progress=log_event, keep_locked=True)
			# A result file open in another program kept its old contents (inspection E4).
			warnings.extend(written.get("fileWarnings") or [])
			if failed:
				warnings.append(f"Handwriting could not be read on {failed} sheet(s); those cells are blank. The Results screen offers Retry handwriting for sheets that can be read again.")
			if written.get("accessWarning"):
				reason = str(written["accessWarning"])
				if any(code in reason for code in ("[WinError 5]", "[WinError 32]", "[Errno 13]")):
					# Same plain wording as the Results screen (api.output_notes), not the system message with two paths.
					reason = "The Access database could not be replaced: it is open in another program or read-only. Close it and save the result files again."
				warnings.append(f"Access database was not created: {reason}")
			return {"warnings": warnings, "written": written, "handwritingFailed": failed, "handwritingStoppedNote": stopped_note}

		def start_ai_unsure() -> Dict[str, Any]:
			"""The Process screen's "send the unsure boxes to AI when the batch is done" (owner,
			1 November 2026): the batch was read offline, and its unsure handwriting is now read
			with AI exactly as Results' Read with AI does (a job of its own, which Results follows)."""
			try:
				job = api_router.start_handwriting(  # type: ignore[attr-defined]
					outputs_dir, {"engine": "ai-unsure", "infoThreads": info_threads, "formats": formats},
				)
				return {"started": True, "jobId": job.get("id")}
			except HTTPException as exc:
				return {"started": False, "reason": str(exc.detail)}
			except Exception as exc:
				logging.getLogger(__name__).exception("Unsure handwriting could not be sent to AI")
				return {"started": False, "reason": f"Unsure handwriting could not be sent to AI: {exc}"}

		def start_ai_batch() -> Dict[str, Any]:
			"""The Process screen's "Google batch" choice (owner, 9 November 2026): the batch was read
			offline; every sheet's boxes set to AI now go to Google at half price. Results follows it."""
			try:
				answer = api_router.begin_ai_batch(outputs_dir, formats, info_threads, "process")  # type: ignore[attr-defined]
				return {"started": True, "batch": answer.get("batch")}
			except HTTPException as exc:
				return {"started": False, "reason": str(exc.detail)}
			except Exception as exc:
				logging.getLogger(__name__).exception("The batch could not be sent to AI")
				return {"started": False, "reason": f"The batch could not be sent to AI: {exc}"}

		def watcher_body() -> Dict[str, Any]:
			rc = proc.wait()
			with processes_lock:
				current_info = processes.get(session_id, {})
				if current_info.get("proc") is proc:
					current_info["state"] = "finalizing"
				stop_requested = bool(current_info.get("stop_requested"))
				contact_cancelled = bool(current_info.get("contact_stop_requested"))

			if combined_mode:
				intermediate = dict(initial_status)
				intermediate["omrState"] = "done" if rc == 0 else ("stopped" if stop_requested else "error")
				intermediate["progress"] = read_run_progress(log_file, force_done=rc == 0)
				with processes_lock:
					current_info = processes.get(session_id, {})
					stop_requested = bool(current_info.get("stop_requested"))
					if stop_requested:
						intermediate.update({"state": "stopped", "omrState": "stopped", "contactState": "stopped"})
					status_file.write_text(json.dumps(intermediate), encoding="utf-8")
				if (rc != 0 or stop_requested) and contact_proc and contact_proc.poll() is None:
					terminate_child(contact_proc, wait_for_exit=False)
				contact_rc = contact_proc.wait() if contact_proc else 1
				with processes_lock:
					current_info = processes.get(session_id, {})
					stop_requested = bool(current_info.get("stop_requested"))
					contact_cancelled = bool(current_info.get("contact_stop_requested"))
				if stop_requested:
					state: Dict[str, Any] = {"state": "stopped", "omrState": "stopped", "contactState": "stopped"}
				elif rc != 0:
					state = {"state": "error", "omrState": "error", "contactState": "stopped" if contact_rc != 0 else "done", "returnCode": rc}
				else:
					try:
						final = finalize_outputs(handwriting_stage / "handwriting.jsonl", write_files=after_choice != "batch")
						warnings = list(final["warnings"])
						if (contact_rc != 0 or contact_cancelled) and not final.get("handwritingStoppedNote"):
							warnings.insert(0, "Handwriting reading stopped early; completed handwriting was kept and the rest left blank.")
						state = {
							"state": "done",
							"omrState": "done",
							"contactState": "stopped" if contact_cancelled else ("done" if contact_rc == 0 else "error"),
							"warnings": warnings,
						}
					except Exception as exc:
						state = {"state": "error", "omrState": "done", "contactState": "error" if contact_rc else "done", "error": f"Writing the final results failed: {exc}"}
			else:
				if stop_requested:
					state = {"state": "stopped", "omrState": "stopped"}
				elif rc == 0:
					state = {"state": "done", "omrState": "done"}
					file_warnings = read_run_warnings(log_file)
					if file_warnings:
						state["warnings"] = file_warnings
				else:
					state = {"state": "error", "omrState": "error", "returnCode": rc}
				state["contactState"] = None
			if state.get("state") == "done":
				# Which reader ran and what it left blank: Results reads it from run.json.
				record_in_summary(outputs_dir, with_device(handwriting_record, handwriting_stage))
				if skipped_note:
					state["warnings"] = list(state.get("warnings") or []) + [skipped_note]
			state["handwriting"] = handwriting_record
			state["mode"] = initial_status["mode"]
			state["templateId"] = template_id
			state["templateName"] = initial_status["templateName"]
			state["runDir"] = str(outputs_dir)
			state["outputs"] = output_files()
			state.update(read_run_counts(outputs_dir))
			if runstore_has_run(outputs_dir):
				try:
					run_registry.add(outputs_dir)
				except Exception:
					pass
			if run_label and state.get("state") == "done" and runstore_has_run(outputs_dir):
				try:
					from src.generic.runstore import set_label

					set_label(outputs_dir, run_label)
				except Exception:
					logging.getLogger(__name__).exception("The batch's name could not be saved")
			if after_choice == "now" and combined_mode and state.get("state") == "done":
				state["aiUnsure"] = start_ai_unsure()
			if after_choice == "batch" and combined_mode and state.get("state") == "done":
				state["aiBatch"] = start_ai_batch()
				if not state["aiBatch"].get("started"):
					# Nothing goes to Google: the result files are written now, as without the choice.
					from src.generic.export import build_outputs

					try:
						written = build_outputs(outputs_dir, formats=formats, keep_locked=True)
						state["warnings"] = list(state.get("warnings") or []) + list(written.get("fileWarnings") or [])
						exported(written)
					except Exception as exc:
						state["warnings"] = list(state.get("warnings") or []) + [f"The result files could not be written: {exc}"]
					state["outputs"] = output_files()
			state["progress"] = read_run_progress(log_file, force_done=state.get("omrState") == "done")
			return state

		def watcher():
			final_state: Dict[str, Any] = {
				"state": "error",
				"mode": initial_status["mode"],
				"error": "Run finalization ended unexpectedly.",
				"outputs": [],
			}
			try:
				final_state = watcher_body()
			except Exception as exc:
				with processes_lock:
					current = processes.get(session_id, {})
					stop_requested = bool(current.get("stop_requested"))
				final_state = {
					"state": "stopped" if stop_requested else "error",
					"mode": initial_status["mode"],
					"omrState": "stopped" if stop_requested else "error",
					"contactState": ("stopped" if stop_requested else "error") if contact_proc else None,
					"outputs": output_files(),
					"runDir": str(outputs_dir),
				}
				if not stop_requested:
					metrics.fault(exc, watcher)
					final_state["error"] = f"Run finalization failed: {exc}"
			finally:
				if demo_envelope is not None:
					try:
						licence_manager().finish_demo(outputs_dir, demo_envelope)
						final_state["sealPending"] = True
						if runstore_has_run(outputs_dir):
							run_registry.add(outputs_dir)
							final_state.update(read_run_counts(outputs_dir))
					except Exception:
						logging.getLogger(__name__).exception("Demo batch confirmation could not be queued")
				for handle in (log_fh, contact_log_fh):
					try:
						if handle:
							handle.flush()
							handle.close()
					except Exception:
						pass
				with processes_lock:
					current = processes.get(session_id)
					if current and current.get("proc") is proc:
						if current.get("stop_requested"):
							final_state = {
								"state": "stopped",
								"mode": initial_status["mode"],
								"omrState": "stopped",
								"contactState": "stopped" if contact_proc else None,
								"outputs": output_files(),
								"runDir": str(outputs_dir),
							}
							final_state["progress"] = read_run_progress(log_file)
						try:
							status_file.write_text(json.dumps(final_state), encoding="utf-8")
						except Exception:
							pass
						processes.pop(session_id, None)
				if metrics.recorder:
					counts = read_run_counts(outputs_dir) if final_state["state"] == "done" else {
						"counts": {"total": (final_state.get("progress") or {}).get("processed", 0)},
					}
					batch_finished(final_state["state"], counts)
					if final_state["state"] == "done":
						exported(formats)
					if combined_mode:
						handwriting_counts(handwriting_stage)

		watcher_thread = threading.Thread(target=watcher, daemon=False)
		with processes_lock:
			current = processes.get(session_id)
			if current and current.get("proc") is proc:
				current["watcher"] = watcher_thread
		try:
			watcher_thread.start()
		except Exception as exc:
			finalizer_cancel_event.set()
			terminate_child(proc, wait_for_exit=False)
			terminate_child(contact_proc, wait_for_exit=False)
			with processes_lock:
				current = processes.get(session_id)
				if current and current.get("proc") is proc:
					processes.pop(session_id, None)
			for handle in (log_fh, contact_log_fh):
				if handle:
					handle.close()
			status_file.write_text(json.dumps({"state": "error", "error": str(exc)}), encoding="utf-8")
			raise HTTPException(status_code=500, detail=f"Failed to start run watcher: {exc}")
		finally:
			watcher_ready.set()
		info.last_output_dir = outputs_dir
		compression: Optional[Dict[str, Any]] = None
		compress_error: Optional[str] = None
		if compressJpg and bundle_root is not None:
			# The JPG copies are made while the sheets are read, by the workers the CPU budget keeps for them
			# (the bubble workers were reduced by as many). The run has started: a compression that cannot
			# start is reported, not a reason to stop the reading.
			try:
				# The scans folder is a bundle itself (MBDL005, perhaps in parts): every copy under its name;
				# else one folder per bundle folder, as they are (bundles.copies_layout).
				itself = bool(bundle_plan and bundle_plan.bundles and bundle_plan.bundles[0][0] == "")
				job = begin_compression(
					session_id, inputs_dir, compressed_folder(bundle_root), max(1, cpu_budget.jpg_worker_reserve),
					**({"under": inputs_dir.name} if itself else {"loose_into": inputs_dir.name or None}),
					done_marker=handwriting_stage / JPG_DONE if combined_mode else None,
				)
				compression = public_compress_status(job, include_logs=False)
			except HTTPException as exc:
				compress_error = str(exc.detail)
				mark_done(handwriting_stage / JPG_DONE)
			except Exception as exc:
				logging.getLogger(__name__).exception("JPG compression could not start beside the run")
				compress_error = f"JPG compression could not start: {exc}"
				mark_done(handwriting_stage / JPG_DONE)
		return {
			"started": True, "pid": proc.pid, "contactPid": contact_proc.pid if contact_proc else None,
			"mode": initial_status["mode"], "numThreads": num_threads,
			"cpuBudget": cpu_budget.as_dict(), "templateId": template_id,
			"runDir": str(outputs_dir), "total": overall_omr_total,
			"handwriting": handwriting_record,
			"batchName": bundle_name, "outputRoot": str(bundle_root) if bundle_root is not None else None,
			"compression": compression, "compressError": compress_error,
		}

	@app.get("/session/{session_id}/status")
	def get_status(session_id: str):
		info = session_store.get(session_id)
		if not info:
			raise HTTPException(status_code=404, detail="Session not found")
		
		# Check if process is actually running
		with processes_lock:
			proc_info = processes.get(session_id, {})
		if proc_info:
			if proc_info.get("mode") == "combined":
				status_file = info.working_dir / "status.json"
				try:
					return attach_progress(
						session_id,
						json.loads(status_file.read_text(encoding="utf-8")),
					)
				except Exception:
					return attach_progress(session_id, {
						"state": "running", "mode": "combined",
						"omrState": "running", "contactState": "running",
					})
			proc = proc_info.get("proc")
			if proc:
				poll_result = proc.poll()
				if poll_result is None:
					# Process is still running
					status_file = info.working_dir / "status.json"
					if status_file.exists():
						try:
							status = json.loads(status_file.read_text(encoding="utf-8"))
							# Ensure status reflects running state
							if status.get("state") not in ("done", "error", "stopped"):
								status["state"] = "running"
							return attach_progress(session_id, status)
						except Exception:
							pass
					return attach_progress(session_id, {"state": "running"})
				else:
					# The worker has exited, but the tracked watcher still owns final
					# output discovery/merge and terminal-state publication.  Do not
					# infer ``done`` from the child exit code here: a very fast worker
					# can otherwise expose a terminal response without its outputs.
					status_file = info.working_dir / "status.json"
					if status_file.exists():
						try:
							status = json.loads(status_file.read_text(encoding="utf-8"))
							if status.get("state") in ("done", "error", "stopped"):
								return attach_progress(
									session_id,
									status,
									force_done=status.get("omrState") == "done",
								)
							status["state"] = (
								"stopping" if proc_info.get("stop_requested") else "finalizing"
							)
							return attach_progress(session_id, status)
						except Exception:
							pass
					return attach_progress(
						session_id,
						{
							"state": (
								"stopping"
								if proc_info.get("stop_requested")
								else "finalizing"
							),
							"mode": proc_info.get("mode"),
						},
					)
		
		# No process found - check status file
		status_file = info.working_dir / "status.json"
		if status_file.exists():
			try:
				status = json.loads(status_file.read_text(encoding="utf-8"))
				return attach_progress(session_id, status)
			except Exception:
				pass
		return attach_progress(session_id, {"state": "idle"})

	@app.get("/session/{session_id}/logs/tail")
	def recent_logs(session_id: str, limit: int = RECENT_LOG_DEFAULT_LINES):
		info = session_store.get(session_id)
		if not info:
			raise HTTPException(status_code=404, detail="Session not found")

		bounded_limit = max(1, min(int(limit), RECENT_LOG_MAX_LINES))
		sections: List[tuple[str, List[str]]] = [
			(
				"OMR",
				read_recent_text_lines(info.working_dir / "run.log", bounded_limit),
			),
			(
				"Handwriting",
				read_recent_text_lines(
					info.working_dir / "contact_run.log",
					bounded_limit,
				),
			),
		]
		with compress_jobs_lock:
			compress_job = compress_jobs.get(session_id)
			if compress_job:
				jpg_lines = list(compress_job.get("messages", []))
				jpg_lines.extend(
					f"ERROR: {line}" for line in compress_job.get("errors", [])
				)
				sections.append(("JPG", jpg_lines[-bounded_limit:]))

		return {
			"lines": bounded_labeled_log_lines(sections, bounded_limit),
			"limit": bounded_limit,
		}

	# Retained for compatibility with older cached website builds. The current UI
	# uses the bounded one-shot endpoint above and never opens this stream.
	@app.get("/session/{session_id}/logs/stream")
	def stream_logs(session_id: str):
		info = session_store.get(session_id)
		if not info:
			raise HTTPException(status_code=404, detail="Session not found")

		def event_generator():
			log_paths = [
				("OMR", info.working_dir / "run.log"),
				("Handwriting", info.working_dir / "contact_run.log"),
			]
			offsets = {str(path): 0 for _, path in log_paths}
			while True:
				sent = False
				for label, log_path in log_paths:
					if not log_path.exists():
						continue
					with log_path.open("rb") as f:
						f.seek(offsets[str(log_path)])
						chunk = f.read()
						if chunk:
							sent = True
							offsets[str(log_path)] += len(chunk)
							for line in chunk.splitlines():
								try:
									text = f"[{label}] " + line.decode("utf-8", errors="ignore")
								except Exception:
									text = ""
								yield f"data: {json.dumps({'ts': int(time.time()), 'message': text})}\n\n"
				if not sent:
					yield ": keep-alive\n\n"
					time.sleep(1)

		return StreamingResponse(event_generator(), media_type="text/event-stream")

	@app.post("/session/{session_id}/open_output")
	async def open_output(session_id: str, request: Request):
		info = session_store.get(session_id)
		if not info:
			raise HTTPException(status_code=404, detail="Session not found")

		# Try to get outputPath from request body
		output_dir: Optional[Path] = None
		try:
			body = await request.json()
			if "outputPath" in body and body["outputPath"]:
				output_dir = normalize_output_open_target(Path(body["outputPath"]))
		except:
			pass  # No body or invalid JSON - will use session-based fallback

		# Fallback to session-based logic if no path provided
		if not output_dir:
			with processes_lock:
				proc_info = processes.get(session_id)

			# Priority 1: Check processes dict (current run)
			if proc_info and proc_info.get("outputs_dir"):
				output_dir = Path(proc_info["outputs_dir"])  # type: ignore[arg-type]

			# Priority 2: Check last run's output directory
			elif info.last_output_dir:
				output_dir = info.last_output_dir

			# Priority 3: Check user-selected output dir
			elif info.selected_output_dir:
				output_dir = info.selected_output_dir

			# Priority 4: DEFAULT to Downloads/CRATOR-Outputs
			else:
				output_dir = default_omr_output_dir()

		if not output_path_is_allowed(session_id, info, output_dir):
			raise HTTPException(status_code=403, detail="Output folder is not known to this CRATOR session.")

		output_dir.mkdir(parents=True, exist_ok=True)

		try:
			open_with_default_application(output_dir)
		except Exception as e:
			raise HTTPException(status_code=500, detail=f"Failed to open folder: {e}")
		return {"ok": True, "path": str(output_dir)}

	def terminate_tree(proc: Any) -> None:
		terminate_child(proc, wait_for_exit=False)

	api_context = SimpleNamespace(
		library=template_library,
		registry=run_registry,
		jobs=jobs,
		resource_path=resource_path,
		project_root=project_root,
		platform_name=platform_name,
		open_path=open_with_default_application,
		pick_folder=pick_folder,
		gemini_key=get_gemini_api_key,
		worker_command=worker_base_command,
		worker_popen_options=worker_process_group_options,
		terminate_tree=terminate_tree,
		contact_progress_pattern=re.compile(
			r"CRATOR_CONTACT_PROGRESS processed=(\d+) total=(\d+)\s+failed=(\d+)"
		),
	)
	api_router = build_api_router(api_context)
	api_context.run_cache = api_router.cache  # type: ignore[attr-defined]
	# Google batches waiting for AI's answers are checked every two minutes while the agent runs; a
	# stop never cancels them (they are checked again at the next start).
	app.state.ai_batches = api_router.ai_batches  # type: ignore[attr-defined]
	app.router.add_event_handler("startup", api_router.ai_batches.start_thread)  # type: ignore[attr-defined]
	app.router.add_event_handler("shutdown", api_router.ai_batches.stop_thread)  # type: ignore[attr-defined]
	app.include_router(api_router)
	app.include_router(build_drawer_router(api_context))
	app.include_router(build_eval_router(api_context))
	app.include_router(build_design_router(api_context))

	return app
