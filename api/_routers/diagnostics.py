"""Self-diagnosis: what is configured, what is reachable, and why not. Never returns a secret value."""
from __future__ import annotations

import platform

from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool

from dataforge.adapters.duck_engine import DuckEngine, engine_version
from dataforge.adapters.llm_client import describe_providers

from .._deps import get_audit, get_settings, rate_limit

router = APIRouter(prefix="/api", tags=["diagnostics"])


@router.get("/diagnostics")
async def diagnostics(request: Request, probe: int = 0, settings=Depends(get_settings), audit=Depends(get_audit)):
    pipe = request.app.state.pipeline
    checks: dict[str, bool] = {}
    try:
        eng = DuckEngine()
        checks["analytics_engine"] = eng.scalar("SELECT 1") == 1
        eng.close()
    except Exception:  # noqa: BLE001 - diagnostics must report, not raise
        checks["analytics_engine"] = False
    checks["thresholds"] = pipe.th is not None
    checks["audit_store"] = bool(audit.ping())
    out = {"status": "ok" if all(checks.values()) else "degraded", "runtime": settings.runtime, "hosted": settings.hosted,
            "orchestrator": pipe.runner.name, "python": platform.python_version(), "duckdb": engine_version(), "checks": checks,
            "limits": {"max_upload_mb": settings.max_upload_mb, "max_decompressed_mb": settings.max_decompressed_mb, "max_files": settings.max_files,
                       "max_rows_per_table": settings.max_rows},
            "llm": {"enabled": settings.llm_enabled, "provider_budget_s": settings.llm_provider_budget_s, "providers": describe_providers(settings)},
            "storage": {"audit_log": "sqlite-wal" if audit.enabled else "disabled (results are kept in the browser)"}}
    gw = pipe.agents.llm
    if probe and request.headers.get("x-atlas") == "1" and gw is not None:
        res = await run_in_threadpool(gw.probe)
        out["probe"] = {"tested": True, "results": res, "any_ok": any(r["ok"] for r in res)}
    return out


@router.post("/diagnostics/llm", dependencies=[Depends(rate_limit)])
async def probe_llm(request: Request):
    gw = request.app.state.pipeline.agents.llm
    if gw is None or not hasattr(gw, "probe"):
        return {"tested": False, "results": [], "message": "No AI provider is active. Add a key (for example GROQ_API_KEY) or set LLM_ENABLED=true."}
    results = await run_in_threadpool(gw.probe)
    return {"tested": True, "results": results, "any_ok": any(r["ok"] for r in results)}
