import math

from dataforge.core.ingest import Table
from dataforge.core.profiling import coerce_value, infer_dtype, profile_column, profile_table


def test_nan_and_inf_never_become_numbers():
    vals = [str(i) for i in range(40)] + ["nan", "inf", "-Infinity"]
    p = profile_column("x", vals)
    assert p.dtype == "int" and p.bad_values == 3
    assert coerce_value("nan", "float") == (None, True)
    assert coerce_value(float("inf"), "float") == (None, True)
    assert coerce_value(float("nan"), "float") == (None, True)


def test_out_of_range_numbers_are_bad():
    assert coerce_value(10**30, "int")[1] is True
    assert infer_dtype(["1e400"]) == "string"


def test_leading_zero_codes_stay_strings():
    assert infer_dtype(["001", "002", "003"]) == "string"


def test_types_and_roles():
    rows = [{"customer_id": str(i), "amount": f"{i}.5", "joined": "2024-01-02", "city": "Pune" if i % 2 else "Delhi",
             "qty": str(i % 5)} for i in range(60)]
    tp = profile_table(Table("t", list(rows[0]), rows))
    c = tp.columns
    assert (c["customer_id"].dtype, c["customer_id"].role) == ("int", "id")
    assert (c["amount"].dtype, c["amount"].role) == ("float", "measure")
    assert c["joined"].role == "time" and c["city"].role == "dimension"
    assert c["qty"].role == "measure"  # name hint beats small domain


def test_pii_samples_are_masked():
    p = profile_column("email", [f"user{i}@example.com" for i in range(10)])
    assert p.pii and all("user" not in s.split("@")[0][1:] for s in p.samples)


def test_stats_finite():
    p = profile_column("v", [str(i) for i in range(10)])
    assert math.isfinite(p.null_rate) and p.minimum == 0 and p.maximum == 9
