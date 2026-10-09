"""Read-only access to the delivered upstream notice files."""

import json
from pathlib import Path, PurePosixPath

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from src.runtime_paths import is_packaged, resource_root


def notice_root():
    return resource_root() / "legal/third_party" if is_packaged() else Path(__file__).resolve().parents[1] / "legal/third_party"


def build_notices_router(root=None):
    router = APIRouter(prefix="/api/notices")
    folder = (Path(root) if root is not None else notice_root()).resolve()

    def index():
        try:
            return json.loads((folder / "index.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise HTTPException(404, "The licences could not be opened. Please reinstall CRATOR.") from None

    @router.get("")
    def components():
        # Do not read licence texts on list/search requests.
        return index()

    @router.get("/text")
    def text(component: str, file: str):
        parts = PurePosixPath(file).parts
        if (not component or any(c in component for c in "/\\:%") or component in {".", ".."}
                or not parts or file.startswith("/") or any(c in file for c in "\\:%")
                or any(part in {".", ".."} for part in parts)):
            raise HTTPException(404, "That licence file could not be found.")
        entry = next((c for c in index()["components"] if c["id"] == component), None)
        if entry is None or file not in entry["files"]:
            raise HTTPException(404, "That licence file could not be found.")
        directory = entry.get("bundleDirectory", component)
        filename = entry.get("sources", {}).get(file, {}).get("bundleFile", file)
        stored_parts = PurePosixPath(filename).parts
        if (not directory or any(c in directory for c in "/\\:%") or directory in {".", ".."}
                or not stored_parts or filename.startswith("/") or any(c in filename for c in "\\:%")
                or any(part in {".", ".."} for part in stored_parts)):
            raise HTTPException(404, "That licence file could not be found.")
        component_folder = (folder / directory).resolve()
        target = (component_folder / filename).resolve()
        if (not component_folder.is_relative_to(folder) or not target.is_relative_to(component_folder)
                or not target.is_file()):
            raise HTTPException(404, "That licence file could not be found.")
        media_type = "text/plain; charset=utf-8"
        if target.suffix.lower() in {".docx", ".rtf"}:
            media_type = "application/octet-stream"
        return FileResponse(target, media_type=media_type,
                            headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})

    return router
