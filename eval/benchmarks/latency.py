"""Per-stage latency of the full pipeline (no LLM) on growing synthetic datasets. Run: python -m eval.benchmarks.latency"""
from __future__ import annotations

import os
import platform

from eval.common import save, th_default
from dataforge.observability.metrics import percentile
from dataforge.services.pipeline import Pipeline
from eval.synth import generate

SIZES = [(500, 7), (2000, 5), (8000, 3), (20000, 3)]


def main() -> dict:
    import duckdb
    from importlib.metadata import version
    th = th_default()
    out = {"hardware": {"platform": platform.platform(), "cpu_count": os.cpu_count(), "python": platform.python_version(),
                        "duckdb": duckdb.__version__, "langgraph": version("langgraph")},
           "llm": "disabled (deterministic path only)", "stages_included": ["ingest+profile", "relationships", "requirements", "kpi", "insight"], "sizes": []}
    pipe = Pipeline(th)
    for n_orders, repeats in SIZES:
        ds = generate(101, n_orders=n_orders, style="explicit", with_notes=False, orphan_rate=0.02)
        files = list(ds.files.items())
        pipe.run(files)  # warm-up, excluded
        runs = [pipe.run(files) for _ in range(repeats)]
        stages = {k: [r.timings_ms[k] for r in runs] for k in runs[0].timings_ms}
        out["sizes"].append({"n_orders": n_orders, "rows_total": runs[0].rows_total, "repeats": repeats,
                             "stages": {k: {"p50_ms": percentile(v, 0.5), "p95_ms": percentile(v, 0.95)} for k, v in stages.items()}})
    save("latency.json", out)
    return out


if __name__ == "__main__":
    for s in main()["sizes"]:
        print(s["n_orders"], s["rows_total"], {k: round(v["p50_ms"]) for k, v in s["stages"].items()})
