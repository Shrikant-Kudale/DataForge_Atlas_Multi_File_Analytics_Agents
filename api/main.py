"""App factory: middleware (correlation id, body limit, CORS allowlist, headers), routers, error handlers."""
from __future__ import annotations

import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for p in (str(ROOT), str(ROOT / "src")):
    if p not in sys.path:
        sys.path.insert(0, p)

from fastapi import FastAPI, Request  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402

from configs.settings import Settings, get_settings, load_thresholds  # noqa: E402
from dataforge.adapters.llm_client import build_gateway  # noqa: E402
from dataforge.observability.logging import correlation_id, setup_logging  # noqa: E402
from dataforge.observability.metrics import Metrics  # noqa: E402
from dataforge.services.pipeline import Pipeline  # noqa: E402
from dataforge.storage.database import AuditStore, NullAuditStore  # noqa: E402

from ._deps import RateLimiter  # noqa: E402
from ._errors import envelope, install  # noqa: E402
from ._routers import analyze, diagnostics, health, llm, ops  # noqa: E402


def create_app(settings: Settings | None = None, pipeline: Pipeline | None = None, audit=None) -> FastAPI:
    settings = settings or get_settings()
    setup_logging()
    app = FastAPI(title="DataForge Atlas API", version=health.VERSION, docs_url="/api/docs", openapi_url="/api/openapi.json")
    metrics = Metrics()
    app.state.settings, app.state.metrics = settings, metrics
    app.state.limiter = RateLimiter(settings.rate_limit_per_min)
    app.state.pipeline = pipeline or Pipeline(load_thresholds(settings.thresholds_path), llm=build_gateway(settings), runtime=settings.runtime,
                                              metrics=metrics, max_rows=settings.max_rows)
    try:
        app.state.audit = audit if audit is not None else (AuditStore(settings.audit_db_path) if settings.audit_db_path else NullAuditStore())
    except OSError:
        app.state.audit = NullAuditStore()  # a read-only disk must not stop the API (R8, R9)

    if settings.cors_origins:
        app.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins), allow_methods=["GET", "POST", "DELETE"],
                           allow_headers=["Content-Type", "X-Admin-Token", "X-Request-ID", "X-Atlas"], expose_headers=["X-Request-ID"])

    @app.middleware("http")
    async def guard(request: Request, call_next):
        cid = request.headers.get("x-request-id", "")[:64] or uuid.uuid4().hex[:12]
        token = correlation_id.set(cid)
        try:
            length = request.headers.get("content-length")
            if length and length.isdigit() and int(length) > (settings.max_upload_mb + 1) * 1024 * 1024:
                return envelope(413, "payload_too_large", f"request exceeds {settings.max_upload_mb} MB")
            response = await call_next(request)
            response.headers["X-Request-ID"] = cid
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["Referrer-Policy"] = "no-referrer"
            return response
        finally:
            correlation_id.reset(token)

    install(app)
    for r in (health.router, analyze.router, ops.router, diagnostics.router, llm.router):
        app.include_router(r)
    return app


app = create_app()
