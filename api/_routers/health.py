from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from dataforge.adapters.duck_engine import DuckEngine

from .._deps import get_audit, get_settings

router = APIRouter(prefix="/api", tags=["health"])
VERSION = "1.0.0"


@router.get("/health")
def health(request: Request, settings=Depends(get_settings), audit=Depends(get_audit)):
    pipe = request.app.state.pipeline
    gw = pipe.agents.llm
    return {"status": "ok", "version": VERSION, "runtime": settings.runtime, "orchestrator": pipe.runner.name,
            "storage": {"audit_log": "sqlite-wal" if audit.enabled else "disabled (browser IndexedDB holds results)"},
            "llm": {"enabled": gw is not None, "providers": [p.name for p in getattr(gw, "providers", [])]},
            "hosted": settings.hosted,
            "limits": {"max_upload_mb": settings.max_upload_mb, "max_decompressed_mb": settings.max_decompressed_mb, "max_files": settings.max_files,
                       "max_rows_per_table": settings.max_rows}}


@router.get("/ready")
def ready(request: Request, audit=Depends(get_audit)):
    checks: dict[str, bool] = {}
    try:
        eng = DuckEngine()
        checks["analytics_engine"] = eng.scalar("SELECT 1") == 1
        eng.close()
    except Exception:  # noqa: BLE001 - readiness must report, not raise
        checks["analytics_engine"] = False
    checks["thresholds"] = request.app.state.pipeline.th is not None
    checks["audit_store"] = bool(audit.ping())
    ok = all(checks.values())
    return JSONResponse(status_code=200 if ok else 503, content={"status": "ready" if ok else "unavailable", "checks": checks})
