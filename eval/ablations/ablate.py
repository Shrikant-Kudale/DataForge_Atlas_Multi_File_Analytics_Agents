"""Ablations of the link scorer on test seeds. Run: python -m eval.ablations.ablate"""
from __future__ import annotations

import dataclasses

from eval.common import TEST_SEEDS, evaluate, predict, save, th_default  # noqa: I001  (sets sys.path first)
from dataforge.core import relationships


def renorm(th, drop: str) -> dict:
    w = {"name": th.w_name, "overlap": th.w_overlap, "card": th.w_card, "type": th.w_type}
    w[drop] = 0.0
    total = sum(w.values())
    return {k: v / total for k, v in w.items()}


def gold_containment(th) -> float:
    """Mean share of child rows that find their parent, over gold links on test seeds (1 - orphan rate as seen by the scorer)."""
    from eval.common import load_seed, loose
    from dataforge.core.relationships import discover_links
    vals = []
    for s in TEST_SEEDS:
        tables, profiles, _, gold, _ = load_seed(s)
        for l in discover_links(tables, profiles, loose(th)):
            if (l.child_table, l.child_col, l.parent_table, l.parent_col) in gold:
                vals.append(l.containment)
    return sum(vals) / len(vals)


def main() -> dict:
    th = th_default()
    out: dict = {"protocol": {"test_seeds": TEST_SEEDS, "tau": th.accept}}
    run = lambda **kw: evaluate(lambda s: predict(s, th, th.accept, kw.get("rule", th), kw.get("weights"), kw.get("use_evidence", True)), TEST_SEEDS)
    out["full"] = run()
    for part in ("name", "overlap", "card", "type"):
        out[f"no_{part}"] = run(weights=renorm(th, part))
    out["no_evidence_factor"] = run(use_evidence=False)
    out["no_one_to_one_rule"] = run(rule=dataclasses.replace(th, one_to_one_min_name=0.0))
    original = relationships.normalize_key
    relationships.normalize_key = lambda v: None if v is None or not str(v) else str(v)
    try:
        out["no_key_normalisation"] = run()
    finally:
        relationships.normalize_key = original
    out["normalisation_effect_on_containment"] = {"with_normalisation": gold_containment(th), "without_normalisation": None}
    relationships.normalize_key = lambda v: None if v is None or not str(v) else str(v)
    try:
        out["normalisation_effect_on_containment"]["without_normalisation"] = gold_containment(th)
    finally:
        relationships.normalize_key = original
    base = out["full"]["f1"]["mean"]
    for k, v in out.items():
        if isinstance(v, dict) and "f1" in v:
            v["f1_delta_vs_full"] = v["f1"]["mean"] - base
    save("ablations.json", out)
    return out


if __name__ == "__main__":
    for k, v in main().items():
        if isinstance(v, dict) and "f1" in v:
            print(f"{k:24s} P {v['precision']['mean']:.3f} R {v['recall']['mean']:.3f} F1 {v['f1']['mean']:.3f} Δ {v['f1_delta_vs_full']:+.3f}")
