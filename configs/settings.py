"""The only place environment variables are read (R6). No secret has a default."""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from dataforge.core.thresholds import Thresholds

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv(path: Path) -> None:
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _bool(v: str | None, default: bool) -> bool:
    return default if v is None else v.strip().lower() in ("1", "true", "yes", "on")


def _opt(v: str | None) -> str | None:
    return v.strip() if v and v.strip() else None


@dataclass(frozen=True)
class Settings:
    app_env: str
    runtime: str                      # local | vercel
    api_host: str
    api_port: int
    cors_origins: tuple[str, ...]
    max_upload_mb: int
    max_decompressed_mb: int
    max_files: int
    max_rows: int
    hosted: bool
    rate_limit_per_min: int
    llm_enabled: bool
    llm_provider_order: tuple[str, ...]
    llm_model: str
    llm_timeout_s: float
    llm_max_retries: int
    llm_provider_budget_s: float
    openrouter_url: str
    openrouter_api_key: str | None
    pollinations_url: str
    pollinations_model: str
    pollinations_api_key: str | None
    groq_url: str
    groq_api_key: str | None
    groq_model: str
    api_token: str | None
    audit_db_path: str | None
    thresholds_path: str


def build_settings(env: dict[str, str] | None = None) -> Settings:
    e: Any = os.environ if env is None else env
    runtime = "vercel" if e.get("VERCEL") else "local"
    max_mb = int(e.get("MAX_UPLOAD_MB", "25"))
    if runtime == "vercel":
        max_mb = min(max_mb, 4)  # Vercel functions reject request bodies above roughly 4.5 MB
    max_rows = int(e.get("MAX_ROWS", "300000"))
    if runtime == "vercel":
        max_rows = min(max_rows, 100_000)  # keeps a hosted run well inside the function time and memory limits
    audit = _opt(e.get("AUDIT_DB_PATH"))
    return Settings(
        app_env=e.get("APP_ENV", "development"), runtime=runtime,
        api_host=e.get("API_HOST", "127.0.0.1"), api_port=int(e.get("API_PORT", "8000")),
        cors_origins=tuple(o.strip() for o in e.get("CORS_ORIGINS", "").split(",") if o.strip()),
        max_upload_mb=max_mb, max_decompressed_mb=int(e.get("MAX_DECOMPRESSED_MB", "80")), max_files=int(e.get("MAX_FILES", "6")),
        max_rows=max_rows, hosted=runtime == "vercel",
        rate_limit_per_min=int(e.get("RATE_LIMIT_PER_MIN", "30")),
        llm_enabled=_bool(e.get("LLM_ENABLED"), True),
        llm_provider_order=tuple(p.strip() for p in e.get("LLM_PROVIDER_ORDER", "groq,openrouter,pollinations").split(",") if p.strip()),
        llm_model=e.get("LLM_MODEL", "openrouter/free"),
        llm_timeout_s=min(float(e.get("LLM_TIMEOUT_S", "15")), 15.0),
        llm_max_retries=max(0, min(int(e.get("LLM_MAX_RETRIES", "2")), 4)),
        llm_provider_budget_s=max(1.0, min(float(e.get("LLM_PROVIDER_BUDGET_S", "8")), 20.0)),
        openrouter_url=e.get("OPENROUTER_URL", "https://openrouter.ai/api/v1/chat/completions"),
        openrouter_api_key=_opt(e.get("OPENROUTER_API_KEY")),
        pollinations_url=e.get("POLLINATIONS_URL", "https://text.pollinations.ai/openai"),
        pollinations_model=e.get("POLLINATIONS_MODEL", "openai"),
        pollinations_api_key=_opt(e.get("POLLINATIONS_API_KEY")),
        groq_url=e.get("GROQ_URL", "https://api.groq.com/openai/v1/chat/completions"),
        groq_api_key=_opt(e.get("GROQ_API_KEY")),
        groq_model=e.get("GROQ_MODEL", "openai/gpt-oss-20b"),
        api_token=_opt(e.get("API_TOKEN")),
        audit_db_path=audit if audit else (None if runtime == "vercel" else str(ROOT / "data" / "audit.db")),
        thresholds_path=e.get("THRESHOLDS_PATH", str(ROOT / "configs" / "thresholds.yaml")),
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    _load_dotenv(ROOT / ".env")
    return build_settings()


def load_thresholds(path: str | Path) -> Thresholds:
    with open(path, "r", encoding="utf-8") as fh:
        return Thresholds.from_mapping(yaml.safe_load(fh))
