"""Publication-style figures from eval/results/*.json into docs/assets/. Run: python -m eval.plots"""
from __future__ import annotations

import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

from eval.common import ROOT, RESULTS, TEST_SEEDS, load_seed, predict, prf, save, th_default

OUT = os.path.join(ROOT, "docs", "assets")
INK, SEA, AMBER, CORAL, VELLUM, SLATE = "#14233B", "#3E8E8A", "#D99A00", "#C8553D", "#F4F2EA", "#6B7A8F"
plt.rcParams.update({"font.family": "DejaVu Serif", "axes.facecolor": VELLUM, "figure.facecolor": "white", "axes.edgecolor": INK,
                     "axes.labelcolor": INK, "xtick.color": INK, "ytick.color": INK, "axes.spines.top": False, "axes.spines.right": False})
J = lambda n: json.load(open(os.path.join(RESULTS, n)))


def baseline_ladder():
    b = J("baselines.json")
    rows = [("1_no_links", "No links"), ("2_random_candidate", "Random candidate"), ("3_name_only", "Name match only"),
            ("4_value_overlap_only", "Value overlap only"), ("5_learned_logistic", "Learned logistic"), ("6_atlas_accept_band", "Atlas, accept band"),
            ("7_atlas_accept_plus_review", "Atlas, accept + review")]
    fig, ax = plt.subplots(figsize=(9, 4.8), dpi=200)
    for i, (k, label) in enumerate(rows):
        f = b[k]["f1"]
        ax.barh(i, f["mean"], xerr=f["std"], color=SEA if "Atlas" in label else SLATE, ecolor=INK, capsize=3, height=0.62)
        ax.text(0.01, i, f"P {b[k]['precision']['mean']:.2f}  R {b[k]['recall']['mean']:.2f}", va="center", color="white" if f["mean"] > 0.25 else INK, fontsize=8)
        ax.text(min(f["mean"] + f["std"] + 0.01, 0.97), i, f"{f['mean']:.3f}", va="center", fontsize=9, color=INK)
    ax.set_yticks(range(len(rows)), [r[1] for r in rows]); ax.invert_yaxis(); ax.set_xlim(0, 1.08)
    ax.set_xlabel("F1 on held-out synthetic datasets (mean ± std over 20 datasets)")
    ax.set_title("Baseline ladder: cross-file link discovery", loc="left", color=INK)
    fig.tight_layout(); fig.savefig(os.path.join(OUT, "baseline_ladder.png")); plt.close(fig)


def ablations():
    a = J("ablations.json")
    keys = [k for k, v in a.items() if isinstance(v, dict) and "f1_delta_vs_full" in v and k != "full"]
    keys.sort(key=lambda k: a[k]["f1_delta_vs_full"])
    fig, ax = plt.subplots(figsize=(9, 4.4), dpi=200)
    ax.barh(range(len(keys)), [a[k]["f1_delta_vs_full"] for k in keys], color=[CORAL if a[k]["f1_delta_vs_full"] < -0.005 else SLATE for k in keys], height=0.6)
    for i, k in enumerate(keys):
        ax.text(a[k]["f1_delta_vs_full"] - 0.002, i, f"{a[k]['f1_delta_vs_full']:+.3f}", va="center", ha="right", fontsize=9)
    ax.set_yticks(range(len(keys)), [k.replace("_", " ") for k in keys]); ax.axvline(0, color=INK, lw=1)
    ax.set_xlim(min(a[k]["f1_delta_vs_full"] for k in keys) - 0.03, 0.02)
    ax.set_xlabel(f"Change in F1 versus the full scorer ({a['full']['f1']['mean']:.3f})")
    ax.set_title("What each scoring component contributes", loc="left")
    fig.tight_layout(); fig.savefig(os.path.join(OUT, "ablation_delta.png")); plt.close(fig)


def sensitivity():
    th = th_default()
    taus = [k / 100 for k in range(50, 96, 1)]
    rows = []
    for t in taus:
        f = [prf(predict(s, th, t, th), load_seed(s)[3]) for s in TEST_SEEDS]
        rows.append({"tau": t, "precision": sum(x[0] for x in f) / len(f), "recall": sum(x[1] for x in f) / len(f), "f1": sum(x[2] for x in f) / len(f)})
    save("threshold_sensitivity.json", {"seeds": "test (20-39)", "chosen_accept": th.accept, "chosen_review": th.review, "rows": rows})
    fig, ax = plt.subplots(figsize=(9, 4.4), dpi=200)
    for k, c in (("precision", CORAL), ("recall", SEA), ("f1", INK)):
        ax.plot(taus, [r[k] for r in rows], color=c, lw=2, label=k)
    ax.axvline(th.accept, color=AMBER, ls="--", lw=1.5); ax.text(th.accept + 0.005, 0.05, f"accept {th.accept:.2f} (chosen on train seeds)", color=INK, fontsize=8)
    ax.set_xlabel("Accept threshold"); ax.set_ylabel("Score on test datasets"); ax.set_ylim(0, 1.05); ax.legend(frameon=False, loc="lower left")
    ax.set_title("Threshold sensitivity (test seeds)", loc="left")
    fig.tight_layout(); fig.savefig(os.path.join(OUT, "threshold_sensitivity.png")); plt.close(fig)


