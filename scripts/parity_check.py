"""Prove the browser engine (TypeScript) agrees with the reference engine (Python) on the same files. Run: python scripts/parity_check.py"""
from __future__ import annotations

import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from configs.settings import load_thresholds  # noqa: E402
from dataforge.services.pipeline import Pipeline  # noqa: E402
from eval.synth import generate  # noqa: E402

R = lambda x: None if x is None else round(x * 1e6) / 1e6


def py_summary(res) -> dict:
    return {
        "tables": sorted([t.name, t.n_rows, [f"{c.name}:{c.dtype}:{c.role}" for c in t.columns]] for t in res.tables),
        "links": sorted(({"id": l.id, "score": R(l.score), "band": l.band, "status": l.status, "ambiguous": l.ambiguous,
                          "orphan": R(l.check.orphan_rate) if l.check else None, "fanout": R(l.check.fanout_ratio) if l.check else None} for l in res.links), key=lambda x: x["id"]),
        "unified": {"root": res.unified.root, "rows": res.unified.rows, "steps": [f"{s['child_table']}.{s['child_col']}->{s['parent_table']}.{s['parent_col']}" for s in res.unified.steps], "unreached": res.unified.unreached},
        "widgets": sorted(({"id": w.id, "kind": w.kind, "selected": w.selected, "value": R(w.value), "data": [[p.label, R(p.value)] for p in w.data], "confidence": R(w.confidence), "join_path": w.join_path}
                           for w in res.widgets), key=lambda x: x["id"]),
        "selection": [w.id for w in res.widgets if w.selected], "narrative": res.narrative.text, "grounded": res.narrative.grounded_fraction, "warnings": res.warnings,
    }


def close(a, b) -> bool:
    if isinstance(a, float) or isinstance(b, float):
        return a is not None and b is not None and math.isclose(a, b, rel_tol=1e-5, abs_tol=1e-5)
    return a == b


def diff(a, b, path="") -> list[str]:
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for k in sorted(set(a) | set(b)):
            out += diff(a.get(k), b.get(k), f"{path}.{k}")
        return out
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return [f"{path}: length {len(a)} vs {len(b)}"]
        return [d for i, (x, y) in enumerate(zip(a, b)) for d in diff(x, y, f"{path}[{i}]")]
    return [] if close(a, b) else [f"{path}: python={str(a)[:80]!r} browser={str(b)[:80]!r}"]


def sorted_pairs(data):
    """Tie order inside a ranked bar chart is arbitrary in SQL; compare ties as sets by sorting (value desc, label)."""
    return sorted(data, key=lambda p: (-(p[1] or 0), p[0]))


def main() -> int:
    th = load_thresholds(ROOT / "configs" / "thresholds.yaml")
    cases = [("sample (explicit keys, notes)", generate(7, n_orders=400, style="explicit", with_notes=True, orphan_rate=0.01), "revenue by category", "finance", {})]
    cases += [(f"seed {s} ({generate(s).meta['style']})", generate(s), "", "executive", {}) for s in (21, 22, 23, 26)]
    base = Pipeline(th).run(list(generate(7, n_orders=400, style="explicit", with_notes=True, orphan_rate=0.01).files.items()), "", "executive")
    review = next((l.id for l in base.links if l.status == "review" and l.origin == "scored"), None)
    cases.append(("decisions: confirm a review link, reject a join", generate(7, n_orders=400, style="explicit", with_notes=True, orphan_rate=0.01), "", "executive",
                  {**({review: "confirm"} if review else {}), "orders.customer_id->customers.customer_id": "reject"}))
    failures = 0
    for name, ds, goal, persona, decisions in cases:
        with tempfile.TemporaryDirectory() as d:
            for fname, data in ds.files.items():
                (Path(d) / fname).write_bytes(data)
            py = py_summary(Pipeline(th).run(list(ds.files.items()), goal, persona, decisions))
            out = subprocess.run(["npx", "tsx", "engine/cli.ts", d, goal, persona, json.dumps(decisions)], cwd=ROOT / "frontend", capture_output=True, text=True)
            if out.returncode != 0:
                print(f"FAIL  {name}: browser engine crashed\n{out.stderr[-600:]}")
                failures += 1
                continue
            ts = json.loads(out.stdout)
            for w in py["widgets"] + ts["widgets"]:
                w["data"] = sorted_pairs(w["data"])
            problems = diff(py, ts)
            print(("PASS  " if not problems else "FAIL  ") + name + f"  ({len(py['links'])} links, {len(py['widgets'])} numbers, {py['unified']['rows']} rows)")
            for p in problems[:8]:
                print("      ", p)
            failures += bool(problems)
    print(f"\n{len(cases) - failures}/{len(cases)} datasets identical between the Python and browser engines")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
