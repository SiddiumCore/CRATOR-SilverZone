"""Local licence routes; the app's existing origin policy covers writes."""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from src.licensing.client import LicenceError
from src.licensing.messages import message


def require_scan(request: Request, *, check_demo_balance=False) -> None:
    integrity = getattr(request.app.state, "integrity", None)
    if integrity is not None:
        integrity.require_ok()
    manager = getattr(request.app.state, "licence_manager", None)
    if manager is None:
        from src.build_info import licensing_enforced

        if licensing_enforced():  # an enforced build whose manager is missing never scans
            raise LicenceError("licence_unlicensed")
        return
    allowed, reason = manager.can_scan()
    if check_demo_balance and reason == "demo_used_up":
        # A prepared request gets the count-specific zero-balance explanation.
        return
    if not allowed:
        raise LicenceError(
            "licence_" + (reason or "unlicensed"), details={"updatesUntil": manager.status().get("updatesUntil")}
        )


async def licence_error(request: Request, error: LicenceError):
    from src.licensing import metrics

    metrics.fault(error, licence_error)
    code = error.code
    wording = code.removeprefix("licence_")
    content = {"code": code, "message": message(wording, error.details.get("updatesUntil")), **error.details}
    if code == "demo_not_enough":
        content["message"] = (
            f"This batch has {error.details['count']} sheets, "
            f"but your demo has {error.details['scansLeft']} scans left. Choose a smaller folder."
        )
    if error.retryAfter is not None:
        content["retryAfter"] = error.retryAfter
    conflict = {"release_first", "no_seats", "demo_not_enough", "demo_folder_changed", "demo_ticket_reused", "rate_limited"}
    blocked = code.startswith(("licence_", "demo_", "template_"))
    return JSONResponse(content, status_code=409 if code in conflict else (403 if blocked else 400))


def require_batch(request: Request, folder=None, *, handwriting=False):
    integrity = getattr(request.app.state, "integrity", None)
    if integrity is not None:
        integrity.require_ok()
    manager = getattr(request.app.state, "licence_manager", None)
    if manager is None:
        require_scan(request)
        return
    from src.licensing.demo import require_batch as check

    if folder is None:
        if manager.enforced:
            manager.batch_context()
        return
    check(manager, folder, handwriting=handwriting)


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

    @router.post("/demo/start")
    async def start_demo(request: Request):
        import json

        try:
            body = json.loads(await content(request))
        except (ValueError, UnicodeError):
            raise LicenceError("bad_request") from None
        if not isinstance(body, dict):
            raise LicenceError("bad_request")
        if get_manager().enforced:
            from src.licensing.legal import current_terms

            current_terms(body.get("terms"))
        return await run_in_threadpool(get_manager().start_demo, body.get("terms"), body.get("contact"))

    @router.post("/activate")
    async def activate(request: Request):
        import json

        try:
            body = json.loads(await content(request))
        except (ValueError, UnicodeError):
            raise LicenceError("bad_request") from None
        if not isinstance(body, dict) or not isinstance(body.get("key"), str) or type(body.get("move", False)) is not bool:
            raise LicenceError("bad_request")
        if get_manager().enforced:
            from src.licensing.legal import current_terms

            current_terms(body.get("terms"))
        return await run_in_threadpool(get_manager().activate, body["key"], body.get("move", False), body.get("terms"))

    @router.post("/terms")
    async def accept_terms(request: Request):
        import json

        try:
            body = json.loads(await content(request))
        except (ValueError, UnicodeError):
            raise LicenceError("bad_request") from None
        return await run_in_threadpool(get_manager().accept_terms, body)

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
        if get_manager().enforced:
            from src.licensing.legal import current_terms

            current_terms(body.get("terms"))
        return await run_in_threadpool(get_manager().offline_request, body.get("key"), body.get("terms"))

    @router.post("/file")
    async def load_file(request: Request):
        return await run_in_threadpool(get_manager().load_licence_file, await content(request))

    return router
