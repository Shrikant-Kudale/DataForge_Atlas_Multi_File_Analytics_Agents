"""Small, pure text helpers shared by profiling, relationship scoring and KPI naming."""
from __future__ import annotations

import re

ID_TOKENS = frozenset({"id", "ref", "key", "uuid", "guid", "sku", "code", "no", "num", "number", "rid"})
_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")


def tokens(name: str) -> list[str]:
    """'CustomerRef' -> ['customer', 'ref']; 'cust_id' -> ['cust', 'id']."""
    spaced = _CAMEL.sub(" ", str(name))
    return [t for t in re.split(r"[^A-Za-z0-9]+", spaced.lower()) if t]


def singular(word: str) -> str:
    if len(word) > 3 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("ses"):
        return word[:-2]
    if len(word) > 2 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def canonical_tokens(name: str) -> frozenset[str]:
    """Tokens with every id-like synonym collapsed to 'id' and plurals reduced."""
    return frozenset("id" if t in ID_TOKENS and t != "sku" else singular(t) for t in tokens(name))


def trigrams(s: str) -> set[str]:
    s = re.sub(r"[^a-z0-9]", "", s.lower())
    return {s[i:i + 3] for i in range(max(len(s) - 2, 0))} if len(s) >= 3 else ({s} if s else set())


def dice(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return 2.0 * len(a & b) / (len(a) + len(b))


def humanize(name: str) -> str:
    """'orders__order_date' -> 'Order date'."""
    base = name.split("__")[-1]
    words = [w for w in tokens(base)]
    text = " ".join(words) if words else base
    return text[:1].upper() + text[1:]
