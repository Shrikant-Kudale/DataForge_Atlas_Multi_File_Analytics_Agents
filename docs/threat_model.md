# Threat and failure model

The analysis runs in the visitor's browser, so uploaded files are never sent to a server. Rows below that mention the Python API apply only if you run it.

| Threat or failure | Control | Where tested |
|---|---|---|
| Hostile upload names, wrong types | `safe_filename`, extension allow-list | tests/security |
| XML entity expansion | DOCTYPE and ENTITY declarations rejected | tests/unit/test_ingest, tests/security |
| Oversized upload | per-request limit with a plain-language 413; browser gzip and row sampling; hosted row cap | tests/api, tests/unit/test_upload_limits |
| Zip bomb | gzip bodies are unpacked under a hard cap (`MAX_DECOMPRESSED_MB`) | tests/unit/test_upload_limits, tests/api |
| SQL injection through column or table names | every identifier quoted; SQL only from fixed templates | tests/unit/test_core_rules, tests/security |
| Prompt injection through goal text or column names | control characters stripped, length capped, names filtered, model output validated against candidate ids | tests/integration |
| Model invents a number | numeric grounding guard; falls back to template | tests/integration, eval/benchmarks/grounding |
| Model picks a KPI that does not exist | selection must be a subset of generated ids | tests/unit |
| Bad join silently multiplies rows | fan-out guard, root row-count invariant; a human cannot override it | tests/integration |
| Personal data or raw rows reach an AI provider | prompts are built only from calculated facts and generated names; emails and long numbers are masked or redacted; tested with a recording fake | engine.test.ts, tests/integration |
| Anyone calls `/api/llm` directly and spends the key's quota | same-site and app-header checks, 20 KB input limit, about 900 tokens a call. This is not authentication: add a Vercel Firewall rate limit or set `LLM_ENABLED=false` | tests/node/functions.test.mjs |
| A key is shown to the browser | keys exist only in function environment variables; no response contains one; the audit rejects `NEXT_PUBLIC_*KEY` variables | tests/node, scripts/audit_release.py |
| A wrong key type (xAI instead of Groq) | the System check page explains it without revealing the key | tests/node |
| PII reaches a prompt or a log | masking, redaction, prompts built from schema and aggregates only | tests/integration, tests/security |
| LLM provider outage or slowness | 15 s timeout, jittered backoff, 10 s window per provider, deterministic fallback | tests/unit/test_llm_client |
| Secrets in responses or repo | no defaults, never echoed, audit script scans for key patterns | tests/security, scripts/audit_release.py |
| Audit disk failure | store failure never blocks the result | tests/api |

Out of scope in this release: authentication of end users (the demo is public by design), multi-instance rate limiting (the limiter is in-process), encryption at rest for the optional audit log (it holds no user data).
