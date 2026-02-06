from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class SecretMatch:
    name: str
    span: tuple[int, int]


_SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("github_token", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{10,}\b")),
    ("github_token_legacy", re.compile(r"\bghp_[A-Za-z0-9]{10,}\b")),
    ("openai_like_key", re.compile(r"\bsk-[A-Za-z0-9]{16,}\b")),
    ("auth_header", re.compile(r"(?i)\bauthorization\s*:\s*(bearer|basic)\s+\S+")),
    ("pem_private_key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("aws_access_key_id", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("slack_token", re.compile(r"\bxox[baprs]-[0-9A-Za-z-]{10,}\b")),
]


def contains_secret(text: str) -> tuple[bool, str]:
    for name, pat in _SECRET_PATTERNS:
        if pat.search(text):
            return True, name
    return False, ""


def first_secret_match(line: str) -> SecretMatch | None:
    for name, pat in _SECRET_PATTERNS:
        m = pat.search(line)
        if m:
            return SecretMatch(name=name, span=m.span())
    return None


def redact_line(line: str, match_span: tuple[int, int]) -> str:
    start, end = match_span
    redacted = line[:start] + "<REDACTED>" + line[end:]
    redacted = redacted.replace("\t", " ")
    if len(redacted) > 220:
        redacted = redacted[:217] + "..."
    return redacted.rstrip("\n")
