<div align="center">

# DataForge Atlas

**Drop in a CSV, a JSON file and an XML feed. DataForge works out how they connect, then builds you a dashboard and a plain-English report. It all runs in your browser.**

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://docs.python.org/3/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.168-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Pydantic](https://img.shields.io/badge/Pydantic-2.14-E92063?logo=pydantic&logoColor=white)](https://docs.pydantic.dev/)
[![DuckDB](https://img.shields.io/badge/DuckDB-2.0-FFF000?logo=duckdb&logoColor=black)](https://duckdb.org/docs/)
[![LangGraph](https://img.shields.io/badge/LangGraph-1.3-1C3C3C?logo=langchain&logoColor=white)](https://langchain-ai.github.io/langgraph/)
[![LangChain](https://img.shields.io/badge/langchain--core-1.9-1C3C3C?logo=langchain&logoColor=white)](https://python.langchain.com/docs/)
[![LangGraph.js](https://img.shields.io/badge/LangGraph.js-1.8-1C3C3C?logo=langchain&logoColor=white)](https://langchain-ai.github.io/langgraphjs/)
[![Node.js](https://img.shields.io/badge/Node.js-functions-339933?logo=nodedotjs&logoColor=white)](https://vercel.com/docs/functions/runtimes/node-js)
[![Next.js](https://img.shields.io/badge/Next.js-14-000000?logo=nextdotjs&logoColor=white)](https://nextjs.org/docs)
[![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.6-3178C6?logo=typescript&logoColor=white)](https://www.typescriptlang.org/docs/)
[![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-3.4-06B6D4?logo=tailwindcss&logoColor=white)](https://tailwindcss.com/docs)
[![SQLite](https://img.shields.io/badge/SQLite-WAL-003B57?logo=sqlite&logoColor=white)](https://www.sqlite.org/wal.html)
[![Vercel](https://img.shields.io/badge/Vercel-deploy-000000?logo=vercel&logoColor=white)](https://vercel.com/docs)
[![Pollinations](https://img.shields.io/badge/Pollinations-text_API-6B7A8F)](https://github.com/pollinations/pollinations)
[![OpenRouter](https://img.shields.io/badge/OpenRouter-optional-6B7A8F)](https://openrouter.ai/docs)
[![Groq](https://img.shields.io/badge/Groq-optional-F55036)](https://console.groq.com/docs)
[![pytest](https://img.shields.io/badge/pytest-29_tests-0A9EDC?logo=pytest&logoColor=white)](https://docs.pytest.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-3E8E8A)](LICENSE)

</div>

---

## 🎯 Problem Statement, Constraints & Threat/Failure Model

Business data rarely arrives as one clean table. It is a CSV export, a JSON dump from an API and an XML feed, each with its own key names, formats and nesting: `customer_id` in one file is `CustRef` in another, padded with zeros, in a different case. Most tools handle one file at a time and cannot say how files relate. The costly failure is a **bad join**: it repeats rows, every total is then wrong, and the dashboard still looks fine.

**Constraints the system is built around**

- It must be usable by someone who is not a data person: plain words, no formulas on the surface, big obvious buttons.
- It must work on a free static host with no server of ours that can fail: the analysis runs in the visitor's browser.
- Files are private. They are never uploaded; only a short list of already-calculated facts can reach an AI helper.
- Files are messy: ragged rows, NaN and infinity, nested lists, free text, personal data.
- A language model may help with wording, but it may never compute a number, write SQL or decide a connection.

**Failure model (details in [docs/threat_model.md](docs/threat_model.md))**

| Failure | Control |
|---|---|
| A join repeats rows | row-multiplication guard and a combined-table row-count check; a person cannot override it |
| A model invents a number | every number in its text is checked against the calculated results; otherwise automatic text is used |
| A model picks a number that does not exist | its choice must be a subset of the numbers we generated |
| Hostile identifiers or XML | identifiers are never evaluated, DOCTYPE and entity declarations are refused |
| AI provider outage or wrong key | per-provider time limit, fallback order, then built-in text; the System check page says exactly what is wrong |
| The key leaks | keys exist only in the Vercel function's environment; nothing public can carry a key (audited) |
| Someone calls `/api/llm` directly | same-site and header checks stop casual misuse, but they are not authentication; see limitations |

## 💡 Solution Architecture & HCI Design Philosophy

A LangGraph workflow (LangGraph.js, in a Web Worker) routes five workers: **reader, matchmaker, planner, calculator, writer**. Routing is deterministic. Rules do the work and models only advise in two optional steps, both validated. A Python version of the same engine is the reference used for benchmarks and a local API, and the two are tested to give identical answers.

![Architecture](docs/assets/architecture_overview.png)

**Interface principles**

- *Plain language first.* No formulas, scores or jargon on the surface. Each number says what it is for, in one line, and "How this is worked out" is one click away.
- *Three steps, one screen.* Add files, say who it is for, press the big button. A live progress screen shows each helper working.
- *You are in charge of connections.* Uncertain ones are phrased as a question with Yes and No buttons; the one decision that would make totals wrong (repeating rows) is explained and not offered.
- *Always honest about confidence.* Each number shows how sure we are the files line up; summaries are marked as AI-written or automatic and "numbers checked".
- *Never an empty screen, never a dead end.* The engine needs no server, so the app works offline-ish once loaded; AI trouble degrades to automatic text with a calm notice.

## 📊 Data Pipeline, Validation Rules & Storage Schema

| Stage | What happens | Fails closed on |
|---|---|---|
| Read | CSV, TSV, JSON, NDJSON, XML, text, optionally `.gz`, to flat tables; nested lists become child tables with structural keys | empty file, invalid syntax, XML DOCTYPE or ENTITY, a gzip that expands past 400 MB. Rows beyond the per-table limit are trimmed with a visible warning (default 300,000 per table) |
| Profile | type, role (identifier, measure, category, date, text), personal-data detection | NaN, infinity and out-of-range numbers are left out and counted in a warning |
| Match | score every column pair across files | non-finite scores become 0 |
| Validate | row-weighted orphan rate and row-multiplication per candidate join | fan-out above 1.05; orphans above 10% need a person |
| Combine | hash joins along many-to-one chains from the finest-grain table | the combined table must have exactly as many rows as the main table |
| Calculate | fixed templates over named columns; no text is ever evaluated | non-finite results are dropped |
| Write | an AI text is accepted only if every number in it is grounded | any ungrounded number |

**Storage.** Results live in the browser (IndexedDB, with a localStorage fallback) and nothing else is stored. The optional Python API keeps only run metadata in SQLite with WAL, created by versioned migrations (`src/dataforge/storage/migrations`).

## 🏗️ System Architecture Diagram

```mermaid
flowchart LR
  USER["You: files, audience, goal"] --> UI["Next.js app in your browser"]
  subgraph BROWSER["Inside your browser tab"]
    UI --> W["Web Worker"]
    W --> SUP{"LangGraph supervisor"}
    SUP --> ING["Reader"]
    SUP --> REL["Matchmaker"]
    SUP --> REQ["Planner"]
    SUP --> KPI["Calculator"]
    SUP --> INS["Writer"]
    ING --> ENG["Rules engine in TypeScript"]
    REL --> ENG
    KPI --> ENG
  end
  UI --> IDB[("Browser IndexedDB")]
  REQ -.->|optional| FN["Vercel Node function /api/llm"]
  INS -.->|optional| FN
  FN --> G["Groq: your key and model"]
  FN --> O["OpenRouter"]
  FN --> P["Pollinations"]
  PY["Python reference engine and FastAPI"] -.->|same tests, parity checked| ENG
```

## 🔄 End-to-End Execution & Agentic Workflow

```mermaid
sequenceDiagram
  actor U as You
  participant UI as App in your browser
  participant W as Worker with LangGraph
  participant F as Vercel function
  participant M as AI provider
  U->>UI: add files, pick audience, press Build
  UI->>F: GET /api/diagnostics (is the AI helper ready?)
  F-->>UI: providers and whether keys exist, never the keys
  UI->>W: files as bytes
  loop until every stage is done
    W->>W: supervisor routes to the next helper
    W-->>UI: live progress
  end
  W->>F: choose key numbers (optional, facts only)
  F->>M: request with your key
  M-->>F: reply
  F-->>W: text
  W->>W: validate against the numbers we generated
  W->>F: write summary (optional, facts only)
  F-->>W: text
  W->>W: accept only if every number is grounded
  W-->>UI: dashboard, connections, report
  UI->>UI: save in this browser
  U->>UI: say yes or no to a connection
  UI->>W: run again with your decisions
```

## 🧮 Core Algorithms, Mathematical Formulations & Cutoffs

(These stay behind "How this is worked out" in the app; here they are for reviewers.) For a candidate child column `c` and parent key `p`:

```
score = 0.25·name + 0.5·overlap + 0.15·card + 0.1·type
overlap = containment × min(1, distinct(c) / 20)
containment = (child rows whose normalised key exists in p) / (child rows with a key)
card = 1.0 if c is not unique (many-to-one), 0.6 if both are unique
```

`name` compares token sets (`CustomerRef` and `cust_no` both reduce to `{cust, id}`) with prefix matching and trigram Dice; a bare `id` carries no name evidence. Keys are normalised once, by one function, which feeds scoring, validation and the joins. Above 20,000 distinct keys, containment uses deterministic checksum (CRC-32) sampling.

![Scoring](docs/assets/relationship_scoring.png)

| Cutoff | Value | Why |
|---|---|---|
| accept | 0.71 | maximises mean F1 on train seeds 0 to 19 (`eval/select_thresholds.py`) |
| review | 0.65 | 5th percentile of gold-link scores on train seeds, rounded down to 0.05 |
| one-to-one name evidence | 0.5 | ablation `no one to one rule` costs F1 |
| min distinct for full evidence | 20 | ablation `no evidence factor` costs F1; stops small-domain columns such as quantity matching ids |
| max fan-out / max orphan | 1.05 / 10% | priors; see limitations |

**Join guard.** `fan-out = rows after a LEFT JOIN / rows before`. **Number check.** every number in a summary must equal, after rounding to the digits shown, some calculated value (also as a percentage or in K, M, B). **Drivers.** for additive numbers the Shapley value of a segment equals its change, so the largest month-over-month contributors are the largest segment changes. The same thresholds file (`configs/thresholds.yaml`) feeds both engines; `scripts/sync_thresholds.py` copies it for the browser and the audit fails if they differ.

## 📈 Experimental Evaluation, Baselines & Visuals

![Baseline ladder](docs/assets/baseline_ladder.png)

| Method | Precision | Recall | F1 (mean ± std) | F1 95% interval |
|---|---:|---:|---:|---:|
| No links | 0.000 | 0.000 | 0.000 ± 0.000 | 0.000 to 0.000 |
| Random candidate | 0.565 | 0.870 | 0.681 ± 0.138 | 0.623 to 0.740 |
| Name match only | 1.000 | 0.780 | 0.863 ± 0.128 | 0.812 to 0.912 |
| Value overlap only | 0.725 | 0.917 | 0.806 ± 0.185 | 0.726 to 0.881 |
| Learned logistic | 0.933 | 0.983 | 0.955 ± 0.089 | 0.917 to 0.986 |
| **Atlas, accept band** | 1.000 | 0.880 | 0.932 ± 0.070 | 0.903 to 0.961 |
| Atlas, accept + review | 1.000 | 0.890 | 0.939 ± 0.057 | 0.917 to 0.961 |

The simple learned baseline scores 0.955 against 0.932 for the automatic rules. That difference is smaller than the spread between datasets, so it is reported rather than hidden. The rules stay because each decision can be explained in a sentence.

![Ablations](docs/assets/ablation_delta.png)

| Variant | Precision | Recall | F1 | Change in F1 |
|---|---:|---:|---:|---:|
| full | 1.000 | 0.880 | 0.932 | +0.000 |
| no name | 0.983 | 0.873 | 0.922 | -0.010 |
| no overlap | 1.000 | 0.780 | 0.863 | -0.069 |
| no card | 1.000 | 0.780 | 0.863 | -0.069 |
| no type | 1.000 | 0.850 | 0.911 | -0.021 |
| no evidence factor | 0.798 | 0.880 | 0.828 | -0.104 |
| no one to one rule | 0.950 | 0.880 | 0.903 | -0.029 |
| no key normalisation | 1.000 | 0.880 | 0.932 | +0.000 |

Key normalisation barely changes F1 here because other features carry the score, but it raises the mean row containment of true connections from 0.923 to 0.976, which keeps joins complete.

![Threshold sensitivity](docs/assets/threshold_sensitivity.png)

**Two engines, same answers.** The app runs the TypeScript engine; the accuracy and ablation experiments above ran on the Python engine. `python scripts/parity_check.py` runs both on the same files and compares tables, columns, connection scores and decisions, the combined row count, every key number and the written summary. It passes on all six test datasets, including one with human decisions applied.

**Speed.** The browser engine analysed a 300,000-row CSV in about 1.9 seconds in the benchmark; the Python reference engine is slower (see below).

Browser engine (the one the app runs), v22.23.5, 1 CPU core(s), no AI helper (milliseconds, p50 over repeated runs).

| Input | Rows | Total p50 | Reading and profiling | Calculating |
|---|---:|---:|---:|---:|
| sample (5 files, mixed formats) | 6,361 | 74 | 43 | 9 |
| 10,000-row CSV | 10,000 | 56 | 29 | 11 |
| 50,000-row CSV | 50,000 | 271 | 171 | 57 |
| 150,000-row CSV | 150,000 | 984 | 609 | 197 |
| 300,000-row CSV | 300,000 | 1915 | 1201 | 476 |

![Latency](docs/assets/latency_breakdown.png)

Latency without any model call, on 1 CPU core(s), Python 3.12.3, DuckDB 2.0.1 (milliseconds; run a few times per size, so p95 is rough).

| Rows | Ingest p50 | Relationships p50 | KPI p50 | Total p50 | Total p95 |
|---:|---:|---:|---:|---:|---:|
| 2,416 | 19 | 7 | 51 | 82 | 85 |
| 8,948 | 66 | 21 | 97 | 190 | 223 |
| 34,935 | 317 | 95 | 305 | 725 | 776 |
| 86,813 | 841 | 232 | 698 | 1784 | 1812 |

**Grounding guard.** On 10 template narratives, corrupting one number at a time, the guard flagged 140 of 140 corruptions and flagged 0 of 10 untouched narratives. This measures the guard, not a language model.

### Evaluation Card

| Field | Value |
|---|---|
| **Task** | Find foreign-key relationships between files of different formats (CSV, nested JSON, XML, free text) without being told the schema. |
| **Intended use** | Proposing links for a person to confirm, then building KPIs over the linked data. Not for unattended joins of sensitive data. |
| **Data** | 40 synthetic multi-file e-commerce datasets from `eval/synth.py` (seeds 0 to 39): 20 train, 20 test, three naming styles, optional orphans, key-format noise and decoy columns. 82 gold links in the test split. Generated, not real. |
| **Metrics** | Link-level precision, recall and F1 per dataset, mean ± std over the 20 test datasets, 95% bootstrap interval in `eval/results/baselines.json`. |
| **Baselines** | No links, random candidate, name match only, value overlap only, learned logistic regression, and Atlas (accept band, and accept plus review). |
| **Protocol** | Accept and review cutoffs, baseline thresholds and the logistic weights were fitted on train seeds only. Every number reported is from the test seeds. Candidate pruning (row-weighted containment of at least 0.2) is shared by all methods. |
| **Headline result** | Atlas accept band F1 0.932 (precision 1.000, recall 0.880); the learned logistic baseline reaches 0.955. The gap is inside the spread between datasets. |
| **Candidate ceiling** | 100% of gold links survive candidate pruning, so recall is not capped by candidate generation. |
| **Known failure modes** | Free-text entity links (a column named `entity` against `sku`) have no name evidence, so some stay in the review band. Two unique integer id columns overlap by chance; a name-evidence rule demotes them to review. |
| **Not measured** | Real-world data, LLM-written text quality or latency, tables beyond roughly 90,000 rows, non-English column names. |
| **Leakage controls** | Train and test seeds are disjoint. The generator is shared, so scores measure recovery of this generator, not generalisation to unseen data shapes. |
| **Reproduce** | `make eval` then `make demo-data` then `make readme`. |


## 🚀 Dual-Runtime Quick Start

**Local, in VS Code (`localhost`)**

```bash
cd frontend && npm install && npm run dev      # the whole app, at http://localhost:3000, no Python needed
```

For the AI helper locally, also run the Python server (it plays the role of the Vercel function):

```bash
python -m pip install -r requirements-dev.txt
cp .env.example .env                            # add GROQ_API_KEY and GROQ_MODEL if you have them
python dev.py                                   # API on 127.0.0.1:8000 plus the app on :3000
```

Run `make test` (Python), `make test-web` (browser engine), `make test-fn` (Vercel functions), `make parity` and `make audit`: 29 automated tests in total.

**Live on Vercel (`*.vercel.app`)**

1. Import the repository in Vercel. `vercel.json` builds the static app (`frontend/out`) and deploys two Node functions, `api/llm.js` and `api/diagnostics.js`. Nothing Python is deployed.
2. In **Settings, Environment Variables** add `GROQ_API_KEY` (a key from console.groq.com, starting `gsk_`) and `GROQ_MODEL` (for example `openai/gpt-oss-120b`). `GROK_API_KEY` and `GROK_MODEL` are accepted too. Optional: `OPENROUTER_API_KEY`, `POLLINATIONS_API_KEY`, `LLM_PROVIDER_ORDER`.
3. **Redeploy.** Variables only apply to new deployments.
4. Open the site, click **AI helper** in the top bar (or More, System check) and press **Test it now**. It sends one tiny real request per provider and says in plain words what, if anything, is wrong (a missing key, a rejected key, an xAI key where a Groq key belongs, a rate limit).

Without any key the app still works fully; only the wording of the summary is automatic.

## 📁 Repository Architecture

```text
frontend/
  app/                 six pages: Start, Dashboard, How files connect, Your data, plus More: proof, behind the scenes, system check
  components/          shell, live progress, cards, connection map, stress test
  engine/              the browser engine: ingest, profile, relationships, joins, kpi, insights, pipeline (LangGraph.js), worker, runner, tests, bench
  lib/                 store, charts, exports, plain-language helpers, theme
  public/              samples/ (example files), demo/eval.json (evaluation results)
api/
  llm.js, diagnostics.js   the two Vercel Node functions (plain CommonJS, no dependencies)
  _lib/llm-core.js         provider logic shared by both
  main.py, _routers/ ...   the Python API (local use and programmatic access; not deployed to Vercel)
src/dataforge/         the Python reference engine: core/ (pure rules), adapters/, services/, schemas/, storage/, security/, observability/
configs/               thresholds.yaml (all tunable cutoffs), settings.py (the only Python env reader)
eval/                  synth data, baselines, ablations, benchmarks, plots, results/ (committed)
tests/                 unit, integration, api, security, regression (Python) and node/ (functions)
scripts/               parity_check.py, audit_release.py, render_readme.py, sync_thresholds.py, export_demo.py
docs/                  api, architecture, threat model, runbook, evaluation, assets/
data/samples/          the committed synthetic example
```

## 🔍 Known Limitations & Docs-vs-Code Audit

**Limitations, stated plainly**

- **Synthetic evidence only.** Every benchmark comes from the generator in `eval/synth.py`: it shows the scorer recovers those links, not that it will on your data. The "needs your OK" step exists for that reason.
- **The AI providers were not called live.** The build environment had no access to them. The Vercel functions were tested against a mock provider that checks the key, the model name and the request shape, and the whole flow was run through the real interface against it, including a provider that is down and one that invents numbers. Groq, OpenRouter and Pollinations request formats follow their public OpenAI-compatible docs; Pollinations calls its keyless endpoint legacy, so expect to need a key there. OpenRouter always needs a key. Use **System check** after deploying.
- **Vercel itself was not exercised.** Instead the exact deployment shape (static files and the two Node functions on one origin) was replicated and tested. Deploying is still the first real test on the platform.
- **The proxy is not authenticated.** `/api/llm` only accepts same-site browser calls with an app header and short inputs. A determined person using a command-line tool can still call it and spend your quota (at most about 900 tokens a call). Add a Vercel Firewall rate-limit rule, or set `LLM_ENABLED=false`, if that matters to you.
- **The interface was tested in a simulated browser (jsdom) and in Node, not in real browsers.** Behaviour, content and flows are covered; pixel layout, accessibility tooling and the real Web Worker path were not. If the worker cannot start, the same engine runs on the page instead.
- **Size.** Browsers limit memory: up to 300,000 rows per table are analysed (extra rows are left out with a visible warning) and a single file may be 200 MB.
- **Scope.** No Excel (export to CSV). Dates parse a fixed set of formats and drop time of day. Tables with many rows per row of the main table (for example shipments per order) are linked but not combined, because that would repeat rows, so they do not feed the numbers. Text support extracts ID-like tokens only.
- **Priors.** The row-repeat and unmatched-row limits are priors, not experiment results.

**Docs-vs-code audit** (`python scripts/audit_release.py`, also run by the tests)

| Check | Result |
|---|---|
| env vars: every setting read by the Python engine is in .env.example | pass |
| env vars: every setting read by the Vercel function is in .env.example | pass |
| env vars: the frontend reads NEXT_PUBLIC_API_URL | pass |
| requirements.txt is fully pinned | pass |
| frontend/package.json is fully pinned | pass |
| R1/R2: Python core/ imports no network, disk, UI or SDK modules | pass |
| R2: Python SDKs are imported only in adapters/ | pass |
| R1: the browser engine's rule modules do no network, storage or page access | pass |
| R16: no hard-coded localhost URLs in source | pass |
| no API keys or tokens in the repository | pass |
| no key can be exposed to the browser (no NEXT_PUBLIC_*KEY variables) | pass |
| vercel.json: static output plus exactly the two Node functions, which exist | pass |
| Vercel never sees the Python engine (.vercelignore) | pass |
| docs/api.md lists exactly the implemented Python routes | pass |
| LICENSE is MIT | pass |
| thresholds.yaml has no placeholder markers | pass |
| thresholds.yaml matches the experiment that chose it | pass |
| the browser engine uses exactly the same thresholds (frontend/engine/thresholds.json) | pass |
| committed evaluation results exist | pass |
| the example files shipped with the app exist | pass |
| the browser-engine tests, function tests and parity check exist | pass |

## 📄 License

MIT. See [LICENSE](LICENSE).
