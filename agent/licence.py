"""Local licence routes; the app's existing origin policy covers writes."""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from src.licensing.client import LicenceError
from src.licensing.messages import message


def require_scan(request: Request) -> None:
    manager = getattr(request.app.state, "licence_manager", None)
    if manager is None:
        from src.build_info import licensing_enforced

        if licensing_enforced():  # an enforced build whose manager is missing never scans
            raise LicenceError("licence_unlicensed")
        return
    allowed, reason = manager.can_scan()
    if not allowed:
        raise LicenceError("licence_" + (reason or "unlicensed"))


async def licence_error(request: Request, error: LicenceError):
    code = error.code
    wording = code.removeprefix("licence_")
    content = {"code": code, "message": message(wording), **error.details}
    if error.retryAfter is not None:
        content["retryAfter"] = error.retryAfter
    return JSONResponse(content, status_code=403 if code.startswith("licence_") else 400)


def build_licence_router(get_manager) -> APIRouter:
    router = APIRouter(prefix="/api/licence")

    async def content(request: Request) -> bytes:
        value = bytearray()
        async for chunk in request.stream():
            value.extend(chunk)
            if len(value) > 65536:
                raise LicenceError("payload_too_large")
        return bytes(value)

    @router.get("")
    def status():
        return get_manager().status()

    @router.post("/activate")
    async def activate(request: Request):
        import json

        try:
            body = json.loads(await content(request))
        except (ValueError, UnicodeError):
            raise LicenceError("bad_request") from None
        if not isinstance(body, dict) or not isinstance(body.get("key"), str) or type(body.get("move", False)) is not bool:
            raise LicenceError("bad_request")
        return await run_in_threadpool(get_manager().activate, body["key"], body.get("move", False))

    @router.post("/deactivate")
    def deactivate():
        return get_manager().deactivate()

    @router.post("/refresh")
    def refresh():
        return get_manager().refresh()

    @router.get("/offline-request")
    def offline_request():
        return get_manager().offline_request()

    @router.post("/offline-request")
    async def offline_request_with_key(request: Request):
        import json

        try:
            body = json.loads(await content(request))
        except (ValueError, UnicodeError):
            raise LicenceError("bad_request") from None
        if not isinstance(body, dict) or (body.get("key") is not None and not isinstance(body["key"], str)):
            raise LicenceError("bad_request")
        return await run_in_threadpool(get_manager().offline_request, body.get("key"))

    @router.post("/file")
    async def load_file(request: Request):
        return await run_in_threadpool(get_manager().load_licence_file, await content(request))

    return router
