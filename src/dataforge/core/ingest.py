"""Parse CSV, JSON, NDJSON, XML and plain text into flat tables. Pure: takes text, returns data."""
from __future__ import annotations

import csv
import io
import json
import re
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from .policy import redact_text


class ParseError(ValueError):
    """Raised for any input the parsers refuse; the message is safe to show to the user."""


@dataclass
class Table:
    name: str
    columns: list[str]
    rows: list[dict[str, Any]]
    source: str = ""
    kind: str = "tabular"  # tabular | nested | text | entities


@dataclass(frozen=True)
class StructuralLink:
    child_table: str
    child_col: str
    parent_table: str
    parent_col: str
    reason: str


@dataclass
class ParsedFile:
    tables: list[Table] = field(default_factory=list)
    links: list[StructuralLink] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


_MAX_DEPTH = 3
_DTD = re.compile(r"<!\s*(DOCTYPE|ENTITY)", re.I)
_ENTITY = re.compile(r"\b([A-Z]{2,6})-(\d{2,8})\b")
_POS = frozenset("good great excellent love loved happy fast helpful perfect amazing thanks resolved".split())
_NEG = frozenset("bad slow broken late refund angry terrible damaged missing wrong cancel cancelled complaint poor".split())


def table_name(filename: str) -> str:
    stem = filename.rsplit("/", 1)[-1].rsplit(".", 1)[0].lower()
    name = re.sub(r"[^a-z0-9]+", "_", stem).strip("_")
    if not name:
        return "table"
    return f"t_{name}" if name[0].isdigit() else name


def decode_bytes(data: bytes) -> tuple[str, list[str]]:
    try:
        return data.decode("utf-8-sig"), []
    except UnicodeDecodeError:
        return data.decode("latin-1"), ["file was not UTF-8; decoded as Latin-1"]


