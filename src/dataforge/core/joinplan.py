"""Join validation (fan-out, orphans) and planning of the unified analysis view."""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field

from .relationships import Link, normalize_key
from .thresholds import Thresholds


@dataclass(frozen=True)
class JoinCheck:
    n_child: int
    n_matched: int
    orphan_rate: float
    fanout_ratio: float
    ok: bool
    fanout_ok: bool
    orphan_ok: bool
    reasons: tuple[str, ...] = ()


def check_join(child_values: list, parent_values: list, th: Thresholds) -> JoinCheck:
    """Layer 1 checks the inputs are usable; layer 2 checks the join is safe. Fails closed."""
    ck = [normalize_key(v) for v in child_values]
    pk = [normalize_key(v) for v in parent_values]
    nonnull = [k for k in ck if k is not None]
    if not nonnull:
        return JoinCheck(0, 0, 1.0, 1.0, False, True, False, ("child key column has no values",))
    mult = Counter(k for k in pk if k is not None)
    matched = sum(1 for k in nonnull if k in mult)
    orphan = 1.0 - matched / len(nonnull)
    out_rows = sum(max(1, mult.get(k, 0)) for k in ck)  # LEFT JOIN: unmatched rows survive once
    fanout = out_rows / len(ck)
    if not (math.isfinite(orphan) and math.isfinite(fanout)):
        return JoinCheck(len(nonnull), matched, 1.0, float("inf"), False, False, False, ("non-finite join statistics",))
    fan_ok, orph_ok = fanout <= th.max_fanout, orphan <= th.max_orphan
    reasons = []
    if not fan_ok:
        reasons.append(f"fan-out {fanout:.2f} exceeds {th.max_fanout:.2f}")
    if not orph_ok:
        reasons.append(f"orphan rate {orphan:.1%} exceeds {th.max_orphan:.0%}")
    return JoinCheck(len(nonnull), matched, orphan, fanout, fan_ok and orph_ok, fan_ok, orph_ok, tuple(reasons))


@dataclass(frozen=True)
class JoinStep:
    child_table: str
    child_col: str
    parent_table: str
    parent_col: str


@dataclass
class UnifiedPlan:
    root: str
    steps: list[JoinStep] = field(default_factory=list)
    unreached: list[str] = field(default_factory=list)

    def key_columns(self) -> dict[str, set[str]]:
        keys: dict[str, set[str]] = {}
        for s in self.steps:
            keys.setdefault(s.child_table, set()).add(s.child_col)
            keys.setdefault(s.parent_table, set()).add(s.parent_col)
        return keys


def plan_unified(table_rows: dict[str, int], accepted: list[Link]) -> UnifiedPlan | None:
    """Pick the finest-grain table as root and join many-to-one chains outward from it."""
    if not table_rows:
        return None
    parents = {l.parent_table for l in accepted}
    out_count: Counter[str] = Counter(l.child_table for l in accepted)
    roots = [t for t in table_rows if t not in parents and out_count[t] > 0]
    if not roots:
        roots = list(table_rows)
    root = sorted(roots, key=lambda t: (-out_count[t], -table_rows[t], t))[0]
    plan, reached, frontier = UnifiedPlan(root), {root}, [root]
    ordered = sorted(accepted, key=lambda l: (-l.score, l.id))
    while frontier:
        cur = frontier.pop(0)
        for l in ordered:
            if l.child_table == cur and l.parent_table not in reached:
                plan.steps.append(JoinStep(l.child_table, l.child_col, l.parent_table, l.parent_col))
                reached.add(l.parent_table)
                frontier.append(l.parent_table)
    plan.unreached = sorted(t for t in table_rows if t not in reached)
    return plan


def quote_ident(name: str) -> str:
    return '"' + str(name).replace('"', '""') + '"'


def key_col(col: str) -> str:
    return f"{col}__k"


def unified_sql(plan: UnifiedPlan, columns_by_table: dict[str, list[str]]) -> tuple[str, list[tuple[str, str, str]]]:
    """SQL for the unified view plus the (alias, table, column) triples it exposes."""
    reached = [plan.root] + [s.parent_table for s in plan.steps]
    select, exposed = [], []
    for t in reached:
        for c in columns_by_table[t]:
            alias = f"{t}__{c}"
            select.append(f"{quote_ident(t)}.{quote_ident(c)} AS {quote_ident(alias)}")
            exposed.append((alias, t, c))
    sql = f"SELECT {', '.join(select)} FROM {quote_ident(plan.root)}"
    for s in plan.steps:
        sql += (f" LEFT JOIN {quote_ident(s.parent_table)} ON {quote_ident(s.child_table)}.{quote_ident(key_col(s.child_col))}"
                f" = {quote_ident(s.parent_table)}.{quote_ident(key_col(s.parent_col))}")
    return sql, exposed
