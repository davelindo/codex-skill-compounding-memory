#!/usr/bin/env python3
"""Secret-lint Codex compounding memory files.

Checks:
- Secret-like token patterns (fail closed; do not print secrets)
- Size caps for curated files
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

from .paths import resolve_codex_home
from .secrets import first_secret_match, redact_line


@dataclass(frozen=True)
class SecretIssue:
    path: Path
    line_no: int
    pattern: str
    redacted: str


def _iter_md_files(codex_home: Path) -> list[Path]:
    files: list[Path] = []
    memory_md = codex_home / "memory.md"
    if memory_md.exists():
        files.append(memory_md)

    memories_dir = codex_home / "memories"
    if memories_dir.exists():
        files.extend(sorted(memories_dir.rglob("*.md")))

    return files


def _count_lines(path: Path) -> int:
    try:
        return sum(1 for _ in path.open("r", encoding="utf-8", errors="replace"))
    except FileNotFoundError:
        return 0


def lint(codex_home: Path) -> tuple[list[SecretIssue], list[str]]:
    files = _iter_md_files(codex_home)
    secret_issues: list[SecretIssue] = []

    for path in files:
        try:
            with path.open("r", encoding="utf-8", errors="replace") as f:
                for i, line in enumerate(f, start=1):
                    m = first_secret_match(line)
                    if not m:
                        continue
                    secret_issues.append(
                        SecretIssue(
                            path=path,
                            line_no=i,
                            pattern=m.name,
                            redacted=redact_line(line, m.span),
                        )
                    )
        except FileNotFoundError:
            continue

    cap_issues: list[str] = []
    memory_md = codex_home / "memory.md"
    if memory_md.exists():
        lines = _count_lines(memory_md)
        if lines > 150:
            cap_issues.append(f"{memory_md} exceeds 150 lines ({lines})")

    memories_dir = codex_home / "memories"
    if memories_dir.exists():
        for md in sorted(memories_dir.glob("*.md")):
            lines = _count_lines(md)
            if lines > 300:
                cap_issues.append(f"{md} exceeds 300 lines ({lines})")

    return secret_issues, cap_issues


def _report(secret_issues: list[SecretIssue], cap_issues: list[str]) -> int:
    if not secret_issues and not cap_issues:
        print("OK")
        return 0

    print("FAIL", file=sys.stderr)
    if cap_issues:
        print("Size cap violations:", file=sys.stderr)
        for msg in cap_issues:
            print(f"- {msg}", file=sys.stderr)

    if secret_issues:
        print("Secret-like patterns detected:", file=sys.stderr)
        for issue in secret_issues:
            print(
                f"- {issue.path}:{issue.line_no}: {issue.pattern}: {issue.redacted}",
                file=sys.stderr,
            )

    return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Secret-lint Codex compounding memory files.")
    parser.add_argument(
        "--codex-home",
        default="",
        help="Override CODEX_HOME (defaults to ~/.codex).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    codex_home = resolve_codex_home(args.codex_home or None)
    secret_issues, cap_issues = lint(codex_home)
    return _report(secret_issues, cap_issues)


if __name__ == "__main__":
    raise SystemExit(main())
