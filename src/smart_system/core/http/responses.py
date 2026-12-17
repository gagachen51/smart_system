"""Uniform JSON response rendering for success, pagination and failures."""

from __future__ import annotations

from typing import Any

from fastapi.responses import JSONResponse

from ..types import Page, Result


def success(data: Any = None, message: str = "OK", *, status_code: int = 200) -> JSONResponse:
    return JSONResponse(
        {"ok": True, "data": data, "message": message},
        status_code=status_code,
    )


def render(result: Result[Any], *, status_code: int | None = None) -> JSONResponse:
    """Render a use-case result.

    Successful results use ``status_code`` when supplied (for example 201).
    Business rejections always use ``result.status_code`` (409 by default) and
    keep the same error envelope as ``AppError``.
    """

    if result.ok:
        code = status_code if status_code is not None else result.status_code
        return JSONResponse(
            {"ok": True, "data": result.data, "message": result.message},
            status_code=code,
        )
    return JSONResponse(
        {
            "ok": False,
            "error": {
                "code": result.code,
                "message": result.message,
                "rule": result.rule,
                "details": result.data,
            },
        },
        status_code=result.status_code,
    )


def render_page(page: Page) -> JSONResponse:
    return JSONResponse({"ok": True, "data": page.as_dict()})
