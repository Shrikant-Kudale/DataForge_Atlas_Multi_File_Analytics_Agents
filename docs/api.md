# API reference

Two of these endpoints also exist as Vercel Node functions with the same contract: `POST /api/llm` (`api/llm.js`) and `GET /api/diagnostics` (`api/diagnostics.js`, with `?probe=1`). The rest are the optional Python API.

All errors use one envelope: `{"error": {"code", "message", "correlation_id"}}`. Interactive docs: `/api/docs`.

| Endpoint | Purpose |
|---|---|
| `GET /api/health` | Liveness, runtime (`local` or `vercel`), orchestrator, LLM providers configured, upload limits |
| `GET /api/ready` | Readiness: analytics engine, thresholds, audit store. Returns 503 when a check fails |
| `POST /api/analyze` | Multipart: `files[]` (a `.gz` suffix means gzip), `goal`, `persona`, `decisions` (JSON), `client_notes` (JSON list). Rows beyond the per-table limit are trimmed with a warning. Returns the full analysis result |
| `GET /api/diagnostics` | What is configured (no secrets), limits, runtime checks, AI providers and why each is or is not active |
| `POST /api/diagnostics/llm` | One tiny live call per active AI provider; returns ok, latency and a plain-language reason for each failure |
| `POST /api/llm` | Local twin of the Vercel function: `{system, user, json}` to the configured AI providers; needs header `x-atlas: 1` |
| `GET /api/thresholds` | The live values from `configs/thresholds.yaml` |
| `GET /api/runs` | Audit log of runs (metadata only; empty on Vercel) |
| `GET /api/metrics` | Prometheus text: request counters and p50/p95 stage latency |
| `DELETE /api/admin/runs` | Clears the audit log. Needs header `X-Admin-Token`; disabled until `API_TOKEN` is set |

Status codes: 400 rejected upload (type, empty), 401 bad admin token, 403 admin disabled, 413 payload too large, 422 invalid options or unreadable data, 429 rate limited, 500 unexpected (details only in logs).
