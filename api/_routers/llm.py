"""Local counterpart of the Vercel function api/llm.js: the browser app asks this route to talk to the AI providers, so keys stay on the server."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from dataforge.adapters.llm_client import LLMUnavailable

from .._deps import rate_limit
from .._errors import HttpError

router = APIRouter(prefix="/api", tags=["ai"])


class LlmRequest(BaseModel):
    system: str = Field(max_length=12000)
    user: str = Field(max_length=12000)
    json_mode: bool = Field(default=False, alias="json")


@router.post("/llm", dependencies=[Depends(rate_limit)])
async def llm(request: Request, body: LlmRequest):
    if request.headers.get("x-atlas") != "1":
        raise HttpError(403, "forbidden", "This endpoint is for the DataForge app only.")
    gw = request.app.state.pipeline.agents.llm
    if gw is None:
        raise HttpError(503, "ai_unavailable", "No AI provider is active. Add GROQ_API_KEY to your .env file.")
    try:
        r = await run_in_threadpool(gw.complete, body.system, body.user, body.json_mode)
    except LLMUnavailable as exc:
        raise HttpError(502, "ai_unavailable", str(exc)) from exc
    return {"text": r.text, "provider": r.provider, "model": r.model, "ms": round(r.latency_ms)}
