from __future__ import annotations

import json
import logging

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import ValidationError

from dataforge.schemas.requests import AnalyzeOptions
from dataforge.schemas.responses import AnalysisResult
from dataforge.security.sanitize import UploadRejected, gunzip_capped, safe_filename, sanitize_notes, split_gz
from dataforge.storage.models import RunRecord

from .._deps import get_audit, get_metrics, get_pipeline, get_settings, rate_limit
from .._errors import HttpError

log = logging.getLogger("dataforge.api.analyze")
router = APIRouter(prefix="/api", tags=["analyze"])


@router.post("/analyze", response_model=AnalysisResult, dependencies=[Depends(rate_limit)])
async def analyze(files: list[UploadFile] = File(...), goal: str = Form(""), persona: str = Form("executive"),
                  decisions: str = Form("{}"), client_notes: str = Form("[]"), settings=Depends(get_settings), pipeline=Depends(get_pipeline),
                  audit=Depends(get_audit), metrics=Depends(get_metrics)):
    if not files or len(files) > settings.max_files:
        raise HttpError(422, "invalid_request", f"send between 1 and {settings.max_files} files")
    try:
        opts = AnalyzeOptions(goal=goal, persona=persona, decisions=json.loads(decisions or "{}"))
    except (ValidationError, json.JSONDecodeError, TypeError) as exc:
        raise HttpError(422, "invalid_request", f"options are invalid: {str(exc)[:160]}") from exc
    limit, total, expanded, payload = settings.max_upload_mb * 1024 * 1024, 0, 0, []
    cap = settings.max_decompressed_mb * 1024 * 1024
    for f in files:
        base, gz = split_gz(f.filename or "")
        name = safe_filename(base)
        data = await f.read(limit + 1)
        total += len(data)
        if total > limit:
            raise HttpError(413, "payload_too_large", f"the upload is over {settings.max_upload_mb} MB even after compression; send fewer or smaller files")
        if not data:
            raise UploadRejected(f"{name} is empty")
        if gz:
            data = gunzip_capped(data, cap - expanded)
        expanded += len(data)
        if expanded > cap:
            raise HttpError(413, "payload_too_large", f"the files add up to more than {settings.max_decompressed_mb} MB once unpacked")
        payload.append((name, data))
    try:
        notes = sanitize_notes(json.loads(client_notes or "[]"))
    except json.JSONDecodeError:
        notes = []
    metrics.inc("analyze_requests")
    with metrics.timer("analyze_total"):
        result = await run_in_threadpool(pipeline.run, payload, opts.goal, opts.persona, dict(opts.decisions), notes)
    try:  # persistence is never on the decision path (R8)
        audit.record_run(RunRecord(result.run_id, result.generated_at, result.persona, len(payload), len(result.tables), len(result.links),
                                   result.rows_total, result.timings_ms.get("total", 0.0), result.narrative.source, "ok"))
    except Exception:  # noqa: BLE001
        log.warning("audit write failed; analysis result is unaffected")
    return result


@router.get("/thresholds")
def thresholds(pipeline=Depends(get_pipeline)):
    return pipeline.th.public_dict()
