from __future__ import annotations

import sys

from . import digest_history, lint_memories, stripe


def _print_usage(file) -> None:
    print(
        "\n".join(
            [
                "compounding-memory - Codex skill utilities",
                "",
                "Usage:",
                "  compounding-memory stripe [args...]",
                "  compounding-memory digest-history [args...]",
                "  compounding-memory lint [args...]",
                "",
                "Tip: run '<command> --help' for details.",
            ]
        ),
        file=file,
    )


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in {"-h", "--help"}:
        _print_usage(sys.stdout)
        return 0

    cmd, rest = args[0], args[1:]
    if cmd == "stripe":
        return stripe.main(rest)
    if cmd in {"digest-history", "digest_history"}:
        return digest_history.main(rest)
    if cmd == "lint":
        return lint_memories.main(rest)

    print(f"Unknown command: {cmd}", file=sys.stderr)
    _print_usage(sys.stderr)
    return 2
