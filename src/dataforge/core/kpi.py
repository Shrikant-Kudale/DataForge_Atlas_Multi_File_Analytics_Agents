"""KPI candidate generation. SQL is assembled only from quoted identifiers and fixed templates."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .joinplan import quote_ident
from .textutil import humanize, tokens

_REVENUE = frozenset("revenue sales amount total price spend".split())
_QTY = frozenset("qty quantity units count".split())
_SEGMENT_HINT = frozenset("category status city region segment type channel country state tier".split())


@dataclass(frozen=True)
class UCol:
    alias: str
    table: str
    col: str
    dtype: str
    role: str
    n_distinct: int
    pii: bool = False
    is_key: bool = False   # unique identifier of its own table (counts an entity)


@dataclass(frozen=True)
class MainInfo:
    expr: str
    title: str
    unit: str
    dim_alias: str | None
    time_alias: str | None


@dataclass(frozen=True)
class KpiCandidate:
    id: str
    kind: str          # kpi | bar | line
    title: str
    sql: str
    formula: str
    sources: tuple[str, ...]
    tags: tuple[str, ...]
    unit: str = ""     # currency | count | ratio | ""


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:60]


def _is_hint(col: UCol, hints: frozenset[str]) -> bool:
    return bool(set(tokens(col.col)) & hints)


def generate_candidates(view: str, cols: list[UCol], root_table: str, top_n: int) -> tuple[list[KpiCandidate], MainInfo]:
    v = quote_ident(view)
    out: list[KpiCandidate] = []
    measures = [c for c in cols if c.role == "measure" and not c.pii]
    dims = [c for c in cols if c.role == "dimension" and 2 <= c.n_distinct <= 50 and not c.pii]
    times = [c for c in cols if c.role == "time"]
    ids = [c for c in cols if c.role == "id" and c.col not in ("_rid", "_parent_rid") and not c.pii]
    price = next((c for c in measures if _is_hint(c, _REVENUE)), None)
    qty = next((c for c in measures if _is_hint(c, _QTY) and (price is None or c.alias != price.alias)), None)

    out.append(KpiCandidate(f"rows_{_slug(root_table)}", "kpi", f"{humanize(root_table)} rows", f"SELECT COUNT(*) AS value FROM {v}",
                            f"COUNT(*) over {root_table}", (root_table,), ("volume",), "count"))
    seen_keys: set[str] = set()
    for c in ids:
        if c.is_key and c.table not in seen_keys:
            seen_keys.add(c.table)
            out.append(KpiCandidate(f"distinct_{_slug(c.table)}", "kpi", f"Distinct {humanize(c.table).lower()}",
                                    f"SELECT COUNT(DISTINCT {quote_ident(c.alias)}) AS value FROM {v}",
                                    f"COUNT(DISTINCT {c.table}.{c.col})", (f"{c.table}.{c.col}",), ("volume",), "count"))
    main_expr, main_title, main_sources, main_unit = None, None, (), ""
    if price and qty:
        main_expr = f"{quote_ident(qty.alias)} * {quote_ident(price.alias)}"
        main_title, main_unit = "Revenue", "currency"
        main_sources = (f"{qty.table}.{qty.col}", f"{price.table}.{price.col}")
        out.append(KpiCandidate("revenue_total", "kpi", "Revenue", f"SELECT SUM({main_expr}) AS value FROM {v}",
                                f"SUM({qty.col} * {price.col})", main_sources, ("revenue",), "currency"))
        out.append(KpiCandidate("revenue_avg_line", "kpi", "Average line value", f"SELECT AVG({main_expr}) AS value FROM {v}",
                                f"AVG({qty.col} * {price.col})", main_sources, ("revenue", "quality"), "currency"))
    for m in measures:
        if main_expr and m.alias in (price.alias if price else "", qty.alias if qty else ""):
            continue
        unit = "currency" if _is_hint(m, _REVENUE) else ""
        tag = ("revenue",) if unit else ("volume",)
        if m.table == root_table:  # summing a dimension attribute across fact rows would double count it
            out.append(KpiCandidate(f"sum_{_slug(m.alias)}", "kpi", f"Total {humanize(m.alias).lower()}",
                                    f"SELECT SUM({quote_ident(m.alias)}) AS value FROM {v}", f"SUM({m.table}.{m.col})",
                                    (f"{m.table}.{m.col}",), tag, unit))
        out.append(KpiCandidate(f"avg_{_slug(m.alias)}", "kpi", f"Average {humanize(m.alias).lower()}" + ("" if m.table == root_table else f" ({humanize(m.table).lower()})"),
                                f"SELECT AVG({quote_ident(m.alias)}) AS value FROM {v}", f"AVG({m.table}.{m.col})",
                                (f"{m.table}.{m.col}",), ("quality",), unit))
        if main_expr is None and main_title is None:
            main_expr, main_title, main_unit, main_sources = quote_ident(m.alias), humanize(m.alias), unit, (f"{m.table}.{m.col}",)
    if main_expr is None:
        main_expr, main_title, main_unit = "1", "Rows", "count"
    dims.sort(key=lambda c: (not _is_hint(c, _SEGMENT_HINT), c.n_distinct, c.alias))
    for d in dims[:3]:
        out.append(KpiCandidate(
            f"by_{_slug(d.alias)}", "bar", f"{main_title} by {humanize(d.alias).lower()}",
            f"SELECT CAST({quote_ident(d.alias)} AS VARCHAR) AS label, SUM({main_expr}) AS value FROM {v} "
            f"WHERE {quote_ident(d.alias)} IS NOT NULL GROUP BY 1 ORDER BY 2 DESC NULLS LAST LIMIT {int(top_n)}",
            f"SUM({main_title.lower()}) GROUP BY {d.col}", (f"{d.table}.{d.col}", *main_sources), ("segment",), main_unit))
    if times:
        t = times[0]
        out.append(KpiCandidate(
            f"trend_{_slug(t.alias)}", "line", f"{main_title} by month",
            f"SELECT strftime(date_trunc('month', {quote_ident(t.alias)}), '%Y-%m') AS label, SUM({main_expr}) AS value FROM {v} "
            f"WHERE {quote_ident(t.alias)} IS NOT NULL GROUP BY 1 ORDER BY 1",
            f"SUM({main_title.lower()}) GROUP BY month({t.col})", (f"{t.table}.{t.col}", *main_sources), ("growth",), main_unit))
    return out, MainInfo(main_expr, main_title, main_unit, dims[0].alias if dims else None, times[0].alias if times else None)


def driver_sql(view: str, main_expr_sql: str, dim_alias: str, time_alias: str) -> str:
    """Last month versus the month before, per segment, for the change-driver analysis."""
    v, d, t = quote_ident(view), quote_ident(dim_alias), quote_ident(time_alias)
    return (f"WITH m AS (SELECT date_trunc('month', {t}) AS mo, CAST({d} AS VARCHAR) AS seg, SUM({main_expr_sql}) AS val "
            f"FROM {v} WHERE {t} IS NOT NULL AND {d} IS NOT NULL GROUP BY 1, 2), "
            f"last2 AS (SELECT DISTINCT mo FROM m ORDER BY mo DESC LIMIT 2) "
            f"SELECT seg, COALESCE(SUM(CASE WHEN mo = (SELECT MIN(mo) FROM last2) THEN val END), 0) AS previous, "
            f"COALESCE(SUM(CASE WHEN mo = (SELECT MAX(mo) FROM last2) THEN val END), 0) AS current "
            f"FROM m WHERE mo IN (SELECT mo FROM last2) GROUP BY seg")


def rank_candidates(cands: list[KpiCandidate], persona_weights: dict[str, float], goal_terms: set[str]) -> list[KpiCandidate]:
    def score(c: KpiCandidate) -> tuple[float, str]:
        s = sum(persona_weights.get(t, 0.0) for t in c.tags)
        words = set(tokens(c.title)) | {w for src in c.sources for w in tokens(src)}
        s += 1.5 * len(words & goal_terms)
        return (-s, c.id)
    return sorted(cands, key=score)
