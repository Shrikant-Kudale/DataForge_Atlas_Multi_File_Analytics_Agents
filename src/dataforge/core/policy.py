"""Privacy policy: PII detection and masking. Applied before anything is shown, logged or sent to an LLM."""
from __future__ import annotations

import re

from .textutil import tokens

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE = re.compile(r"(?<!\w)(?:\+?\d{1,3}[\s-]?)?(?:\(?\d{3,5}\)?[\s-]?)\d{3,4}[\s-]?\d{3,4}(?!\w)")
_LONG_DIGITS = re.compile(r"\b\d{12,19}\b")
_PII_NAME_TOKENS = frozenset({"email", "mail", "phone", "mobile", "ssn", "aadhaar", "aadhar", "pan", "passport",
                              "card", "iban", "dob", "birth", "password", "secret", "token"})


def mask_value(value: str) -> str:
    """Keep the shape, hide the content: 'ann@x.com' -> 'a**@x.com'."""
    s = str(value)
    if "@" in s:
        local, _, domain = s.partition("@")
        return (local[:1] + "*" * max(len(local) - 1, 1)) + "@" + domain
    return s[:1] + "*" * max(len(s) - 1, 1) if len(s) > 1 else "*"


def redact_text(text: str) -> str:
    text = _EMAIL.sub("[email]", text)
    text = _LONG_DIGITS.sub("[number]", text)
    return _PHONE.sub(lambda m: "[phone]" if len(re.sub(r"\D", "", m.group())) >= 8 else m.group(), text)


def looks_like_pii(value: str) -> bool:
    return bool(_EMAIL.search(value) or _LONG_DIGITS.search(value))


def is_pii_column(name: str, samples: list[str]) -> bool:
    """A column is PII if its name says so or at least half of its sampled values look like PII."""
    if set(tokens(name)) & _PII_NAME_TOKENS:
        return True
    return bool(samples) and sum(looks_like_pii(s) for s in samples) * 2 >= len(samples)
