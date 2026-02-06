#!/usr/bin/env python3
"""Append a journal stripe entry for a non-trivial run.

This is intentionally simple and deterministic so it can be invoked from Codex
or a terminal without loading extra context.
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

from . import lint_memories
from .paths import resolve_codex_home
from .secrets import contains_secret


def _journal_path(codex_home: Path, day: dt.date) -> Path:
    return codex_home / "memories" / "journal" / f"{day.isoformat()}.md"


def append_stripe(
    *,
    codex_home: Path,
    context: str,
    hard_part: str,
    what_worked: str,
    lesson: str,
    tags: str,
    now: dt.datetime | None = None,
) -> Path:
    now_local = now or dt.datetime.now().astimezone()
    today = now_local.date()

    journal_file = _journal_path(codex_home, today)
    journal_file.parent.mkdir(parents=True, exist_ok=True)

    if not journal_file.exists() or journal_file.stat().st_size == 0:
        header = f"# Journal Stripes ({today.isoformat()})\n\n"
        journal_file.write_text(header, encoding="utf-8")

    tags_norm = ",".join([t.strip() for t in (tags or "").split(",") if t.strip()])

    entry = (
        "## Stripe\n\n"
        f"Time: {now_local.isoformat(timespec='seconds')}\n"
        f"Context: {context.strip()}\n"
        f"Hard part: {hard_part.strip()}\n"
        f"What worked: {what_worked.strip()}\n"
        f"Lesson: {lesson.strip()}\n"
        f"Tags: {tags_norm}\n"
        "\n"
    )

    with journal_file.open("a", encoding="utf-8") as f:
        f.write(entry)

    return journal_file


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Append a journal stripe entry.")
    parser.add_argument("--context", required=True, help="Short context for the run.")
    parser.add_argument("--hard-part", required=True, help="What was hard / non-obvious?")
    parser.add_argument("--what-worked", required=True, help="What fixed it / worked reliably?")
    parser.add_argument("--lesson", required=True, help="General lesson learned (durable, cross-project).")
    parser.add_argument(
        "--tags",
        default="",
        help="Comma-separated tags (e.g., python,rag,swift).",
    )
    parser.add_argument(
        "--codex-home",
        default="",
        help="Override CODEX_HOME (defaults to ~/.codex).",
    )
    parser.add_argument(
        "--no-lint",
        action="store_true",
        help="Skip running lint after writing (not recommended).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    # Fail closed on secret-like content.
    for field_name, val in [
        ("context", args.context),
        ("hard_part", args.hard_part),
        ("what_worked", args.what_worked),
        ("lesson", args.lesson),
        ("tags", args.tags),
    ]:
        if not isinstance(val, str):
            continue
        has_secret, which = contains_secret(val)
        if has_secret:
            print(
                f"Refusing to write stripe: detected possible secret ({which}) in {field_name}.",
                file=sys.stderr,
            )
            return 2

    codex_home = resolve_codex_home(args.codex_home or None)

    journal_file = append_stripe(
        codex_home=codex_home,
        context=args.context,
        hard_part=args.hard_part,
        what_worked=args.what_worked,
        lesson=args.lesson,
        tags=args.tags,
    )

    if not args.no_lint:
        rc = lint_memories.main(["--codex-home", str(codex_home)])
        if rc != 0:
            print(
                "Wrote stripe but lint failed. Remove/redact secret-like content and re-run lint.",
                file=sys.stderr,
            )
            return rc

    print(str(journal_file))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
