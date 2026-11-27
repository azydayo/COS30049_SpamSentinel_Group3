"""One error shape for the whole API: {"detail", "field", "rows"}."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


class ApiError(Exception):
    """Raise from any route to return a clean error; rows lists per-row problems (e.g. CSV)."""

    def __init__(self, status: int, detail: str, field: str | None = None, rows: list[dict] | None = None):
        super().__init__(detail)
        self.status = status
        self.detail = detail
        self.field = field
        self.rows = rows


def _body(detail: str, field: str | None = None, rows: list[dict] | None = None) -> dict:
    """The shared response body."""
    return {"detail": detail, "field": field, "rows": rows}


def install_error_handlers(app: FastAPI) -> None:
    """Map ApiError, validation errors and HTTP errors onto the shared shape."""

    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(_body(exc.detail, exc.field, exc.rows), status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        first = exc.errors()[0]
        loc = first.get("loc", ())
        field = str(loc[-1]) if loc else None
        return JSONResponse(_body(first.get("msg", "Invalid request"), field), status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        return JSONResponse(_body(str(exc.detail)), status_code=exc.status_code, headers=exc.headers)
