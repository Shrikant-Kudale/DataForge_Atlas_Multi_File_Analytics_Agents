import gzip
import json
import time

import pytest

from dataforge.core.ingest import parse_json, truncate_tables
from dataforge.core.profiling import _parse_date, profile_column
from dataforge.security.sanitize import PayloadTooLarge, UploadRejected, gunzip_capped, sanitize_notes, split_gz


def test_truncation_keeps_nested_children_consistent():
    doc = {"orders": [{"id": i, "items": [{"sku": f"S{i}-{j}"} for j in range(3)]} for i in range(1, 101)]}
    parsed = parse_json("orders", json.dumps(doc))
    warnings = truncate_tables(parsed.tables, parsed.links, 40)
    by = {t.name: t for t in parsed.tables}
    kept = {r["_rid"] for r in by["orders"].rows}
    assert len(by["orders"].rows) == 40 and len(by["orders_items"].rows) == 40  # every table is capped at the limit
    assert {r["_parent_rid"] for r in by["orders_items"].rows} <= kept  # no child points at a removed parent
    assert any("orders: analysed 40 of 100" in w for w in warnings) and any("orders_items" in w for w in warnings)


def test_truncation_is_a_no_op_under_the_limit():
    parsed = parse_json("o", json.dumps([{"id": 1}, {"id": 2}]))
    assert truncate_tables(parsed.tables, parsed.links, 10) == [] and len(parsed.tables[0].rows) == 2


def test_gunzip_roundtrip_and_cap():
    raw = b"a,b\n" + b"1,2\n" * 1000
    assert gunzip_capped(gzip.compress(raw), 10_000_000) == raw
    with pytest.raises(PayloadTooLarge, match="expands to more than"):
        gunzip_capped(gzip.compress(b"0" * 5_000_000), 1_000_000)  # a small file that explodes
    with pytest.raises(UploadRejected):
        gunzip_capped(b"definitely not gzip", 1000)


def test_split_gz_and_notes_sanitising():
    assert split_gz("orders.csv.GZ") == ("orders.csv", True) and split_gz("a.csv") == ("a.csv", False)
    notes = sanitize_notes(["sent the first 100 rows\x00\x1b", "", "x" * 999, 5] + ["n"] * 20)
    assert "\x00" not in notes[0] and len(notes[1]) == 300 and len(notes) <= 8 and sanitize_notes("nope") == []


@pytest.mark.parametrize("value,expected", [("2025-03-04", True), ("2025/03/04", True), ("2025-03-04T10:11:12Z", True), ("04-Mar-2025", True),
                                            ("2025-13-45", False), ("C1234", False), ("City12", False), ("12", False), ("2025-3-4", False)])
def test_fast_date_detection(value, expected):
    assert (_parse_date(value) is not None) is expected


def test_date_column_profiling_is_fast_and_correct():
    values = [f"2025-0{1 + i % 9}-1{i % 10}" for i in range(60_000)]
    t0 = time.perf_counter()
    p = profile_column("order_date", values)
    assert p.dtype == "date" and p.role == "time" and time.perf_counter() - t0 < 5.0  # was about 20 s with strptime
