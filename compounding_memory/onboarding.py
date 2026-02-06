from __future__ import annotations

import collections
import datetime as dt
from dataclasses import dataclass
from pathlib import Path

from .clustering import Cluster


@dataclass(frozen=True)
class SeedResult:
    seeded: bool
    created_files: list[Path]
    skipped_existing: list[Path]
    reason: str


_SAFE_ERROR_ALLOWLIST = {
    # Python
    "AssertionError",
    "AttributeError",
    "FileNotFoundError",
    "ImportError",
    "IndexError",
    "KeyError",
    "ModuleNotFoundError",
    "NameError",
    "OSError",
    "PermissionError",
    "RuntimeError",
    "SyntaxError",
    "TimeoutError",
    "TypeError",
    "UnicodeError",
    "ValueError",
    "ZeroDivisionError",
    # Common cross-language
    "IOException",
    "IllegalArgumentException",
    "NullPointerException",
    "NoSuchElementException",
}


_EXT_TO_STACK = {
    ".py": "Python",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".go": "Go",
    ".rs": "Rust",
    ".swift": "Swift",
    ".java": "Java",
    ".kt": "Kotlin",
    ".rb": "Ruby",
    ".php": "PHP",
    ".cs": "C#",
    ".cpp": "C++",
    ".c": "C",
    ".sql": "SQL",
    ".yml": "Config",
    ".yaml": "Config",
    ".toml": "Config",
    ".json": "Config",
    ".jsonl": "Config",
    ".sh": "Shell",
    ".bash": "Shell",
    ".zsh": "Shell",
    ".ps1": "PowerShell",
    ".md": "Docs",
}


def _utc_now() -> dt.datetime:
    return dt.datetime.now(tz=dt.timezone.utc)


def _has_nonempty_text(path: Path) -> bool:
    try:
        return bool(path.read_text(encoding="utf-8", errors="replace").strip())
    except FileNotFoundError:
        return False


def is_memory_store_empty(codex_home: Path) -> bool:
    """Return True if there is no curated memory present.

    We consider the store non-empty if either:
    - CODEX_HOME/memory.md has non-whitespace content
    - any CODEX_HOME/memories/*.md file has non-whitespace content
    """

    if _has_nonempty_text(codex_home / "memory.md"):
        return False

    memories_dir = codex_home / "memories"
    if memories_dir.exists():
        for p in sorted(memories_dir.glob("*.md")):
            if _has_nonempty_text(p):
                return False

    return True


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def _write_if_missing_or_empty(path: Path, text: str, *, created: list[Path], skipped: list[Path]) -> None:
    if _has_nonempty_text(path):
        skipped.append(path)
        return
    _atomic_write(path, text)
    created.append(path)


def _top(counter: collections.Counter[str], n: int) -> list[tuple[str, int]]:
    return sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))[:n]


def _md_table(rows: list[tuple[str, int]], header_left: str, header_right: str) -> str:
    out = [f"| {header_left} | {header_right} |", "|---|---:|"]
    for k, v in rows:
        out.append(f"| `{k}` | {int(v)} |")
    return "\n".join(out) + "\n"


def _detect_primary_stacks(
    all_exts: collections.Counter[str],
    all_tools: collections.Counter[str],
) -> list[str]:
    # Score stacks from file extensions first, then tools.
    scores: collections.Counter[str] = collections.Counter()
    for ext, c in all_exts.items():
        stack = _EXT_TO_STACK.get(ext)
        if stack:
            scores[stack] += int(c)

    # Tools give weaker hints; treat as low weight.
    tool_map = {
        "pytest": "Python",
        "ruff": "Python",
        "mypy": "Python",
        "pip": "Python",
        "poetry": "Python",
        "uv": "Python",
        "npm": "JavaScript",
        "pnpm": "JavaScript",
        "yarn": "JavaScript",
        "bun": "JavaScript",
        "docker": "Containers",
        "compose": "Containers",
        "kubectl": "Kubernetes",
        "helm": "Kubernetes",
        "terraform": "Infra",
        "gcloud": "Cloud",
        "aws": "Cloud",
        "az": "Cloud",
        "xcodebuild": "Apple",
        "swift": "Swift",
        "swiftui": "Swift",
        "git": "Git",
        "github": "Git",
    }
    for tool, c in all_tools.items():
        stack = tool_map.get(tool)
        if stack:
            scores[stack] += int(c) // 2

    return [k for k, _ in _top(scores, 4)]


def _safe_error_counts(all_errors: collections.Counter[str]) -> tuple[collections.Counter[str], int]:
    safe = collections.Counter({k: v for k, v in all_errors.items() if k in _SAFE_ERROR_ALLOWLIST})
    other = int(sum(all_errors.values()) - sum(safe.values()))
    return safe, other


