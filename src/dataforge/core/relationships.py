"""Cross-file relationship discovery. Deterministic scoring; the LLM never decides a link."""
from __future__ import annotations

import math
import re
import zlib
from collections import Counter
from dataclasses import dataclass
from typing import Any

from .ingest import StructuralLink, Table
from .profiling import TableProfile
from .textutil import canonical_tokens, dice, singular, tokens, trigrams
from .thresholds import Thresholds

_ZERO_RUN = re.compile(r"(?<!\d)0+(?=\d)")
_KEY_DTYPES = ("int", "string")
STRUCTURAL_COLS = frozenset({"_rid", "_parent_rid", "line_no"})  # linked by construction, never scored


def normalize_key(v: Any) -> str | None:
    """The single definition of 'same key' used by scoring, validation and the SQL join columns."""
    if v is None:
        return None
    s = str(v).strip().lower()
    if not s:
        return None
    return _ZERO_RUN.sub("", s)


@dataclass(frozen=True)
class KeyIndex:
    table: str
    col: str
    dtype: str
    n_nonnull: int
    n_distinct: int
    unique_ratio: float
    counts: Counter


@dataclass(frozen=True)
class Link:
    id: str
    child_table: str
    child_col: str
    parent_table: str
    parent_col: str
    name: float
    containment: float
    overlap: float
    card: float
    type_compat: float
    score: float
    band: str            # accept | review | reject
    origin: str          # scored | structural
    ambiguous: bool = False
    reason: str = ""

    def features(self) -> dict[str, float]:
        return {"name": self.name, "overlap": self.overlap, "card": self.card, "type": self.type_compat,
                "containment": self.containment}


def link_id(ct: str, cc: str, pt: str, pc: str) -> str:
    return f"{ct}.{cc}->{pt}.{pc}"


def build_key_index(table: Table, col: str, dtype: str) -> KeyIndex:
    keys = [normalize_key(r.get(col)) for r in table.rows]
    keys = [k for k in keys if k is not None]
    distinct = set(keys)
    return KeyIndex(table.name, col, dtype, len(keys), len(distinct), len(distinct) / len(keys) if keys else 0.0,
                    Counter(keys))


def _tok_match(a: str, b: str) -> bool:
    return a == b or (min(len(a), len(b)) >= 3 and (a.startswith(b) or b.startswith(a)))


def name_similarity(child_col: str, parent_table: str, parent_col: str) -> float:
    ct = canonical_tokens(child_col)
    if ct <= {"id"}:
        return 0.0  # a bare 'id' column names nothing, so it is no evidence of what it references
    pt = canonical_tokens(parent_col)
    table_tokens = frozenset(singular(t) for t in tokens(parent_table))
    parent_full = (pt | table_tokens) if (pt - {"id"}) == frozenset() else pt
    matched = sum(1 for a in ct if any(_tok_match(a, b) for b in parent_full))  # 'cust' matches 'customer'
    denom = len(ct) + len(parent_full) - matched
    jac = matched / denom if denom else 0.0
    # a bare 'id' on the child side that names nothing carries no information
    tri = dice(trigrams("".join(sorted(ct))), trigrams("".join(sorted(parent_full))))
    return max(jac, tri)


def _containment(child: KeyIndex, parent: KeyIndex, cap: int) -> float:
    """Share of child ROWS whose key exists in the parent (so it equals 1 - orphan rate)."""
    items = child.counts.items()
    if child.n_distinct > cap:  # deterministic hash sampling of distinct keys; membership in the parent stays exact
        step = math.ceil(child.n_distinct / cap)
        items = [(v, n) for v, n in items if zlib.crc32(v.encode()) % step == 0]
    total = sum(n for _, n in items)
    if total == 0:
        return 0.0
    return sum(n for v, n in items if v in parent.counts) / total


def _type_compat(a: str, b: str) -> float:
    if a == b:
        return 1.0
    return 0.6 if {a, b} == {"int", "string"} else 0.0


def band_for(score: float, card: float, name: float, th: Thresholds) -> str:
    """accept | review | reject. Unique-to-unique ids overlap by chance, so they also need name evidence to be auto-accepted."""
    band = "accept" if score >= th.accept else "review" if score >= th.review else "reject"
    if band == "accept" and card < 1.0 and name < th.one_to_one_min_name:
        band = "review"
    return band


