"""Two-layer validation. Layer 1: shape and type. Layer 2: semantic bounds with explicit isfinite checks."""
from __future__ import annotations

import math
from typing import Any

from .ingest import Table

MAX_COLUMNS = 200


class ValidationError(ValueError):
    """Raised when untrusted data (a file, a model reply) fails validation."""


def validate_table(table: Table, max_rows: int) -> None:
    if not table.columns:
        raise ValidationError(f"{table.name}: no columns")
    if len(set(table.columns)) != len(table.columns):
        raise ValidationError(f"{table.name}: duplicate column names")
    if len(table.columns) > MAX_COLUMNS:
        raise ValidationError(f"{table.name}: more than {MAX_COLUMNS} columns")
    if not table.rows:
        raise ValidationError(f"{table.name}: no data rows")
    if len(table.rows) > max_rows:
        raise ValidationError(f"{table.name}: {len(table.rows)} rows exceeds the limit of {max_rows}")


def finite_number(x: Any, lo: float = -1e18, hi: float = 1e18) -> float:
    """Layer 1: it is a real number. Layer 2: finite and inside [lo, hi]. Booleans are rejected."""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        raise ValidationError(f"expected a number, got {type(x).__name__}")
    if not math.isfinite(x):
        raise ValidationError("number is NaN or infinite")
    if not (lo <= x <= hi):
        raise ValidationError(f"number {x} outside [{lo}, {hi}]")
    return float(x)


def validate_kpi_selection(obj: Any, allowed_ids: set[str], max_n: int) -> tuple[list[str], str]:
    """The model may only pick from candidate ids we generated; anything else fails closed."""
    if not isinstance(obj, dict):
        raise ValidationError("reply is not a JSON object")
    sel = obj.get("selected")
    if not isinstance(sel, list) or not sel or not all(isinstance(s, str) for s in sel):
        raise ValidationError("'selected' must be a non-empty list of strings")
    if len(sel) > max_n:
        raise ValidationError("too many KPIs selected")
    unknown = [s for s in sel if s not in allowed_ids]
    if unknown:
        raise ValidationError(f"unknown KPI id(s): {unknown[:3]}")
    if len(set(sel)) != len(sel):
        raise ValidationError("duplicate KPI ids")
    rationale = obj.get("rationale", "")
    if not isinstance(rationale, str):
        raise ValidationError("'rationale' must be a string")
    return sel, rationale[:400]


def recover_json(text: str) -> Any:
    """Three-stage recovery of a JSON object from a model reply: direct, fenced block, outermost braces."""
    import json
    import re

    attempts = [text.strip()]
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fenced:
        attempts.append(fenced.group(1).strip())
    lo, hi = text.find("{"), text.rfind("}")
    if 0 <= lo < hi:
        attempts.append(text[lo:hi + 1])
    for a in attempts:
        try:
            return json.loads(a)
        except (ValueError, TypeError):
            continue
    raise ValidationError("reply did not contain valid JSON")
