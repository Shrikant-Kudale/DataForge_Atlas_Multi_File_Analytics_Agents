import hashlib
import os
import subprocess
import sys

from dataforge.core.relationships import normalize_key
from eval.synth import generate


def test_python_scoring_and_sql_join_use_the_same_key_normalisation(th):
    """Cross-stage invariant: keys the scorer calls equal must also join in SQL (no silent row loss)."""
    from dataforge.services.pipeline import Pipeline
    cust = "customer_id,name\n" + "\n".join(f"C-{i:04d},n{i}" for i in range(1, 61))
    orders = "order_id,customer_id,amount\n" + "\n".join(f"{i}, {('c-' + str((i % 60) + 1)) if i % 2 else 'C-%04d' % ((i % 60) + 1)} ,{i}" for i in range(1, 301))
    r = Pipeline(th).run([("customers.csv", cust.encode()), ("orders.csv", orders.encode())])
    link = next(l for l in r.links if l.child_table == "orders" and l.parent_table == "customers")
    assert link.status == "accepted" and link.check.orphan_rate == 0
    health = next(w for w in r.widgets if w.id == "link_health")
    assert health.value == 1.0 and r.unified.rows == 300
    distinct = next(w for w in r.widgets if w.id == "distinct_customers")
    assert distinct.value == 60  # all 60 customers matched through messy keys
    assert normalize_key(" c-12 ") == normalize_key("C-0012")


def test_dataset_generation_is_independent_of_pythonhashseed():
    code = ("import sys,hashlib;sys.path[:0]=['.','src'];from eval.synth import generate;"
            "d=generate(5);print(hashlib.sha256(b''.join(d.files[k] for k in sorted(d.files))).hexdigest())")
    outs = {subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env={**os.environ, "PYTHONHASHSEED": hs}).stdout.strip() for hs in ("1", "2", "99")}
    assert len(outs) == 1 and len(next(iter(outs))) == 64


def test_different_seeds_differ_and_same_seed_repeats():
    h = lambda d: hashlib.sha256(d.files["orders.json"]).hexdigest()
    assert h(generate(1)) == h(generate(1)) and h(generate(1)) != h(generate(2))


def test_every_gold_link_names_real_tables_and_columns(th):
    from dataforge.core.ingest import parse_file
    ds = generate(4)
    cols = {}
    for n, b in ds.files.items():
        for t in parse_file(n, b).tables:
            cols[t.name] = set(t.columns)
    for ct, cc, pt, pc in ds.gold:
        assert cc in cols[ct] and pc in cols[pt]


def test_thresholds_file_is_fully_consumed(th):
    import yaml
    raw = yaml.safe_load(open("configs/thresholds.yaml"))
    pub = th.public_dict()
    for section in ("scoring", "validation", "grounding", "kpi"):
        assert set(raw[section]) <= set(pub[section]) | {"max_kpis"}, section
    assert set(raw["personas"]) == set(pub["personas"])
