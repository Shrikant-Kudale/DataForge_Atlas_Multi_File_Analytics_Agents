"""Multi-provider chat client. The only module that talks to LLM endpoints (R2).

Providers are tried in order through a LangChain-core fallback chain. Each call has a hard timeout,
bounded retries with exponential backoff and full jitter, and returns a domain object (R3)."""
from __future__ import annotations

import random
import time
from dataclasses import dataclass
from typing import Any, Callable

import httpx
from langchain_core.runnables import RunnableLambda


class LLMUnavailable(RuntimeError):
    """Every configured provider failed; callers fall back to deterministic output."""


class ProviderError(RuntimeError):
    pass


@dataclass(frozen=True)
class LLMReply:
    text: str
    provider: str
    model: str
    latency_ms: float
    attempts: int


@dataclass(frozen=True)
class Provider:
    name: str
    url: str
    model: str
    api_key: str | None = None
    json_mode_supported: bool = True


class LLMGateway:
    def __init__(self, providers: list[Provider], timeout_s: float = 15.0, max_retries: int = 2, provider_budget_s: float = 8.0,
                 sleep: Callable[[float], None] = time.sleep, rng: Callable[[], float] = random.random,
                 client: httpx.Client | None = None, clock: Callable[[], float] = time.perf_counter) -> None:
        self.providers = providers
        self.timeout_s = min(timeout_s, 15.0)
        self.max_retries = max_retries
        self.provider_budget_s = provider_budget_s  # each provider gets its own window, so a slow one cannot starve the next
        self._sleep, self._rng, self._clock = sleep, rng, clock
        self._client = client or httpx.Client(timeout=self.timeout_s)
        self.last_errors: list[str] = []

    def _call_provider(self, p: Provider, system: str, user: str, json_mode: bool) -> LLMReply:
        body: dict[str, Any] = {"model": p.model, "temperature": 0.2, "max_tokens": 700,
                                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        if json_mode and p.json_mode_supported:
            body["response_format"] = {"type": "json_object"}
        headers = {"Content-Type": "application/json"}
        if p.api_key:
            headers["Authorization"] = f"Bearer {p.api_key}"
        attempts, t0 = 0, self._clock()
        for attempt in range(self.max_retries + 1):
            attempts += 1
            if self._clock() - t0 > self.provider_budget_s:
                raise ProviderError(f"{p.name}: time budget of {self.provider_budget_s:.0f}s used")
            try:
                r = self._client.post(p.url, json=body, headers=headers, timeout=self.timeout_s)
                if r.status_code == 429 or r.status_code >= 500:
                    raise ProviderError(f"{p.name}: HTTP {r.status_code}")  # retryable
                if r.status_code >= 400:
                    self.last_errors.append(f"{p.name}: HTTP {r.status_code}")
                    raise ProviderError(f"{p.name}: HTTP {r.status_code} (not retried)")
                text = (r.json()["choices"][0]["message"]["content"] or "").strip()
                if not text:
                    raise ProviderError(f"{p.name}: empty reply")
                return LLMReply(text, p.name, p.model, (self._clock() - t0) * 1000, attempts)
            except (httpx.HTTPError, KeyError, IndexError, ValueError, ProviderError) as exc:
                fatal = isinstance(exc, ProviderError) and "not retried" in str(exc)
                if fatal or attempt == self.max_retries:
                    raise ProviderError(str(exc)) from exc
                self._sleep(self._rng() * min(4.0, 0.5 * (2 ** attempt)))  # full jitter
        raise ProviderError(f"{p.name}: exhausted")  # pragma: no cover

    def probe(self, timeout_s: float = 8.0) -> list[dict[str, Any]]:
        """One tiny live call per provider, no retries, with the failure explained in plain words. Never includes keys."""
        out: list[dict[str, Any]] = []
        for p in self.providers:
            body: dict[str, Any] = {"model": p.model, "max_tokens": 8, "temperature": 0,
                                    "messages": [{"role": "user", "content": "Reply with the single word OK."}]}
            headers = {"Content-Type": "application/json", **({"Authorization": f"Bearer {p.api_key}"} if p.api_key else {})}
            t0, ok, detail = self._clock(), False, ""
            try:
                r = self._client.post(p.url, json=body, headers=headers, timeout=timeout_s)
                if r.status_code in (401, 403):
                    detail = f"HTTP {r.status_code}: the key was rejected or lacks access"
                elif r.status_code == 404:
                    detail = "HTTP 404: the endpoint URL or model name is wrong"
                elif r.status_code == 429:
                    detail = "HTTP 429: rate limited or out of free quota"
                elif r.status_code >= 500:
                    detail = f"HTTP {r.status_code}: the provider is overloaded or down"
                elif r.status_code >= 400:
                    detail = f"HTTP {r.status_code}"
                else:
                    ok = bool((r.json()["choices"][0]["message"]["content"] or "").strip())
                    detail = "answered" if ok else "answered with an empty reply"
            except httpx.TimeoutException:
                detail = f"no answer within {timeout_s:.0f}s"
            except httpx.ConnectError:
                detail = "cannot reach the provider from this server (network or DNS)"
            except httpx.HTTPError:
                detail = "network error talking to the provider"
            except (KeyError, IndexError, ValueError):
                detail = "unexpected reply format"
            out.append({"provider": p.name, "model": p.model, "ok": ok, "latency_ms": round((self._clock() - t0) * 1000), "detail": detail})
        return out

    def complete(self, system: str, user: str, json_mode: bool = False) -> LLMReply:
        if not self.providers:
            raise LLMUnavailable("no LLM provider is configured")
        runnables = [RunnableLambda(lambda _x, p=p: self._call_provider(p, system, user, json_mode)) for p in self.providers]
        chain = runnables[0].with_fallbacks(runnables[1:], exceptions_to_handle=(ProviderError,)) if len(runnables) > 1 else runnables[0]
        try:
            return chain.invoke(None)
        except ProviderError as exc:
            raise LLMUnavailable(str(exc)) from exc


def build_gateway(settings: Any) -> LLMGateway | None:
    """Pollinations needs no key, so it is the zero-config default. OpenRouter and Groq need a key."""
    if not settings.llm_enabled:
        return None
    available: dict[str, Provider] = {
        "pollinations": Provider("pollinations", settings.pollinations_url, settings.pollinations_model, settings.pollinations_api_key, json_mode_supported=False),
    }
    if settings.openrouter_api_key:
        available["openrouter"] = Provider("openrouter", settings.openrouter_url, settings.llm_model, settings.openrouter_api_key)
    if settings.groq_api_key:
        available["groq"] = Provider("groq", settings.groq_url, settings.groq_model, settings.groq_api_key)
    chosen = [available[n] for n in settings.llm_provider_order if n in available]
    return LLMGateway(chosen, settings.llm_timeout_s, settings.llm_max_retries, settings.llm_provider_budget_s) if chosen else None


def describe_providers(settings: Any) -> list[dict[str, Any]]:
    """What is configured, without any secret values: used by the diagnostics endpoint."""
    rows = [
        {"name": "pollinations", "model": settings.pollinations_model, "needs_key": False, "has_key": bool(settings.pollinations_api_key), "env_key": "POLLINATIONS_API_KEY"},
        {"name": "openrouter", "model": settings.llm_model, "needs_key": True, "has_key": bool(settings.openrouter_api_key), "env_key": "OPENROUTER_API_KEY"},
        {"name": "groq", "model": settings.groq_model, "needs_key": True, "has_key": bool(settings.groq_api_key), "env_key": "GROQ_API_KEY"},
    ]
    order = list(settings.llm_provider_order)
    for r in rows:
        r["active"] = settings.llm_enabled and r["name"] in order and (r["has_key"] or not r["needs_key"])
        r["position"] = order.index(r["name"]) + 1 if r["name"] in order else None
    return sorted(rows, key=lambda r: (r["position"] is None, r["position"] or 0))