def _seed_memory_md(
    *,
    now: dt.datetime,
    codex_home: Path,
    primary_stacks: list[str],
    safe_errors: collections.Counter[str],
    other_errors: int,
    top_tools: list[str],
) -> str:
    stacks_line = ", ".join(primary_stacks) if primary_stacks else "(unknown)"
    tools_line = ", ".join(top_tools) if top_tools else "(unknown)"

    top_fail = [f"{k} ({v})" for k, v in _top(safe_errors, 5)]
    if other_errors > 0:
        top_fail.append(f"other/custom ({other_errors})")
    fail_line = ", ".join(top_fail) if top_fail else "(none detected)"

    return (
        "# Compounding Memory\n\n"
        "This file is intentionally short. Keep durable, cross-project lessons only.\n\n"
        "## Seeded baseline (aggregate-only)\n\n"
        f"Seeded: `{now.isoformat(timespec='seconds')}`\n\n"
        f"Primary stacks seen: {stacks_line}\n"
        f"Common tools: {tools_line}\n"
        f"Recurring failure modes: {fail_line}\n\n"
        "## Default playbooks\n\n"
        "- Missing imports/deps: confirm interpreter + venv; use `python -m pip`; "
        "pin deps; restart tools after env changes.\n"
        "- Type/value errors: reduce to a tiny repro; add a regression test; "
        "tighten boundaries and input validation.\n"
        "- File/permission errors: check working directory, paths, container mounts, and OS permissions; "
        "avoid `sudo` unless necessary.\n\n"
        "## Next habits\n\n"
        "- Write a stripe after any non-trivial fix (`scripts/stripe.py`).\n"
        "- Promote only general lessons to `memories/*.md`; keep this file under ~150 lines.\n"
    )


def _seed_failure_modes_md(
    *,
    now: dt.datetime,
    safe_errors: collections.Counter[str],
    other_errors: int,
) -> str:
    rows = _top(safe_errors, 15)
    if other_errors > 0:
        rows.append(("other/custom", other_errors))

    table = _md_table(rows, "Error", "Count") if rows else "(No error signals detected.)\n"

    return (
        "# Failure Modes\n\n"
        "Seeded from Codex history signals (aggregate-only; no raw logs).\n\n"
        f"Seeded: `{now.isoformat(timespec='seconds')}`\n\n"
        "## Most common error classes\n\n"
        f"{table}\n"
        "## Default response checklists\n\n"
        "### ModuleNotFoundError / ImportError\n\n"
        "- Confirm which interpreter is running (`which python`, `python -V`).\n"
        "- Ensure the right environment is active; prefer `python -m pip install ...`.\n"
        "- If tooling caches imports (editors, daemons), restart it after env changes.\n\n"
        "### TypeError / ValueError\n\n"
        "- Make the failing input concrete; shrink to a minimal reproduction.\n"
        "- Validate boundary types early; add a regression test.\n"
        "- Prefer explicit conversions over implicit coercion.\n\n"
        "### PermissionError / FileNotFoundError\n\n"
        "- Check working directory and paths; print or log computed paths.\n"
        "- Verify filesystem permissions and container volume mounts.\n"
        "- Avoid fixing by broadening permissions; make the path/ownership correct.\n\n"
        "### AssertionError / Test failures\n\n"
        "- Re-run the single failing test; isolate flakiness vs determinism.\n"
        "- Add a regression case for the bug you fixed.\n"
        "- Run the full suite before promoting a lesson.\n"
    )


def _seed_tooling_md(
    *,
    now: dt.datetime,
    all_tools: collections.Counter[str],
    all_exts: collections.Counter[str],
) -> str:
    tool_rows = _top(all_tools, 25)
    tool_table = _md_table(tool_rows, "Tool", "Count") if tool_rows else "(No tool signals detected.)\n"

    ext_rows = _top(all_exts, 20)
    ext_table = (
        _md_table(ext_rows, "File type", "Count")
        if ext_rows
        else "(No file type signals detected.)\n"
    )

    return (
        "# Tooling\n\n"
        "Seeded from Codex history signals (aggregate-only; no raw logs).\n\n"
        f"Seeded: `{now.isoformat(timespec='seconds')}`\n\n"
        "## Most common tools / commands\n\n"
        f"{tool_table}\n"
        "## File types seen\n\n"
        f"{ext_table}\n"
        "## Defaults\n\n"
        "- Prefer repeatable commands (`make lint test`, `python -m pytest`).\n"
        "- Format/lint before deeper debugging (reduce noise).\n"
        "- When in doubt, shrink to a minimal repro and add a regression test.\n"
    )


