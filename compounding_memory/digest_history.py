#!/usr/bin/env python3
"""Create a sanitized, aggregate digest from CODEX_HOME/history.jsonl.

Goals:
- Never copy raw logs verbatim into durable memory.
- Provide a compact summary to inform manual curation/promotion.
- Track progress in CODEX_HOME/memories/_state.json for incremental runs.
"""

from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import re
import sys
from pathlib import Path

from .paths import resolve_codex_home


def _iso(ts_seconds: int) -> str:
    return dt.datetime.fromtimestamp(ts_seconds, tz=dt.timezone.utc).isoformat(timespec="seconds")


def _read_state(state_path: Path) -> dict:
    try:
        with state_path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {"version": 1, "last_history_ts": 0, "last_digest_at": None, "digests": []}


def _write_state(state_path: Path, state: dict) -> None:
    state_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = state_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(state_path)


def _compile_themes() -> dict[str, list[re.Pattern[str]]]:
    themes: dict[str, list[str]] = {
        "git/github": [
            r"\bgit\b",
            r"\bgithub\b",
            r"\bactions\b",
            r"\bpull request\b",
            r"\bmerge\b",
        ],
        "llm/rag": [
            r"\brag\b",
            r"\bretriev",
            r"\bembedding",
            r"\bsentence(transformers)?\b",
            r"\bbm25\b",
            r"\brrf\b",
            r"\brerank",
            r"\bqagen\b",
            r"\bmrr\b",
            r"\brecall@\b",
            r"\bopenai\b",
            r"\bresponses\.create\b",
        ],
        "python": [
            r"\bpython\b",
            r"\bpytest\b",
            r"\bpip\b",
            r"\bvenv\b",
            r"\bpoetry\b",
            r"\buv\b",
            r"\bfastapi\b",
            r"\btyper\b",
            r"\bhttpx\b",
            r"\btorch\b",
        ],
        "docker/containers": [
            r"\bdocker\b",
            r"\bdocker compose\b",
            r"\bkubernetes\b",
            r"\bkubectl\b",
            r"\bhelm\b",
        ],
        "swift/swiftui": [
            r"\bswiftui\b",
            r"\bswift\b",
            r"\bxcode(build)?\b",
            r"\bspm\b",
            r"\bcocoapods\b",
        ],
        "cloud/infra": [
            r"\bgcloud\b",
            r"\bterraform\b",
            r"\baws\b",
            r"\bazure\b",
        ],
        "docs/contracts": [
            r"\bnda\b",
            r"\bmsa\b",
            r"\bsow\b",
            r"\bcontract\b",
            r"\bdocx\b",
        ],
    }
    return {k: [re.compile(p, re.I) for p in pats] for k, pats in themes.items()}


def _top(counter: collections.Counter[str], n: int) -> list[tuple[str, int]]:
    # Tie-break by key for deterministic output.
    return sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))[:n]


