"""Shared evaluation helpers: dataset loading, scoring of link predictions, bootstrap intervals."""
from __future__ import annotations

import dataclasses
import json
import math
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in (ROOT, os.path.join(ROOT, "src")):
    if p not in sys.path:
        sys.path.insert(0, p)

from configs.settings import load_thresholds  # noqa: E402
from dataforge.core.ingest import parse_file  # noqa: E402
from dataforge.core.profiling import profile_table  # noqa: E402
from dataforge.core.relationships import band_for, discover_links  # noqa: E402
from eval.synth import generate  # noqa: E402

RESULTS = os.path.join(ROOT, "eval", "results")
TRAIN_SEEDS = list(range(0, 20))   # thresholds and learned weights are fitted here only
TEST_SEEDS = list(range(20, 40))   # every reported number comes from here
CONFIG = os.path.join(ROOT, "configs", "thresholds.yaml")


def th_default():
    return load_thresholds(CONFIG)


_cache: dict[int, tuple] = {}


def load_seed(seed: int):
    """Parsed tables, profiles, structural links and gold for one synthetic dataset (cached)."""
    if seed not in _cache:
        ds = generate(seed)
        tables, structural = [], []
        for name, data in ds.files.items():
            parsed = parse_file(name, data)
            tables += parsed.tables
            structural += parsed.links
        _cache[seed] = (tables, {t.name: profile_table(t) for t in tables}, structural, set(ds.gold), ds.meta)
    return _cache[seed]


def loose(th):
    """Same weights, but a wide band so that every top-1 candidate is returned and can be re-thresholded."""
    return dataclasses.replace(th, accept=0.02, review=0.01)


def predict(seed: int, th_scoring, tau: float, th_rule, weights=None, use_evidence=True):
    """Top-1-per-child-column links whose score reaches tau, with the shared one-to-one rule from th_rule."""
    tables, profiles, structural, gold, _ = load_seed(seed)
    links = [l for l in discover_links(tables, profiles, loose(th_scoring), None, weights, use_evidence)]
    return {(l.child_table, l.child_col, l.parent_table, l.parent_col) for l in links
            if l.score >= tau and band_for(l.score, l.card, l.name, dataclasses.replace(th_rule, accept=tau, review=min(tau - 0.01, th_rule.review))) == "accept"}


def prf(pred: set, gold: set) -> tuple[float, float, float]:
    tp = len(pred & gold)
    p = tp / len(pred) if pred else 1.0 if not gold else 0.0
    r = tp / len(gold) if gold else 1.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return p, r, f


def summarise(per_seed: list[tuple[float, float, float]], boot_seed: int = 12345) -> dict:
    out = {}
    for i, k in enumerate(("precision", "recall", "f1")):
        v = [x[i] for x in per_seed]
        mean = sum(v) / len(v)
        std = math.sqrt(sum((x - mean) ** 2 for x in v) / (len(v) - 1)) if len(v) > 1 else 0.0
        rng = random.Random(boot_seed)
        boots = sorted(sum(rng.choice(v) for _ in v) / len(v) for _ in range(2000))
        out[k] = {"mean": mean, "std": std, "ci95": [boots[int(0.025 * 2000)], boots[int(0.975 * 2000)]]}
    return out


def evaluate(method, seeds) -> dict:
    per, tp, fp, fn = [], 0, 0, 0
    for s in seeds:
        gold = load_seed(s)[3]
        pred = method(s)
        per.append(prf(pred, gold))
        tp, fp, fn = tp + len(pred & gold), fp + len(pred - gold), fn + len(gold - pred)
    res = summarise(per)
    res["micro"] = {"tp": tp, "fp": fp, "fn": fn}
    res["n_datasets"] = len(seeds)
    return res


def save(name: str, obj) -> None:
    os.makedirs(RESULTS, exist_ok=True)
    with open(os.path.join(RESULTS, name), "w") as fh:
        json.dump(obj, fh, indent=1, default=str)