def _seed_onboarding_ingest_md(
    *,
    now: dt.datetime,
    digest_path: Path,
    clusters: list[Cluster],
    top_cluster_ids: list[str],
) -> str:
    clusters_by_id = {c.id: c for c in clusters}

    def safe_label(c: Cluster) -> str:
        for err, _ in c.errors.most_common(10):
            if err in _SAFE_ERROR_ALLOWLIST:
                return err
        for tool, _ in c.tools.most_common(10):
            return f"tool {tool}"
        for ext, _ in c.file_exts.most_common(10):
            return f"files {ext}"
        return "cluster"

    rows: list[str] = []
    rows.append("| Cluster | Label | Episodes | Last seen |")
    rows.append("|---|---|---:|---|")
    for cid in top_cluster_ids:
        c = clusters_by_id.get(cid)
        if not c:
            continue
        if c.last_ts:
            last_seen = dt.datetime.fromtimestamp(c.last_ts, tz=dt.timezone.utc).isoformat(timespec="seconds")
        else:
            last_seen = ""
        rows.append(f"| `{cid}` | {safe_label(c)} | {c.episodes} | `{last_seen}` |")

    table = "\n".join(rows) + "\n" if len(rows) > 2 else "(No clusters yet.)\n"

    return (
        "# Onboarding Seed Report\n\n"
        "This file is informational only. Curated files live in `memory.md` and `memories/*.md`.\n\n"
        f"Created: `{now.isoformat(timespec='seconds')}`\n\n"
        f"Digest: `{digest_path}`\n\n"
        "## Top clusters\n\n"
        f"{table}\n"
        "## Next\n\n"
        "- Keep `memory.md` short and generic.\n"
        "- Use stripes for concrete lessons; promote only the durable parts.\n"
    )


def maybe_seed_from_history(
    *,
    codex_home: Path,
    state: dict,
    digest_path: Path,
    clusters: list[Cluster],
    top_cluster_ids: list[str],
    embed_backend: str,
    embed_model: str,
) -> SeedResult:
    """Seed curated memory files from aggregate signals.

    This runs only when the curated store is empty and onboarding hasn't already run.
    It is intentionally non-destructive: it will not overwrite non-empty curated files.
    """

    onboarding = state.get("onboarding") if isinstance(state.get("onboarding"), dict) else {}
    if isinstance(onboarding, dict) and onboarding.get("seeded_at"):
        return SeedResult(seeded=False, created_files=[], skipped_existing=[], reason="already-seeded")

    if not is_memory_store_empty(codex_home):
        return SeedResult(seeded=False, created_files=[], skipped_existing=[], reason="store-not-empty")

    now = _utc_now()

    # Aggregate signals from clusters.
    all_errors: collections.Counter[str] = collections.Counter()
    all_tools: collections.Counter[str] = collections.Counter()
    all_exts: collections.Counter[str] = collections.Counter()
    for c in clusters:
        all_errors.update(c.errors)
        all_tools.update(c.tools)
        all_exts.update(c.file_exts)

    safe_errors, other_errors = _safe_error_counts(all_errors)
    primary_stacks = _detect_primary_stacks(all_exts, all_tools)
    top_tools = [k for k, _ in _top(all_tools, 8)]

    created: list[Path] = []
    skipped: list[Path] = []

    memory_md = codex_home / "memory.md"
    failure_md = codex_home / "memories" / "failure-modes.md"
    tooling_md = codex_home / "memories" / "tooling.md"
    ingest_md = codex_home / "memories" / "_ingest" / f"onboarding-seed-{now.strftime('%Y%m%d-%H%M%SZ')}.md"

    _write_if_missing_or_empty(
        memory_md,
        _seed_memory_md(
            now=now,
            codex_home=codex_home,
            primary_stacks=primary_stacks,
            safe_errors=safe_errors,
            other_errors=other_errors,
            top_tools=top_tools,
        ),
        created=created,
        skipped=skipped,
    )
    _write_if_missing_or_empty(
        failure_md,
        _seed_failure_modes_md(now=now, safe_errors=safe_errors, other_errors=other_errors),
        created=created,
        skipped=skipped,
    )
    _write_if_missing_or_empty(
        tooling_md,
        _seed_tooling_md(now=now, all_tools=all_tools, all_exts=all_exts),
        created=created,
        skipped=skipped,
    )

    # Always write a seed report into _ingest to document what happened.
    _atomic_write(
        ingest_md,
        _seed_onboarding_ingest_md(
            now=now,
            digest_path=digest_path,
            clusters=clusters,
            top_cluster_ids=top_cluster_ids,
        ),
    )
    created.append(ingest_md)

    state["onboarding"] = {
        "version": 1,
        "seeded_at": now.isoformat(timespec="seconds"),
        "seed_digest": str(digest_path),
        "seed_files": [str(p) for p in created],
        "embed_backend": embed_backend,
        "embed_model": embed_model,
    }

    return SeedResult(seeded=True, created_files=created, skipped_existing=skipped, reason="seeded")
