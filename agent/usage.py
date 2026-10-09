"""Local privacy controls; browser requests carry no values, filenames or errors."""

import threading
import time

from fastapi import APIRouter, Request
from fastapi.responses import Response

from src.licensing.client import LicenceError


def build_usage_router(get_manager, *, monotonic=time.monotonic):
    router = APIRouter(prefix="/api/usage")
    heartbeat_lock = threading.Lock()
    last_heartbeat = -float("inf")

    @router.get("")
    def status():
        manager = get_manager()
        return {"enabled": manager.statistics_enabled(), "required": manager.enforced and manager.status()["type"] == "demo"}

    @router.post("")
    async def switch(request: Request):
        try:
            body = await request.json()
        except ValueError:
            raise LicenceError("bad_request") from None
        if not isinstance(body, dict) or set(body) != {"enabled"} or type(body["enabled"]) is not bool:
            raise LicenceError("bad_request")
        return get_manager().set_statistics(body["enabled"])

    @router.get("/preview")
    def preview():
        from src.licensing.usage import wire_bytes

        manager = get_manager()
        install = manager.status()["installId"]
        body = manager.usage.preview(install) if manager.usage else {"install": install, "reports": []}
        return Response(wire_bytes(body), media_type="application/json", headers={"Cache-Control": "no-store"})

    @router.post("/heartbeat")
    def heartbeat():
        nonlocal last_heartbeat
        manager = get_manager()
        with heartbeat_lock:
            now = monotonic()
            if manager.usage and manager.statistics_enabled() and now - last_heartbeat >= 60:
                manager.usage.count("use.minutesOpen")
                last_heartbeat = now
        return {"ok": True}

    @router.post("/guide")
    async def guide(request: Request):
        from src.licensing.usage import GUIDE_CHAPTERS

        try:
            body = await request.json()
        except ValueError:
            raise LicenceError("bad_request") from None
        if (
            not isinstance(body, dict) or set(body) != {"chapter"}
            or not isinstance(body["chapter"], str) or body["chapter"] not in GUIDE_CHAPTERS
        ):
            raise LicenceError("bad_request")
        manager = get_manager()
        if manager.usage:
            manager.usage.guide(body["chapter"])
        return {"ok": True}

    @router.post("/crash")
    def ui_crash():
        manager = get_manager()
        if manager.usage:
            manager.usage.fault(RuntimeError(), ui_crash, crash=True)
        return {"ok": True}

    return router