def _clean_headers(header: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    out: list[str] = []
    for i, h in enumerate(header):
        base = (h or "").strip() or f"col_{i + 1}"
        seen[base] = seen.get(base, 0) + 1
        out.append(base if seen[base] == 1 else f"{base}_{seen[base]}")
    return out


def parse_csv(name: str, text: str, source: str = "") -> ParsedFile:
    text = text.lstrip("\ufeff")
    if not text.strip():
        raise ParseError("file is empty")
    first = text.splitlines()[0]
    counts = {d: first.count(d) for d in (",", ";", "\t", "|")}
    delim = max(counts, key=lambda d: counts[d]) if max(counts.values()) > 0 else ","
    reader = csv.reader(io.StringIO(text), delimiter=delim)
    try:
        columns = _clean_headers(next(reader))
        rows, ragged = [], 0
        for rec in reader:
            if not rec or all(not c.strip() for c in rec):
                continue
            if len(rec) != len(columns):
                ragged += 1
            rec = (rec + [""] * len(columns))[: len(columns)]
            rows.append({c: (v.strip() or None) for c, v in zip(columns, rec)})
    except csv.Error as exc:
        raise ParseError(f"invalid CSV: {exc}") from exc
    warnings = [f"{ragged} row(s) had a different number of fields and were padded or truncated"] if ragged else []
    return ParsedFile([Table(name, columns, rows, source)], [], warnings)


def _flatten_record(rec: dict[str, Any], prefix: str = "") -> tuple[dict[str, Any], dict[str, list[dict[str, Any]]]]:
    flat: dict[str, Any] = {}
    children: dict[str, list[dict[str, Any]]] = {}
    for k, v in rec.items():
        key = f"{prefix}{k}"
        if isinstance(v, dict):
            f, c = _flatten_record(v, key + "_")
            flat.update(f)
            children.update(c)
        elif isinstance(v, list):
            if v and all(isinstance(x, dict) for x in v):
                children[key] = v
            else:
                flat[key] = "|".join(str(x) for x in v) if v else None
        else:
            flat[key] = v
    return flat, children


def records_to_tables(name: str, records: list[dict[str, Any]], source: str, depth: int = 0) -> ParsedFile:
    out = ParsedFile()
    flat_rows: list[dict[str, Any]] = []
    child_rows: dict[str, list[dict[str, Any]]] = {}
    for idx, rec in enumerate(records, start=1):
        flat, children = _flatten_record(rec)
        flat_rows.append(flat)
        for ck, items in children.items():
            for it in items:
                child_rows.setdefault(ck, []).append({**it, "_parent_rid": idx})
    cols: list[str] = []
    for r in flat_rows:
        for c in r:
            if c not in cols:
                cols.append(c)
    rows = [{"_rid": i, **{c: r.get(c) for c in cols}} for i, r in enumerate(flat_rows, start=1)]
    kind = "nested" if depth else "tabular"
    out.tables.append(Table(name, ["_rid", *cols], rows, source, kind))
    for ck, items in child_rows.items():
        if depth + 1 >= _MAX_DEPTH:
            out.warnings.append(f"nested list '{ck}' in {name} skipped (depth limit {_MAX_DEPTH})")
            continue
        sub = records_to_tables(f"{name}_{table_name(ck)}", items, source, depth + 1)
        out.tables.extend(sub.tables)
        out.links.extend(sub.links)
        out.warnings.extend(sub.warnings)
        out.links.append(StructuralLink(f"{name}_{table_name(ck)}", "_parent_rid", name, "_rid", "nested list"))
    return out


def _find_records(data: Any) -> tuple[list[dict[str, Any]], list[str]]:
    if isinstance(data, list):
        if data and all(isinstance(x, dict) for x in data):
            return data, []
        if data and all(not isinstance(x, (dict, list)) for x in data):
            return [{"value": x} for x in data], []
        raise ParseError("JSON array must contain objects")
    if isinstance(data, dict):
        lists = [(k, v) for k, v in data.items() if isinstance(v, list) and v and all(isinstance(x, dict) for x in v)]
        if lists:
            lists.sort(key=lambda kv: len(kv[1]), reverse=True)
            warn = [f"JSON key(s) other than '{lists[0][0]}' were ignored"] if len(data) > 1 else []
            return lists[0][1], warn
        return [data], []
    raise ParseError("JSON must be an object or an array of objects")


def parse_json(name: str, text: str, source: str = "") -> ParsedFile:
    text = text.lstrip("\ufeff").strip()
    if not text:
        raise ParseError("file is empty")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as first:
        try:
            data = [json.loads(line) for line in text.splitlines() if line.strip()]
        except json.JSONDecodeError:
            raise ParseError(f"invalid JSON: {first.msg} (line {first.lineno})") from first
    records, warnings = _find_records(data)
    parsed = records_to_tables(name, records, source)
    parsed.warnings = warnings + parsed.warnings
    return parsed


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _element_to_record(e: ET.Element) -> dict[str, Any]:
    rec: dict[str, Any] = {_local(k): v for k, v in e.attrib.items()}
    groups: dict[str, list[ET.Element]] = {}
    for ch in e:
        groups.setdefault(_local(ch.tag), []).append(ch)
    for tag, items in groups.items():
        if all(len(i) == 0 and not i.attrib for i in items):
            vals = [(i.text or "").strip() or None for i in items]
            rec[tag] = vals[0] if len(vals) == 1 else "|".join(v for v in vals if v)
        elif len(items) == 1:
            rec[tag] = _element_to_record(items[0])
        else:
            rec[tag] = [_element_to_record(i) for i in items]
    if not groups and (e.text or "").strip():
        rec["text"] = e.text.strip()
    return rec


def parse_xml(name: str, text: str, source: str = "") -> ParsedFile:
    if _DTD.search(text):
        raise ParseError("XML with DOCTYPE or ENTITY declarations is rejected")
    try:
        root = ET.fromstring(text.lstrip("\ufeff").strip())
    except ET.ParseError as exc:
        raise ParseError(f"invalid XML: {exc}") from exc
    children = list(root)
    if not children:
        raise ParseError("XML has no child elements to read as records")
    tag = Counter(_local(c.tag) for c in children).most_common(1)[0][0]
    elems = [c for c in children if _local(c.tag) == tag]
    if len(elems) == 1 and len(list(elems[0])) > 1:  # wrapper element such as <catalog><items><item/>..
        inner = list(elems[0])
        itag = Counter(_local(c.tag) for c in inner).most_common(1)[0][0]
        elems = [c for c in inner if _local(c.tag) == itag]
    return records_to_tables(name, [_element_to_record(e) for e in elems], source)


def parse_text(name: str, text: str, source: str = "") -> ParsedFile:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        raise ParseError("file is empty")
    out = ParsedFile()
    rows: list[dict[str, Any]] = []
    ents: dict[str, list[dict[str, Any]]] = {}
    for i, ln in enumerate(lines, start=1):
        words = set(re.findall(r"[a-z']+", ln.lower()))
        rows.append({"line_no": i, "text": redact_text(ln)[:500], "sentiment": len(words & _POS) - len(words & _NEG)})
        for prefix, num in sorted(set(_ENTITY.findall(ln))):
            ents.setdefault(prefix.lower(), []).append({"line_no": i, "entity": f"{prefix}-{num}"})
    out.tables.append(Table(name, ["line_no", "text", "sentiment"], rows, source, "text"))
    for prefix, items in ents.items():
        tname = f"{name}_{prefix}"
        out.tables.append(Table(tname, ["line_no", "entity"], items, source, "entities"))
        out.links.append(StructuralLink(tname, "line_no", name, "line_no", "entity mentioned on line"))
    return out


def truncate_tables(tables: list[Table], links: list[StructuralLink], max_rows: int) -> list[str]:
    """Keep at most max_rows rows per table, and drop child rows whose parent row was cut, so nested data stays consistent."""
    original = {t.name: len(t.rows) for t in tables}
    by = {t.name: t for t in tables}
    for _ in range(6):  # a few passes settle parent -> child -> grandchild chains
        changed = False
        for t in tables:
            if len(t.rows) > max_rows:
                t.rows, changed = t.rows[:max_rows], True
        for l in links:
            child, parent = by[l.child_table], by[l.parent_table]
            if len(parent.rows) < original[parent.name]:
                keep = {r.get(l.parent_col) for r in parent.rows}
                kept = [r for r in child.rows if r.get(l.child_col) in keep]
                if len(kept) != len(child.rows):
                    child.rows, changed = kept, True
        if not changed:
            break
    return [f"{t.name}: analysed {len(t.rows):,} of {original[t.name]:,} rows (limit {max_rows:,} per table); totals and averages cover only those rows"
            for t in tables if len(t.rows) < original[t.name]]


def parse_file(filename: str, data: bytes) -> ParsedFile:
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    name = table_name(filename)
    text, warns = decode_bytes(data)
    if ext in ("csv", "tsv"):
        parsed = parse_csv(name, text, filename)
    elif ext in ("json", "ndjson", "jsonl"):
        parsed = parse_json(name, text, filename)
    elif ext == "xml":
        parsed = parse_xml(name, text, filename)
    elif ext in ("txt", "log", "md"):
        parsed = parse_text(name, text, filename)
    else:
        raise ParseError(f"unsupported file type '.{ext}' (use csv, tsv, json, ndjson, xml or txt)")
    parsed.warnings = warns + parsed.warnings
    return parsed
