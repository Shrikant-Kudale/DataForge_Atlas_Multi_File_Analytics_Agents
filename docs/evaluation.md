# Evaluation

Generated from `eval/results/*.json` by `scripts/render_readme.py`. Figures are in `docs/assets/`.

## Evaluation Card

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


## Baseline ladder

| Method | Precision | Recall | F1 (mean ± std) | F1 95% interval |
|---|---:|---:|---:|---:|
| No links | 0.000 | 0.000 | 0.000 ± 0.000 | 0.000 to 0.000 |
| Random candidate | 0.565 | 0.870 | 0.681 ± 0.138 | 0.623 to 0.740 |
| Name match only | 1.000 | 0.780 | 0.863 ± 0.128 | 0.812 to 0.912 |
| Value overlap only | 0.725 | 0.917 | 0.806 ± 0.185 | 0.726 to 0.881 |
| Learned logistic | 0.933 | 0.983 | 0.955 ± 0.089 | 0.917 to 0.986 |
| **Atlas, accept band** | 1.000 | 0.880 | 0.932 ± 0.070 | 0.903 to 0.961 |
| Atlas, accept + review | 1.000 | 0.890 | 0.939 ± 0.057 | 0.917 to 0.961 |

## Ablations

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

## Latency

Latency without any model call, on 1 CPU core(s), Python 3.12.3, DuckDB 2.0.1 (milliseconds; run a few times per size, so p95 is rough).

| Rows | Ingest p50 | Relationships p50 | KPI p50 | Total p50 | Total p95 |
|---:|---:|---:|---:|---:|---:|
| 2,416 | 19 | 7 | 51 | 82 | 85 |
| 8,948 | 66 | 21 | 97 | 190 | 223 |
| 34,935 | 317 | 95 | 305 | 725 | 776 |
| 86,813 | 841 | 232 | 698 | 1784 | 1812 |

**Grounding guard.** On 10 template narratives, corrupting one number at a time, the guard flagged 140 of 140 corruptions and flagged 0 of 10 untouched narratives. This measures the guard, not a language model.
