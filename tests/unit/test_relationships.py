import random

import pytest

from dataforge.core.ingest import Table
from dataforge.core.profiling import profile_table
from dataforge.core.relationships import discover_links, name_similarity, normalize_key


def tbl(name, rows):
    return Table(name, list(rows[0]), rows)


def discover(th, *tables):
    return discover_links(list(tables), {t.name: profile_table(t) for t in tables}, th)


def test_normalize_key_is_idempotent_and_collapses_formatting():
    rng = random.Random(3)
    for _ in range(200):
        v = rng.choice(["C-0042", "  c-42 ", "007", "ABC", "x0y"])
        assert normalize_key(normalize_key(v)) == normalize_key(v)
    assert normalize_key("C-0042") == normalize_key(" c-42 ") and normalize_key("007") == normalize_key("7")
    assert normalize_key(None) is None and normalize_key("  ") is None and normalize_key("100") == "100"


@pytest.mark.parametrize("child,ptable,pcol,minimum", [("CustomerRef", "customers", "id", 0.9), ("cust_no", "customers", "customer_id", 0.9),
                                                       ("prodCode", "products", "ProductCode", 0.5)])
def test_name_similarity_handles_aliases(child, ptable, pcol, minimum):
    assert name_similarity(child, ptable, pcol) >= minimum


def test_unrelated_names_score_low():
    assert name_similarity("status", "customers", "customer_id") < 0.3


def test_foreign_key_is_accepted_even_with_messy_formatting(th):
    cust = tbl("customers", [{"customer_id": f"C-{i:04d}", "name": f"n{i}"} for i in range(1, 60)])
    orders = tbl("orders", [{"order_id": f"O{i}", "customer_id": (f" c-{(i % 59) + 1} " if i % 3 else f"C-{(i % 59) + 1:04d}")} for i in range(300)])
    links = discover(th, cust, orders)
    top = next(l for l in links if (l.child_table, l.child_col) == ("orders", "customer_id"))
    assert top.parent_table == "customers" and top.band == "accept"


def test_small_domain_integers_are_not_linked_to_unique_ids(th):
    """qty is 1..5 and every value exists in item_id: the classic value-overlap trap."""
    items = tbl("items", [{"item_id": i, "qty": (i % 5) + 1, "note": f"n{i}"} for i in range(1, 200)])
    other = tbl("orders", [{"order_id": i, "qty": (i % 5) + 1} for i in range(1, 200)])
    links = discover(th, items, other)
    assert not [l for l in links if l.child_col == "qty" and l.band == "accept"]


def test_unique_to_unique_ids_need_name_evidence(th):
    a = tbl("alphas", [{"id": i, "x": i * 2} for i in range(1, 80)])
    b = tbl("betas", [{"id": i, "y": i * 3} for i in range(1, 50)])
    assert all(l.band != "accept" for l in discover(th, a, b))


def test_structural_columns_are_never_scored(th):
    a = tbl("a", [{"_rid": i, "v": i} for i in range(1, 60)])
    b = tbl("b", [{"_rid": i, "_parent_rid": i, "w": i} for i in range(1, 60)])
    struct = {"_rid", "_parent_rid"}
    assert all(l.child_col not in struct and l.parent_col not in struct for l in discover(th, a, b))


def test_scores_are_bounded_and_monotone_in_overlap(th):
    parent = tbl("parents", [{"parent_id": i} for i in range(1, 101)])
    scores = []
    for orphan_share in (0.0, 0.2, 0.5):
        n_bad = int(200 * orphan_share)
        child = tbl("kids", [{"parent_id": (i % 100) + 1 if i >= n_bad else 5000 + (i % 7)} for i in range(200)])
        links = discover(th, parent, child)
        scores.append(next(l.score for l in links if l.child_table == "kids"))
    assert all(0 <= s <= 1 for s in scores) and scores[0] > scores[1] > scores[2]
