import json
import random

import pytest

from dataforge.core.ingest import ParseError, parse_csv, parse_file, parse_json, parse_text, parse_xml


def test_csv_detects_delimiter_bom_and_blank_values():
    p = parse_csv("t", "\ufeffa;b\n1;\n2;x\n")
    assert p.tables[0].columns == ["a", "b"]
    assert p.tables[0].rows == [{"a": "1", "b": None}, {"a": "2", "b": "x"}]


def test_csv_ragged_rows_warn():
    p = parse_csv("t", "a,b,c\n1,2\n3,4,5,6\n")
    assert len(p.tables[0].rows) == 2 and "different number" in p.warnings[0]


def test_csv_duplicate_and_empty_headers_are_made_unique():
    assert parse_csv("t", "a,a,\n1,2,3\n").tables[0].columns == ["a", "a_2", "col_3"]


def test_csv_roundtrip_property():
    rng = random.Random(1)
    for _ in range(25):
        cols = [f"c{i}" for i in range(rng.randint(1, 6))]
        rows = [[str(rng.randint(0, 10**6)) for _ in cols] for _ in range(rng.randint(1, 30))]
        text = "\n".join([",".join(cols)] + [",".join(r) for r in rows])
        got = parse_csv("t", text).tables[0].rows
        assert [[r[c] for c in cols] for r in got] == [[v if v != "" else None for v in r] for r in rows]


def test_json_nested_list_becomes_child_table_with_structural_link():
    p = parse_json("o", json.dumps({"orders": [{"id": 1, "items": [{"sku": "A"}, {"sku": "B"}]}, {"id": 2, "items": [{"sku": "A"}]}]}))
    names = {t.name: len(t.rows) for t in p.tables}
    assert names == {"o": 2, "o_items": 3}
    assert (p.links[0].child_table, p.links[0].child_col, p.links[0].parent_col) == ("o_items", "_parent_rid", "_rid")


def test_json_ndjson_and_scalar_list():
    assert len(parse_json("n", '{"a":1}\n{"a":2}\n').tables[0].rows) == 2
    assert parse_json("n", "[1,2,3]").tables[0].rows[0]["value"] == 1


def test_json_invalid_reports_line():
    with pytest.raises(ParseError, match="invalid JSON"):
        parse_json("n", "{bad")


def test_xml_repeated_tags_and_wrapper():
    p = parse_xml("p", "<c><items><item id='1'><n>X</n></item><item id='2'><n>Y</n></item></items></c>")
    assert [r["id"] for r in p.tables[0].rows] == ["1", "2"]


def test_xml_rejects_doctype_and_entities():
    with pytest.raises(ParseError, match="DOCTYPE"):
        parse_xml("p", '<!DOCTYPE a [<!ENTITY x "y">]><a><b/></a>')


def test_text_extracts_entities_and_redacts_pii():
    p = parse_text("n", "Refund for ORD-1042 please, email ann@example.com\nAll good with SKU-0009")
    names = {t.name for t in p.tables}
    assert {"n", "n_ord", "n_sku"} <= names
    assert "ann@example.com" not in p.tables[0].rows[0]["text"]
    assert any(l.child_table == "n_ord" and l.parent_table == "n" for l in p.links)


def test_unsupported_and_empty_files_rejected():
    with pytest.raises(ParseError, match="unsupported"):
        parse_file("a.exe", b"x")
    with pytest.raises(ParseError, match="empty"):
        parse_file("a.csv", b"   ")


def test_latin1_fallback_warns():
    p = parse_file("a.csv", "n\ncaf\xe9\n".encode("latin-1"))
    assert p.tables[0].rows[0]["n"] == "café" and p.warnings
