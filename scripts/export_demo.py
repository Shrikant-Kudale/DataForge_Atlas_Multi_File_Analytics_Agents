"""Copy the sample files and the evaluation results into frontend/public. The app computes every dashboard live in the browser, so there is no pre-computed result."""
from __future__ import annotations

import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "src")]

from eval.synth import write_sample  # noqa: E402

GOAL = "Show revenue by category and city for the executive team, and tell me which relationships between the files I should trust."


def main() -> None:
    sample_dir = os.path.join(ROOT, "data", "samples", "ecommerce")
    write_sample(sample_dir)
    pub = os.path.join(ROOT, "frontend", "public")
    for sub in ("samples", "demo"):
        os.makedirs(os.path.join(pub, sub), exist_ok=True)
    names = sorted(n for n in os.listdir(sample_dir) if n != "gold_links.json")
    for n in names:
        shutil.copy(os.path.join(sample_dir, n), os.path.join(pub, "samples", n))
    with open(os.path.join(pub, "samples", "manifest.json"), "w") as fh:
        json.dump({"files": names, "goal": GOAL, "synthetic": True}, fh)
    res = os.path.join(ROOT, "eval", "results")
    bundle = {n[:-5]: json.load(open(os.path.join(res, n))) for n in ("baselines.json", "ablations.json", "latency.json", "grounding.json", "threshold_sensitivity.json", "threshold_selection.json")}
    bundle["threshold_selection"].pop("sweep", None)
    with open(os.path.join(pub, "demo", "eval.json"), "w") as fh:
        json.dump(bundle, fh)
    print("copied", len(names), "sample files and the evaluation bundle")


if __name__ == "__main__":
    main()
