"""One error envelope for every failure. Tracebacks are logged, never returned."""
from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from dataforge.observability.logging import correlation_id
from dataforge.security.sanitize import PayloadTooLarge, UploadRejected
from dataforge.services.pipeline import AnalysisError

log = logging.getLogger("dataforge.api")


def envelope(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message, "correlation_id": correlation_id.get()}})


class HttpError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        self.status, self.code, self.message = status, code, message


def install(app: FastAPI) -> None:
    @app.exception_handler(HttpError)
    async def _http(_: Request, exc: HttpError):
        return envelope(exc.status, exc.code, exc.message)

    @app.exception_handler(UploadRejected)
    async def _upload(_: Request, exc: UploadRejected):
        return envelope(400, "upload_rejected", str(exc))

    @app.exception_handler(PayloadTooLarge)
    async def _too_large(_: Request, exc: PayloadTooLarge):
        return envelope(413, "payload_too_large", str(exc))

    @app.exception_handler(AnalysisError)
    async def _analysis(_: Request, exc: AnalysisError):
        return envelope(422, "analysis_failed", str(exc))

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        first = exc.errors()[0] if exc.errors() else {}
        loc = ".".join(str(x) for x in first.get("loc", []) if x != "body")
        return envelope(422, "invalid_request", f"{loc}: {first.get('msg', 'invalid input')}" if loc else "invalid input")

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception):
        log.exception("unhandled error")
        return envelope(500, "internal_error", "Something went wrong. Quote the correlation id when reporting it.")
