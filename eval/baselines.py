"""Baseline ladder for cross-file link discovery. Run: python -m eval.baselines

Protocol: thresholds and learned weights are fitted on train seeds 0-19; every reported number is from test seeds 20-39."""
from __future__ import annotations

import math
import random

from eval.common import TEST_SEEDS, TRAIN_SEEDS, evaluate, load_seed, loose, predict, prf, save, th_default
from dataforge.core.relationships import candidate_pairs, score_pair

_pairs_cache: dict[int, list[dict]] = {}


def pairs(seed: int, th) -> list[dict]:
    """Every candidate (child column, parent key) pair that survives the shared pruning (containment >= 0.2)."""
    if seed not in _pairs_cache:
        tables, profiles, _, gold, _ = load_seed(seed)
        rows = {}
        for child, parent in candidate_pairs(tables, profiles, th):
            link, raw = score_pair(child, parent, parent.table, loose(th))
            if link is None or raw["containment"] < 0.2:
                continue
            key = (child.table, child.col, parent.table, parent.col)
            rows[key] = {"key": key, **raw, "label": key in gold}
        _pairs_cache[seed] = list(rows.values())
    return _pairs_cache[seed]


def top1(rows: list[dict], score, tau: float) -> set:
    """Best-scoring parent per child column, kept if score >= tau; unique-to-unique pairs keep their better direction."""
    best: dict = {}
    for r in rows:
        k = (r["key"][0], r["key"][1])
        s = score(r)
        if k not in best or s > best[k][0]:
            best[k] = (s, r["key"])
    chosen = {v[1] for v in best.values() if v[0] >= tau}
    seen: dict = {}
    for k in sorted(chosen, key=lambda k: -next(score(r) for r in rows if r["key"] == k)):
        ends = frozenset({(k[0], k[1]), (k[2], k[3])})
        seen.setdefault(ends, k)
    return set(seen.values())


def tune_tau(th, score) -> float:
    grid = [i / 20 for i in range(1, 20)]
    def f1(tau): return sum(prf(top1(pairs(s, th), score, tau), load_seed(s)[3])[2] for s in TRAIN_SEEDS) / len(TRAIN_SEEDS)
    return max(grid, key=lambda t: (round(f1(t), 6), t))


FEATURES = ("name", "containment", "overlap", "card", "type")


def fit_logistic(th, epochs: int = 600, lr: float = 0.3, l2: float = 1e-3):
    rows = [r for s in TRAIN_SEEDS for r in pairs(s, th)]
    mu = [sum(r[f] for r in rows) / len(rows) for f in FEATURES]
    sd = [math.sqrt(sum((r[f] - m) ** 2 for r in rows) / len(rows)) or 1.0 for f, m in zip(FEATURES, mu)]
    X = [[(r[f] - m) / s for f, m, s in zip(FEATURES, mu, sd)] for r in rows]
    y = [1.0 if r["label"] else 0.0 for r in rows]
    w, b = [0.0] * len(FEATURES), 0.0
    for _ in range(epochs):
        gw, gb = [l2 * x for x in w], 0.0
        for xi, yi in zip(X, y):
            z = max(-30, min(30, b + sum(wj * xj for wj, xj in zip(w, xi))))
            e = 1 / (1 + math.exp(-z)) - yi
            gb += e / len(X)
            for j, xj in enumerate(xi):
                gw[j] += e * xj / len(X)
        w = [wj - lr * g for wj, g in zip(w, gw)]
        b -= lr * gb
    def prob(r):
        z = b + sum(wj * (r[f] - m) / s for wj, f, m, s in zip(w, FEATURES, mu, sd))
        return 1 / (1 + math.exp(-max(-30, min(30, z))))
    return prob, {"features": FEATURES, "weights": w, "bias": b, "mean": mu, "std": sd, "n_train_pairs": len(rows), "n_positive": int(sum(y))}


def main() -> dict:
    th = th_default()
    results: dict = {"protocol": {"train_seeds": TRAIN_SEEDS, "test_seeds": TEST_SEEDS, "synthetic": True,
                                   "thresholds": {"accept": th.accept, "review": th.review}}}
    results["1_no_links"] = evaluate(lambda s: set(), TEST_SEEDS)
    def rnd(s):
        rng = random.Random(s)
        by: dict = {}
        for r in pairs(s, th):
            by.setdefault((r["key"][0], r["key"][1]), []).append(r["key"])
        return {rng.choice(v) for v in by.values()}
    results["2_random_candidate"] = evaluate(rnd, TEST_SEEDS)
    t_name = tune_tau(th, lambda r: r["name"])
    results["3_name_only"] = {**evaluate(lambda s: top1(pairs(s, th), lambda r: r["name"], t_name), TEST_SEEDS), "tau_tuned_on_train": t_name}
    t_ov = tune_tau(th, lambda r: r["containment"])
    results["4_value_overlap_only"] = {**evaluate(lambda s: top1(pairs(s, th), lambda r: r["containment"], t_ov), TEST_SEEDS), "tau_tuned_on_train": t_ov}
    prob, model = fit_logistic(th)
    t_lr = tune_tau(th, prob)
    results["5_learned_logistic"] = {**evaluate(lambda s: top1(pairs(s, th), prob, t_lr), TEST_SEEDS), "tau_tuned_on_train": t_lr, "model": model}
    results["6_atlas_accept_band"] = evaluate(lambda s: predict(s, th, th.accept, th), TEST_SEEDS)
    results["7_atlas_accept_plus_review"] = evaluate(lambda s: predict(s, th, th.review, th), TEST_SEEDS)
    cand_hits = sum(len({r["key"] for r in pairs(s, th)} & load_seed(s)[3]) for s in TEST_SEEDS)
    total_gold = sum(len(load_seed(s)[3]) for s in TEST_SEEDS)
    results["ceiling_candidate_recall"] = {"gold_links": total_gold, "reachable_by_candidate_pruning": cand_hits, "recall": cand_hits / total_gold}
    results["inventory"] = {"test_datasets": len(TEST_SEEDS), "gold_links_test": total_gold,
                            "styles": sorted({load_seed(s)[4]["style"] for s in TEST_SEEDS})}
    save("baselines.json", results)
    return results


if __name__ == "__main__":
    r = main()
    for k, v in r.items():
        if isinstance(v, dict) and "f1" in v:
            print(f"{k:32s} P {v['precision']['mean']:.3f}  R {v['recall']['mean']:.3f}  F1 {v['f1']['mean']:.3f} ± {v['f1']['std']:.3f}")
    print(r["ceiling_candidate_recall"])
