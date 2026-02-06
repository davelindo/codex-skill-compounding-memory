from __future__ import annotations

import os
from pathlib import Path


def resolve_codex_home(explicit: str | None = None) -> Path:
    """Resolve CODEX_HOME with a safe, portable default.

    Priority:
    1) explicit argument (e.g., --codex-home)
    2) CODEX_HOME env var
    3) ~/.codex
    """

    if explicit:
        return Path(explicit).expanduser().resolve()

    env = os.environ.get("CODEX_HOME")
    if env:
        return Path(env).expanduser().resolve()

    return (Path.home() / ".codex").expanduser().resolve()