def _safe_markdown_table(rows: list[tuple[str, int]], header_left: str, header_right: str) -> str:
    out = [f"| {header_left} | {header_right} |", "|---|---:|"]
    for k, v in rows:
        out.append(f"| `{k}` | {v} |")
    return "\n".join(out) + "\n"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Create a sanitized digest from Codex history.jsonl.")
    parser.add_argument("--codex-home", default="", help="Override CODEX_HOME.")
    parser.add_argument(
        "--history",
        default="",
        help="Path to history.jsonl (default: CODEX_HOME/history.jsonl).",
    )
    parser.add_argument(
        "--state",
        default="",
        help="Path to _state.json (default: CODEX_HOME/memories/_state.json).",
    )
    parser.add_argument(
        "--out-dir",
        default="",
        help="Output directory (default: CODEX_HOME/memories/_ingest).",
    )
    parser.add_argument(
        "--since-ts",
        type=int,
        default=-1,
        help="Only process lines with ts > since-ts (default: last_history_ts from state).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    codex_home = resolve_codex_home(args.codex_home or None)
    history_path = (
        Path(args.history).expanduser().resolve()
        if args.history
        else (codex_home / "history.jsonl")
    )
    state_path = (
        Path(args.state).expanduser().resolve() if args.state else (codex_home / "memories" / "_state.json")
    )
    out_dir = (
        Path(args.out_dir).expanduser().resolve()
        if args.out_dir
        else (codex_home / "memories" / "_ingest")
    )

    state = _read_state(state_path)
    last_ts = int(state.get("last_history_ts") or 0)
    since_ts = args.since_ts if args.since_ts >= 0 else last_ts

    themes = _compile_themes()
    theme_counts: collections.Counter[str] = collections.Counter()
    error_counts: collections.Counter[str] = collections.Counter()
    keyword_counts: collections.Counter[str] = collections.Counter()
    missing_modules: collections.Counter[str] = collections.Counter()

    error_token_re = re.compile(
        r"\b("
        r"Traceback|TypeError|ValueError|KeyError|ImportError|ModuleNotFoundError|"
        r"Permission denied|Operation not permitted|pytest|xcodebuild|docker compose"
        r")\b"
    )
    missing_mod_re = re.compile(r"ModuleNotFoundError: No module named '([^']+)'")
    keywords = [
        "pytest",
        "ruff",
        "mypy",
        "pydantic",
        "fastapi",
        "typer",
        "httpx",
        "torch",
        "transformers",
        "sentence-transformers",
        "openai",
        "responses",
        "jsonl",
        "sqlite",
        "postgres",
        "docker",
        "docker compose",
        "kubectl",
        "gcloud",
        "terraform",
        "xcodebuild",
        "swiftui",
        "swift",
    ]
    keyword_res = {k: re.compile(re.escape(k), re.I) for k in keywords}

    processed = 0
    min_ts: int | None = None
    max_ts: int | None = None

    if not history_path.exists():
        print(f"history.jsonl not found: {history_path}", file=sys.stderr)
        return 2

    with history_path.open("r", encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                obj = json.loads(line)
            except Exception:
                continue
            ts = obj.get("ts")
            text = obj.get("text", "")
            if not isinstance(ts, int):
                continue
            if ts <= since_ts:
                continue

            processed += 1
            min_ts = ts if min_ts is None else min(min_ts, ts)
            max_ts = ts if max_ts is None else max(max_ts, ts)

            if isinstance(text, str):
                for theme, pats in themes.items():
                    if any(p.search(text) for p in pats):
                        theme_counts[theme] += 1

                for m in error_token_re.finditer(text):
                    error_counts[m.group(1)] += 1

                for mm in missing_mod_re.finditer(text):
                    name = mm.group(1)
                    if 1 <= len(name) <= 100:
                        missing_modules[name] += 1

                for k, pat in keyword_res.items():
                    if pat.search(text):
                        keyword_counts[k] += 1

    now_utc = dt.datetime.now(tz=dt.timezone.utc)
    out_dir.mkdir(parents=True, exist_ok=True)
    digest_path = out_dir / f"history-digest-{now_utc.strftime('%Y%m%d-%H%M%SZ')}.md"

    if processed == 0:
        digest = (
            "# Codex History Digest\n\n"
            f"Created: `{now_utc.isoformat(timespec='seconds')}`\n\n"
            f"No new history lines found (since ts `{since_ts}` / "
            f"`{_iso(since_ts) if since_ts else 'epoch'}`).\n"
        )
    else:
        digest_lines: list[str] = []
        digest_lines.append("# Codex History Digest\n")
        digest_lines.append(f"Created: `{now_utc.isoformat(timespec='seconds')}`\n")
        digest_lines.append(f"Processed lines: **{processed}**\n")
        if min_ts is not None and max_ts is not None:
            digest_lines.append(f"Range: `{min_ts}` ({_iso(min_ts)}) -> `{max_ts}` ({_iso(max_ts)})\n")
        digest_lines.append(f"Since ts: `{since_ts}`\n")
        digest_lines.append("\n## Theme density (line matches; non-exclusive)\n\n")
        digest_lines.append(_safe_markdown_table(_top(theme_counts, 12), "Theme", "Lines"))

        digest_lines.append("\n## Error-ish tokens (line matches)\n\n")
        digest_lines.append(_safe_markdown_table(_top(error_counts, 15), "Token", "Lines"))

        if missing_modules:
            digest_lines.append("\n## Top missing modules\n\n")
            digest_lines.append(_safe_markdown_table(_top(missing_modules, 20), "Module", "Count"))

        digest_lines.append("\n## Keyword signals\n\n")
        digest_lines.append(_safe_markdown_table(_top(keyword_counts, 25), "Keyword", "Lines"))

        digest_lines.append(
            "\n## Notes\n\n"
            "- This digest is intentionally aggregate-only (no raw logs) to reduce secret leakage risk.\n"
            "- Use it to decide what to promote into CODEX_HOME/memory.md and themed files under "
            "CODEX_HOME/memories/.\n"
        )

        digest = "".join(digest_lines)

    digest_path.write_text(digest, encoding="utf-8")

    # Update state (incremental progress marker)
    state["version"] = 1
    state["last_digest_at"] = now_utc.isoformat(timespec="seconds")
    state.setdefault("digests", [])
    state["digests"] = list(state["digests"])[-50:]  # keep bounded

    digest_meta = {
        "created_at": now_utc.isoformat(timespec="seconds"),
        "path": str(digest_path),
        "since_ts": since_ts,
        "processed_lines": processed,
        "range_min_ts": min_ts,
        "range_max_ts": max_ts,
    }
    state["digests"].append(digest_meta)

    if max_ts is not None:
        state["last_history_ts"] = max_ts

    _write_state(state_path, state)

    print(str(digest_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
