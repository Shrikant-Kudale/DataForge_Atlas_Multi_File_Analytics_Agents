# Architecture

Everything a visitor needs runs in their browser. The only server code is two small Vercel functions that hold AI keys.

```
frontend/engine   the browser engine (TypeScript): rules modules + a LangGraph.js workflow, run in a Web Worker
frontend/app      pages and components (Next.js static export)
api/llm.js        POST /api/llm: calls Groq, OpenRouter or Pollinations with keys from environment variables
api/diagnostics.js GET /api/diagnostics: what is configured (no secrets); ?probe=1 sends one tiny test request per provider
src/dataforge     the Python reference engine (same rules): used for benchmarks, the parity check and the optional local API
```

Rules enforced: the rule modules of both engines have no network, storage or page access, and only adapters import SDKs (checked by `scripts/audit_release.py`).

## Runtime shapes

| | Local | Vercel |
|---|---|---|
| App and analysis | `npm run dev`, runs in the browser | static export from `frontend/out`, runs in the browser |
| AI helper | `python dev.py` provides `/api/llm` and `/api/diagnostics` (FastAPI) | `api/llm.js` and `api/diagnostics.js` |
| Results | browser IndexedDB | browser IndexedDB |
| If the AI helper is missing | the app writes the summary automatically and says so | same |

## Decision path

1. Read every file to flat tables; nested lists become child tables joined by structural keys.
2. Profile columns (type, role, personal data). NaN, infinity and out-of-range numbers are left out and counted.
3. Score every plausible column pair across files and test each candidate join for unmatched rows and row repetition.
4. Combine along many-to-one chains from the finest-grain table; the result must have exactly as many rows as the main table.
5. Generate candidate numbers from fixed templates; choose by audience, goal words and (optionally) an AI helper restricted to those candidates.
6. Calculate, build facts, write the summary (AI text only if every number is grounded), assemble the report.

## Parity

`python scripts/parity_check.py` runs the Python and the browser engine on the same files and compares everything but the wording of two warnings.
