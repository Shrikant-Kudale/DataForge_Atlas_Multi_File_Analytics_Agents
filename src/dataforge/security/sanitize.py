"""Filename, upload and prompt-input sanitisation."""
from __future__ import annotations

import re

ALLOWED_EXTENSIONS = frozenset({"csv", "tsv", "json", "ndjson", "jsonl", "xml", "txt", "log", "md"})
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


class UploadRejected(ValueError):
    """Raised for an upload that must not be processed; the message is safe to return to the client."""


def safe_filename(name: str) -> str:
    base = (name or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")
    if not base or "." not in base:
        raise UploadRejected("file name must have a name and an extension")
    ext = base.rsplit(".", 1)[-1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise UploadRejected(f"file type '.{ext}' is not supported")
    return base[:80]


class PayloadTooLarge(ValueError):
    """Maps to HTTP 413; the message is safe to show."""


def split_gz(name: str) -> tuple[str, bool]:
    """'orders.csv.gz' -> ('orders.csv', True)."""
    return (name[:-3], True) if (name or "").lower().endswith(".gz") else (name, False)


def gunzip_capped(data: bytes, max_bytes: int) -> bytes:
    """Decompress a gzip body, refusing to expand beyond max_bytes (zip-bomb guard)."""
    import zlib

    d = zlib.decompressobj(16 + zlib.MAX_WBITS)
    try:
        out = d.decompress(data, max_bytes + 1)
    except zlib.error as exc:
        raise UploadRejected("a compressed file could not be read (is it valid gzip?)") from exc
    if len(out) > max_bytes:
        raise PayloadTooLarge(f"a compressed file expands to more than {max_bytes // (1024 * 1024)} MB")
    return out


def sanitize_notes(notes: object, max_items: int = 8, max_len: int = 300) -> list[str]:
    """Notes written by the browser (for example 'sent the first N rows') are untrusted text."""
    if not isinstance(notes, list):
        return []
    return [sanitize_prompt_text(str(n), max_len) for n in notes[:max_items] if str(n).strip()]


def sanitize_prompt_text(text: str, max_len: int = 500) -> str:
    """Strip control characters and cap the length of user text that reaches a prompt."""
    return _CONTROL.sub(" ", text or "").strip()[:max_len]


def safe_label(text: str, max_len: int = 40) -> str:
    """Column and table names come from untrusted files; keep only harmless characters in prompts."""
    return re.sub(r"[^\w .-]", "", str(text))[:max_len]