def score_pair(child: KeyIndex, parent: KeyIndex, parent_table: str, th: Thresholds,
               weights: dict[str, float] | None = None, use_evidence: bool = True) -> tuple[Link | None, dict[str, float]]:
    """Score one (child column -> parent key) candidate. Returns (link or None, raw features)."""
    tc = _type_compat(child.dtype, parent.dtype)
    if tc == 0.0 or child.n_distinct == 0:
        return None, {}
    containment = _containment(child, parent, th.sample_distinct_cap)
    evidence = min(1.0, child.n_distinct / th.min_child_distinct) if use_evidence else 1.0
    overlap = containment * evidence
    card = 1.0 if child.unique_ratio < th.unique_key_ratio else 0.6
    name = name_similarity(child.col, parent_table, parent.col)
    w = weights or {"name": th.w_name, "overlap": th.w_overlap, "card": th.w_card, "type": th.w_type}
    score = w["name"] * name + w["overlap"] * overlap + w["card"] * card + w["type"] * tc
    score = score if math.isfinite(score) else 0.0
    score = min(max(score, 0.0), 1.0)
    raw = {"name": name, "overlap": overlap, "card": card, "type": tc, "containment": containment, "evidence": evidence}
    band = band_for(score, card, name, th)
    link = Link(link_id(child.table, child.col, parent.table, parent.col), child.table, child.col, parent.table,
                parent.col, name, containment, overlap, card, tc, score, band, "scored")
    return link, raw


def candidate_pairs(tables: list[Table], profiles: dict[str, TableProfile], th: Thresholds):
    """Yield (child_index, parent_index) for every plausible pair across different tables."""
    by_name = {t.name: t for t in tables}
    idx: dict[tuple[str, str], KeyIndex] = {}
    for t in tables:
        for c, cp in profiles[t.name].columns.items():
            if c not in STRUCTURAL_COLS and cp.dtype in _KEY_DTYPES and cp.role in ("id", "dimension", "text") and cp.n_distinct >= 2:
                idx[(t.name, c)] = build_key_index(by_name[t.name], c, cp.dtype)
    parents = [k for k in idx.values() if k.unique_ratio >= th.unique_key_ratio]
    for p in parents:
        for ck in idx.values():
            if ck.table != p.table:
                yield ck, p


def discover_links(tables: list[Table], profiles: dict[str, TableProfile], th: Thresholds,
                   structural: list[StructuralLink] | None = None, weights: dict[str, float] | None = None,
                   use_evidence: bool = True) -> list[Link]:
    pair_best: dict[frozenset, Link] = {}
    for child, parent in candidate_pairs(tables, profiles, th):
        link, raw = score_pair(child, parent, parent.table, th, weights, use_evidence)
        if link is None or raw["containment"] < 0.2:
            continue
        key = frozenset({(child.table, child.col), (parent.table, parent.col)})
        cur = pair_best.get(key)  # unique-to-unique pairs appear in both directions: keep the better-supported one
        if cur is None or (link.score, -len(link.id)) > (cur.score, -len(cur.id)):
            pair_best[key] = link
    scored = list(pair_best.values())
    best: dict[tuple[str, str], list[Link]] = {}
    for lk in scored:
        best.setdefault((lk.child_table, lk.child_col), []).append(lk)
    out: list[Link] = []
    for lst in best.values():
        lst.sort(key=lambda l: (-l.score, -l.name, l.parent_table, l.parent_col))
        top = lst[0]
        amb = len(lst) > 1 and lst[1].parent_table != top.parent_table and (top.score - lst[1].score) < 0.05
        out.append(Link(**{**top.__dict__, "ambiguous": amb}))
    for s in structural or []:
        out.append(Link(link_id(s.child_table, s.child_col, s.parent_table, s.parent_col), s.child_table, s.child_col,
                        s.parent_table, s.parent_col, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, "accept", "structural", False, s.reason))
    out.sort(key=lambda l: (-l.score, l.id))
    return out
