| Field | Value |
|---|---|
| **Task** | Find foreign-key relationships between files of different formats (CSV, nested JSON, XML, free text) without being told the schema. |
| **Intended use** | Proposing links for a person to confirm, then building KPIs over the linked data. Not for unattended joins of sensitive data. |
| **Data** | {{N_DATASETS}} synthetic multi-file e-commerce datasets from `eval/synth.py` (seeds 0 to 39): 20 train, 20 test, three naming styles, optional orphans, key-format noise and decoy columns. {{N_GOLD}} gold links in the test split. Generated, not real. |
| **Metrics** | Link-level precision, recall and F1 per dataset, mean ± std over the 20 test datasets, 95% bootstrap interval in `eval/results/baselines.json`. |
| **Baselines** | No links, random candidate, name match only, value overlap only, learned logistic regression, and Atlas (accept band, and accept plus review). |
| **Protocol** | Accept and review cutoffs, baseline thresholds and the logistic weights were fitted on train seeds only. Every number reported is from the test seeds. Candidate pruning (row-weighted containment of at least 0.2) is shared by all methods. |
| **Headline result** | Atlas accept band F1 {{ATLAS_F1}} (precision {{ATLAS_P}}, recall {{ATLAS_R}}); the learned logistic baseline reaches {{LOGISTIC_F1}}. The gap is inside the spread between datasets. |
| **Candidate ceiling** | {{CEILING}} of gold links survive candidate pruning, so recall is not capped by candidate generation. |
| **Known failure modes** | Free-text entity links (a column named `entity` against `sku`) have no name evidence, so some stay in the review band. Two unique integer id columns overlap by chance; a name-evidence rule demotes them to review. |
| **Not measured** | Real-world data, LLM-written text quality or latency, tables beyond roughly 90,000 rows, non-English column names. |
| **Leakage controls** | Train and test seeds are disjoint. The generator is shared, so scores measure recovery of this generator, not generalisation to unseen data shapes. |
| **Reproduce** | `make eval` then `make demo-data` then `make readme`. |
