"""Answers for a template save or import that must not simply write (owner, 14 November 2026).

* ``template_changed``: the drawer saved a copy of a template read before someone else saved it (another tab, the
  Results screen's Column order, the designer). 409 with ``code`` ``template_changed`` and the revision the file has
  now; the drawer then combines both changes or asks (web/src/lib/templateMerge.ts).
* ``template_exists``: an imported template has the name of one already here. 409 with ``code`` ``template_exists``
  and that template's id and name; the Templates screen asks "Replace (a backup is kept) / Keep both".

The web client reads ``code`` and ``message`` from the body (web/src/api/http.ts parseError).
"""

from __future__ import annotations

from fastapi.responses import JSONResponse

from src.generic.library import TemplateChanged, TemplateExists


def template_changed(error: TemplateChanged) -> JSONResponse:
    return JSONResponse(
        status_code=409,
        content={
            "code": "template_changed",
            "message": "This template was saved somewhere else (another tab or the Results screen) after you opened it.",
            "revision": error.revision,
        },
    )


def template_exists(error: TemplateExists) -> JSONResponse:
    existing = error.existing
    return JSONResponse(
        status_code=409,
        content={
            "code": "template_exists",
            "message": f"A template named “{existing.get('name')}” already exists.",
            "existing": {"id": existing.get("id"), "name": existing.get("name"), "updated": existing.get("updated")},
        },
    )
