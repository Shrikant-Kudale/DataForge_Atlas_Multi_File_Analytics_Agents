from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse

from .._deps import get_audit, get_metrics, require_admin

router = APIRouter(prefix="/api", tags=["ops"])


@router.get("/metrics", response_class=PlainTextResponse)
def metrics(m=Depends(get_metrics)):
    return m.render_prometheus()


@router.get("/runs")
def runs(audit=Depends(get_audit)):
    return {"enabled": audit.enabled, "runs": audit.list_runs(50)}


@router.delete("/admin/runs", dependencies=[Depends(require_admin)])
def delete_runs(audit=Depends(get_audit)):
    return {"deleted": audit.delete_all()}
