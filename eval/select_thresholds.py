"""Choose accept/review cutoffs on TRAIN seeds only, then write them into configs/thresholds.yaml.

accept = the cutoff that maximises mean F1 over train seeds (ties go to the higher, more conservative value).
review = the 5th percentile of gold-link scores on train seeds, rounded down to 0.05."""
from __future__ import annotations

import math
import re

from eval.common import CONFIG, TRAIN_SEEDS, th_default, load_seed, loose, predict, prf, save
from dataforge.core.relationships import discover_links


def main() -> dict:
    th = th_default()
    sweep = []
    for k in range(50, 96):
        tau = k / 100
        f = [prf(predict(s, th, tau, th), load_seed(s)[3]) for s in TRAIN_SEEDS]
        sweep.append({"tau": tau, "precision": sum(x[0] for x in f) / len(f), "recall": sum(x[1] for x in f) / len(f), "f1": sum(x[2] for x in f) / len(f)})
    best = max(sweep, key=lambda r: (round(r["f1"], 6), r["tau"]))
    scores = []
    for s in TRAIN_SEEDS:
        tables, profiles, _, gold, _ = load_seed(s)
        for l in discover_links(tables, profiles, loose(th)):
            if (l.child_table, l.child_col, l.parent_table, l.parent_col) in gold:
                scores.append(l.score)
    scores.sort()
    p5 = scores[max(0, int(0.05 * len(scores)) - 1)]
    review = min(math.floor(p5 / 0.05) * 0.05, best["tau"] - 0.05)
    out = {"train_seeds": TRAIN_SEEDS, "accept": best["tau"], "review": round(review, 2), "accept_train_f1": best["f1"],
           "gold_score_p5": p5, "n_gold_scores": len(scores), "sweep": sweep}
    save("threshold_selection.json", out)
    text = open(CONFIG).read()
    text = re.sub(r"accept: [0-9.]+ +# .*", f"accept: {best['tau']:.2f}          # max mean F1 on train seeds 0-19 (eval/results/threshold_selection.json)", text)
    text = re.sub(r"review: [0-9.]+ +# .*", f"review: {review:.2f}          # 5th percentile of gold-link scores on train seeds, rounded down to 0.05", text)
    open(CONFIG, "w").write(text)
    return out


if __name__ == "__main__":
    r = main()
    print({k: r[k] for k in ("accept", "review", "accept_train_f1", "gold_score_p5")})