def latency():
    d = J("latency.json")
    stages = ["ingest", "relationships", "requirements", "kpi", "insight"]
    cols = [INK, SEA, SLATE, AMBER, CORAL]
    fig, ax = plt.subplots(figsize=(9, 4.4), dpi=200)
    xs = [f"{s['rows_total']:,} rows" for s in d["sizes"]]
    bottom = [0.0] * len(xs)
    for st, c in zip(stages, cols):
        v = [s["stages"][st]["p50_ms"] / 1000 for s in d["sizes"]]
        ax.bar(xs, v, bottom=bottom, color=c, label=st, width=0.55); bottom = [b + x for b, x in zip(bottom, v)]
    for i, s in enumerate(d["sizes"]):
        ax.plot([i], [s["stages"]["total"]["p95_ms"] / 1000], marker="_", color=INK, ms=26, mew=2)
    ax.set_ylabel("Seconds (p50 stacked; bar mark = p95 total)"); ax.legend(frameon=False, ncol=5, loc="upper left", fontsize=8)
    ax.set_title("Pipeline latency by stage (no LLM, one CPU)", loc="left")
    fig.tight_layout(); fig.savefig(os.path.join(OUT, "latency_breakdown.png")); plt.close(fig)


def box(ax, x, y, w, h, text, fc, tc="white", fs=9):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.04", fc=fc, ec=INK, lw=1.2))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", color=tc, fontsize=fs)


def arrow(ax, a, b, c=INK):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=12, color=c, lw=1.3))


def architecture():
    fig, ax = plt.subplots(figsize=(11, 5.6), dpi=200); ax.set_xlim(0, 11); ax.set_ylim(0, 5.6); ax.axis("off")
    ax.add_patch(FancyBboxPatch((0.2, 0.9), 7.4, 4.3, boxstyle="round,pad=0.02,rounding_size=0.08", fc="#FBF6EA", ec=INK, lw=1.4, ls="--"))
    ax.text(0.45, 4.95, "Inside your browser tab (nothing is uploaded)", fontsize=10, color=INK, weight="bold")
    box(ax, 0.5, 2.55, 1.5, 0.9, "Your files\nCSV JSON XML text", SLATE, fs=8)
    box(ax, 2.5, 2.5, 1.7, 1.0, "LangGraph\nsupervisor", INK, fs=9)
    for i, (n, c) in enumerate([("Reader", SEA), ("Matchmaker", SEA), ("Planner", AMBER), ("Calculator", SEA), ("Writer", AMBER)]):
        x = 4.55 + (i % 3) * 1.0
        y = 3.95 if i < 3 else 1.1
        if i >= 3: x = 4.55 + (i - 3) * 1.0
        box(ax, x, y, 0.92, 0.62, n, c, fs=7); arrow(ax, (4.2, 3.0), (x + 0.46, y + (0.0 if y > 3 else 0.62)), SLATE)
    box(ax, 5.1, 2.45, 2.2, 0.8, "Rules engine (TypeScript)\nreads, matches, adds up", INK, fs=8)
    box(ax, 0.5, 1.1, 3.2, 0.8, "Dashboard, report, downloads\n(saved in this browser)", SEA, fs=8)
    arrow(ax, (2.0, 3.0), (2.5, 3.0)); arrow(ax, (3.35, 2.5), (2.2, 1.9), SLATE)
    box(ax, 8.2, 3.3, 2.5, 1.2, "Vercel Node function\n/api/llm\n(holds your keys)", AMBER, fs=8)
    box(ax, 8.2, 1.6, 2.5, 1.0, "Groq · OpenRouter ·\nPollinations", SLATE, fs=8)
    arrow(ax, (7.5, 4.26), (8.2, 4.0), AMBER); arrow(ax, (6.5, 1.41), (8.2, 3.45), AMBER); arrow(ax, (9.45, 3.3), (9.45, 2.6), SLATE)
    ax.text(8.2, 4.62, "optional: wording and key-number choice", fontsize=7, color=INK)
    box(ax, 8.2, 0.2, 2.5, 0.85, "Python reference engine\nsame tests and benchmarks", INK, fs=8)
    ax.text(0.2, 5.4, "DataForge: browser-first architecture", fontsize=12, color=INK)
    fig.savefig(os.path.join(OUT, "architecture_overview.png"), bbox_inches="tight"); plt.close(fig)


def scoring_illustration():
    fig, ax = plt.subplots(figsize=(10, 4.2), dpi=200); ax.set_xlim(0, 10); ax.set_ylim(0, 4.2); ax.axis("off")
    feats = [("name\nsimilarity", "0.25"), ("row-weighted\ncontainment × evidence", "0.50"), ("cardinality\n(N:1 vs 1:1)", "0.15"), ("type\ncompatibility", "0.10")]
    for i, (n, w) in enumerate(feats):
        y = 3.2 - i * 0.9
        box(ax, 0.2, y, 2.8, 0.7, n, SLATE, fs=8); arrow(ax, (3.0, y + 0.35), (4.2, 2.1)); ax.text(3.35, y + 0.42, f"× {w}", fontsize=8, color=INK)
    box(ax, 4.2, 1.7, 1.8, 0.8, "weighted sum\nscore ∈ [0, 1]", INK)
    for y, t, c in ((3.1, "accept ≥ τ", SEA), (1.8, "review", AMBER), (0.5, "reject", CORAL)):
        box(ax, 7.4, y, 2.2, 0.7, t, c); arrow(ax, (6.0, 2.1), (7.4, y + 0.35))
    ax.text(4.2, 3.7, "1:1 pairs also need name ≥ 0.5 to be auto-accepted", fontsize=8, color=INK)
    ax.text(4.2, 0.2, "then: join test (orphans, fan-out) before use", fontsize=8, color=INK)
    fig.savefig(os.path.join(OUT, "relationship_scoring.png"), bbox_inches="tight"); plt.close(fig)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for f in (baseline_ladder, ablations, sensitivity, latency, architecture, scoring_illustration):
        f(); print("wrote", f.__name__)
