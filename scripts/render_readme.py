"""Fill README.md, docs/evaluation.md from templates using only values stored in eval/results and configs. Run: python scripts/render_readme.py"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
R = lambda n: json.loads((ROOT / "eval" / "results" / n).read_text())


def pct(x: float) -> str:
    return f"{x * 100:.0f}%"


def count_decls(path: str, pat: str) -> int:
    return len(re.findall(pat, (ROOT / path).read_text(), re.M))


def count_tests() -> int:
    out = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q"], capture_output=True, text=True, cwd=ROOT).stdout
    m = re.search(r"(\d+) tests? collected", out) or re.search(r"^(\d+) tests", out, re.M)
    return int(m.group(1)) if m else sum(1 for ln in out.splitlines() if "::" in ln)


def main() -> None:
    from configs.settings import load_thresholds
    th = load_thresholds(ROOT / "configs" / "thresholds.yaml")
    b, a, lat, g = R("baselines.json"), R("ablations.json"), R("latency.json"), R("grounding.json")
    labels = [("1_no_links", "No links"), ("2_random_candidate", "Random candidate"), ("3_name_only", "Name match only"), ("4_value_overlap_only", "Value overlap only"),
              ("5_learned_logistic", "Learned logistic"), ("6_atlas_accept_band", "**Atlas, accept band**"), ("7_atlas_accept_plus_review", "Atlas, accept + review")]
    rows = ["| Method | Precision | Recall | F1 (mean ± std) | F1 95% interval |", "|---|---:|---:|---:|---:|"]
    for k, lab in labels:
        m = b[k]
        rows.append(f"| {lab} | {m['precision']['mean']:.3f} | {m['recall']['mean']:.3f} | {m['f1']['mean']:.3f} ± {m['f1']['std']:.3f} | {m['f1']['ci95'][0]:.3f} to {m['f1']['ci95'][1]:.3f} |")
    abl = ["| Variant | Precision | Recall | F1 | Change in F1 |", "|---|---:|---:|---:|---:|"]
    for k, v in a.items():
        if isinstance(v, dict) and "f1_delta_vs_full" in v:
            abl.append(f"| {k.replace('_', ' ')} | {v['precision']['mean']:.3f} | {v['recall']['mean']:.3f} | {v['f1']['mean']:.3f} | {v['f1_delta_vs_full']:+.3f} |")
    hw = lat["hardware"]
    lt = [f"Latency without any model call, on {hw['cpu_count']} CPU core(s), Python {hw['python']}, DuckDB {hw['duckdb']} (milliseconds; run a few times per size, so p95 is rough).", "",
          "| Rows | Ingest p50 | Relationships p50 | KPI p50 | Total p50 | Total p95 |", "|---:|---:|---:|---:|---:|---:|"]
    for s in lat["sizes"]:
        st = s["stages"]
        lt.append(f"| {s['rows_total']:,} | {st['ingest']['p50_ms']:.0f} | {st['relationships']['p50_ms']:.0f} | {st['kpi']['p50_ms']:.0f} | {st['total']['p50_ms']:.0f} | {st['total']['p95_ms']:.0f} |")
    gr = (f"**Grounding guard.** On {g['narratives']} template narratives, corrupting one number at a time, the guard flagged {g['caught']} of {g['single_number_corruptions']} "
          f"corruptions and flagged {g['false_positive_narratives']} of {g['narratives']} untouched narratives. This measures the guard, not a language model.")
    from scripts.audit_release import run
    audit = ["| Check | Result |", "|---|---|"] + [f"| {n} | {'pass' if ok else 'FAIL'} |" for n, ok, _ in run() if not n.startswith("README")]
    bl = R("browser_latency.json")
    bt = [f"Browser engine (the one the app runs), {bl['hardware']['node']}, {bl['hardware']['cpu_count']} CPU core(s), no AI helper (milliseconds, p50 over repeated runs).", "",
          "| Input | Rows | Total p50 | Reading and profiling | Calculating |", "|---|---:|---:|---:|---:|"]
    for s in bl["sizes"]:
        st = s["stages"]
        bt.append(f"| {s['label']} | {s['rows_total']:,} | {st['total']['p50_ms']:.0f} | {st['ingest']['p50_ms']:.0f} | {st['kpi']['p50_ms']:.0f} |")
    top = max(bl["sizes"], key=lambda s: s["rows_total"])
    speed = f"The browser engine analysed a {top['rows_total']:,}-row CSV in about {top['stages']['total']['p50_ms'] / 1000:.1f} seconds in the benchmark; the Python reference engine is slower (see below)."
    vals = {
        "SPEED_NOTE": speed,
        "N_TESTS": str(count_tests() + count_decls("frontend/engine/__tests__/engine.test.ts", r"^test\(") + count_decls("tests/node/functions.test.mjs", r"^test\(")),
        "N_PY_TESTS": str(count_tests()), "N_WEB_TESTS": str(count_decls("frontend/engine/__tests__/engine.test.ts", r"^test\(")), "N_FN_TESTS": str(count_decls("tests/node/functions.test.mjs", r"^test\(")), "ACCEPT": f"{th.accept:.2f}", "REVIEW": f"{th.review:.2f}", "O2O": f"{th.one_to_one_min_name}", "MIN_DISTINCT": str(th.min_child_distinct),
        "MAX_FANOUT": f"{th.max_fanout}", "MAX_ORPHAN": f"{th.max_orphan:.0%}", "W_NAME": str(th.w_name), "W_OVERLAP": str(th.w_overlap), "W_CARD": str(th.w_card), "W_TYPE": str(th.w_type),
        "SAMPLE_CAP": f"{th.sample_distinct_cap:,}", "MAX_ROWS_NOTE": "default 300,000 per table",
        "BROWSER_LATENCY_TABLE": "\n".join(bt), "BASELINE_TABLE": "\n".join(rows), "ABLATION_TABLE": "\n".join(abl), "LATENCY_TABLE": "\n".join(lt), "GROUNDING": gr, "AUDIT_TABLE": "\n".join(audit),
        "ATLAS_F1": f"{b['6_atlas_accept_band']['f1']['mean']:.3f}", "ATLAS_P": f"{b['6_atlas_accept_band']['precision']['mean']:.3f}", "ATLAS_R": f"{b['6_atlas_accept_band']['recall']['mean']:.3f}",
        "LOGISTIC_F1": f"{b['5_learned_logistic']['f1']['mean']:.3f}", "CEILING": pct(b["ceiling_candidate_recall"]["recall"]),
        "N_DATASETS": "40", "N_GOLD": str(b["inventory"]["gold_links_test"]),
        "NORM_WITH": f"{a['normalisation_effect_on_containment']['with_normalisation']:.3f}", "NORM_WITHOUT": f"{a['normalisation_effect_on_containment']['without_normalisation']:.3f}",
    }
    def fill(text: str) -> str:
        for k, v in vals.items():
            text = text.replace("{{" + k + "}}", v)
        return text
    card = fill((ROOT / "docs" / "eval_card.template.md").read_text())
    vals["EVAL_CARD"] = card
    (ROOT / "README.md").write_text(fill((ROOT / "docs" / "README.template.md").read_text()), encoding="utf-8")
    (ROOT / "docs" / "evaluation.md").write_text("# Evaluation\n\nGenerated from `eval/results/*.json` by `scripts/render_readme.py`. Figures are in `docs/assets/`.\n\n## Evaluation Card\n\n" + card +
                                                 "\n\n## Baseline ladder\n\n" + vals["BASELINE_TABLE"] + "\n\n## Ablations\n\n" + vals["ABLATION_TABLE"] + "\n\n## Latency\n\n" + vals["LATENCY_TABLE"] + "\n\n" + gr + "\n", encoding="utf-8")
    left = re.findall(r"\{\{[A-Z_0-9]+\}\}", (ROOT / "README.md").read_text())
    print("README rendered; unresolved placeholders:", left or "none")


if __name__ == "__main__":
    main()
