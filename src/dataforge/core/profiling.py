"""Column typing, roles and statistics. Fails closed on NaN/inf and on out-of-range numbers."""
from __future__ import annotations

import math
import re
from functools import lru_cache
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from .ingest import Table
from .policy import is_pii_column, mask_value
from .textutil import ID_TOKENS, tokens

_INT = re.compile(r"^[+-]?\d{1,18}$")
_FLOAT = re.compile(r"^[+-]?(\d+\.\d*|\.\d+|\d+)([eE][+-]?\d+)?$")
_ZERO_LEAD = re.compile(r"^[+-]?0\d+$")
_MEASURE_HINTS = frozenset("amount price total revenue cost qty quantity count sales score rating margin profit discount weight age spend".split())
_MAX_ABS = 1e18


@dataclass
class ColumnProfile:
    name: str
    dtype: str            # int | float | bool | date | string
    role: str             # id | measure | dimension | time | text
    n_rows: int
    null_rate: float
    n_distinct: int
    unique_ratio: float
    minimum: Any = None
    maximum: Any = None
    samples: list[str] = field(default_factory=list)
    pii: bool = False
    bad_values: int = 0   # values dropped because they were NaN/inf, out of range or did not fit the column type


@dataclass
class TableProfile:
    name: str
    n_rows: int
    columns: dict[str, ColumnProfile]


_ISO_DATE = re.compile(r"^(\d{4})[-/](\d{2})[-/](\d{2})(?:[T ]\d{2}:\d{2}:\d{2}Z?)?$")
_DMY_MON = re.compile(r"^\d{1,2}-[A-Za-z]{3}-\d{4}$")


@lru_cache(maxsize=100_000)
def _parse_date(s: str) -> date | None:
    """Fast path for ISO-like dates; strptime only for the one textual format. Non-dates fail on a cheap pattern check."""
    m = _ISO_DATE.match(s)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    if _DMY_MON.match(s):
        try:
            return datetime.strptime(s, "%d-%b-%Y").date()
        except ValueError:
            return None
    return None


def _kind(v: Any) -> str | None:
    """Classify one raw value: int | float | bool | date | string | bad | None (missing)."""
    if v is None:
        return None
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, int):
        return "int" if abs(v) <= _MAX_ABS else "bad"
    if isinstance(v, float):
        return "float" if math.isfinite(v) and abs(v) <= _MAX_ABS else "bad"
    s = str(v).strip()
    if not s:
        return None
    if s.lower() in ("true", "false"):
        return "bool"
    if _ZERO_LEAD.match(s):
        return "string"  # codes such as 00123 keep their leading zeros
    if _INT.match(s):
        return "int"
    if _FLOAT.match(s):
        f = float(s)
        return "float" if math.isfinite(f) and abs(f) <= _MAX_ABS else "bad"
    if s.lower() in ("nan", "inf", "-inf", "+inf", "infinity", "-infinity"):
        return "bad"
    return "date" if _parse_date(s) else "string"


def infer_dtype(values: list[Any]) -> str:
    kinds = [k for k in (_kind(v) for v in values) if k is not None]
    if not kinds:
        return "string"
    n = len(kinds)
    c = {k: kinds.count(k) for k in set(kinds)}
    good = n - c.get("bad", 0)
    if good == 0:
        return "string"
    numeric = c.get("int", 0) + c.get("float", 0)
    if c.get("bool", 0) == good:
        return "bool"
    bad_share = c.get("bad", 0) / n
    if bad_share <= 0.2 and numeric / good >= 0.95 and c.get("string", 0) == 0:  # a few NaN/inf placeholders do not make a column text
        return "float" if c.get("float", 0) else "int"
    if c.get("date", 0) / n >= 0.95:
        return "date"
    return "string"


def coerce_value(v: Any, dtype: str) -> tuple[Any, bool]:
    """Return (typed value or None, was_bad). Missing values are not 'bad'."""
    k = _kind(v)
    if k is None:
        return None, False
    if k == "bad":
        return None, True
    try:
        if dtype == "int":
            return (int(str(v).strip()) if not isinstance(v, int) or isinstance(v, bool) else v), False
        if dtype == "float":
            f = float(v) if not isinstance(v, str) else float(v.strip())
            return (f, False) if math.isfinite(f) and abs(f) <= _MAX_ABS else (None, True)
        if dtype == "bool":
            return (v if isinstance(v, bool) else str(v).strip().lower() == "true"), False
        if dtype == "date":
            d = _parse_date(str(v).strip())
            return (d, False) if d else (None, True)
    except (ValueError, TypeError, OverflowError):
        return None, True
    return str(v).strip(), False


def _role(name: str, dtype: str, n_distinct: int, unique_ratio: float, n_rows: int) -> str:
    toks = set(tokens(name))
    if dtype == "date":
        return "time"
    if dtype in ("int", "string") and (toks & ID_TOKENS or name in ("_rid", "_parent_rid", "line_no")):
        return "id"
    if dtype in ("int", "string") and unique_ratio >= 0.98 and n_rows >= 20:
        return "id"
    if dtype == "float":
        return "measure"
    if dtype == "int":
        return "measure" if (toks & _MEASURE_HINTS or n_distinct > 12) else "dimension"
    if dtype == "bool":
        return "dimension"
    return "dimension" if n_distinct <= max(50, int(0.2 * n_rows)) and unique_ratio <= 0.9 else "text"


def profile_column(name: str, values: list[Any]) -> ColumnProfile:
    dtype = infer_dtype(values)
    typed, bad = [], 0
    for v in values:
        tv, b = coerce_value(v, dtype)
        bad += b
        if tv is not None:
            typed.append(tv)
    n = len(values)
    keys = {str(t) for t in typed}
    distinct = len(keys)
    unique_ratio = distinct / len(typed) if typed else 0.0
    ordered = sorted(typed) if dtype in ("int", "float", "date") and typed else []
    samples = sorted(keys)[:5]
    pii = is_pii_column(name, samples)
    role = _role(name, dtype, distinct, unique_ratio, n)
    return ColumnProfile(
        name=name, dtype=dtype, role=role, n_rows=n, null_rate=(n - len(typed) - bad) / n if n else 0.0,
        n_distinct=distinct, unique_ratio=unique_ratio,
        minimum=(ordered[0].isoformat() if dtype == "date" else ordered[0]) if ordered else None,
        maximum=(ordered[-1].isoformat() if dtype == "date" else ordered[-1]) if ordered else None,
        samples=[mask_value(s) for s in samples] if pii else samples, pii=pii, bad_values=bad,
    )


def profile_table(table: Table) -> TableProfile:
    cols = {c: profile_column(c, [r.get(c) for r in table.rows]) for c in table.columns}
    return TableProfile(table.name, len(table.rows), cols)


def coerce_table(table: Table, profile: TableProfile) -> list[tuple[Any, ...]]:
    """Typed rows (as tuples, in column order) ready for the analytics engine."""
    dtypes = [profile.columns[c].dtype for c in table.columns]
    return [tuple(coerce_value(r.get(c), dt)[0] for c, dt in zip(table.columns, dtypes)) for r in table.rows]
