from __future__ import annotations

import re

from .secrets import first_secret_match

_RE_URL = re.compile(r"\bhttps?://[^\s<>'\"]+", re.IGNORECASE)
_RE_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")

# Paths (coarse; we prefer over-matching to avoid leaking full paths)
_RE_WIN_PATH = re.compile(r"\b[A-Za-z]:\\[^\s\"'`]+")
_RE_UNIX_PATH = re.compile(r"(?<!\w)(?:~?/|/)[^\s\"'`]+")
_RE_REL_PATH = re.compile(r"\b[\w.-]+/(?:[\w.-]+/)*[\w.-]+\b")

_RE_UUID = re.compile(
    r"\b[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}\b",
    re.IGNORECASE,
)
_RE_LONG_HEX = re.compile(r"\b[0-9a-f]{32,}\b", re.IGNORECASE)
_RE_B64ISH = re.compile(r"\b[A-Za-z0-9+/]{40,}={0,2}\b")
_RE_LONG_NUM = re.compile(r"\b\d{6,}\b")

# Any long-ish identifier-like token. This is intentionally conservative.
_RE_LONG_IDENT = re.compile(r"\b[A-Za-z0-9_-]{40,}\b")


def _redact_known_secrets(text: str) -> str:
    # Replace any known secret patterns with <REDACTED>.
    # Loop until no further matches.
    out = text
    while True:
        m = first_secret_match(out)
        if not m:
            return out
        start, end = m.span
        out = out[:start] + "<REDACTED>" + out[end:]


def sanitize_for_embedding(text: str, *, max_len: int = 4000) -> str:
    """Redact sensitive substrings for embedding input.

    This function is best-effort: it aims to reduce accidental retention of
    secrets/identifiers while preserving enough semantics for clustering.
    """

    if not text:
        return ""

    out = text
    out = _redact_known_secrets(out)
    out = _RE_URL.sub("<URL>", out)
    out = _RE_EMAIL.sub("<EMAIL>", out)
    out = _RE_WIN_PATH.sub("<PATH>", out)
    out = _RE_UNIX_PATH.sub("<PATH>", out)
    out = _RE_REL_PATH.sub("<PATH>", out)
    out = _RE_UUID.sub("<ID>", out)
    out = _RE_LONG_HEX.sub("<ID>", out)
    out = _RE_B64ISH.sub("<ID>", out)
    out = _RE_LONG_NUM.sub("<NUM>", out)
    out = _RE_LONG_IDENT.sub("<ID>", out)

    # Normalize whitespace to keep embeddings stable.
    out = out.replace("\t", " ")
    out = re.sub(r"[ \f\r\v]+", " ", out)
    out = re.sub(r"\n{3,}", "\n\n", out)
    out = out.strip()

    if len(out) > max_len:
        out = out[: max_len - 3].rstrip() + "..."
    return out
