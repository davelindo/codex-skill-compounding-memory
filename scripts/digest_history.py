#!/usr/bin/env python3

from __future__ import annotations

import sys
from pathlib import Path


def _bootstrap_src() -> None:
    root = Path(__file__).resolve().parents[1]
    for candidate in (root, root / "src"):
        if (candidate / "compounding_memory").exists():
            sys.path.insert(0, str(candidate))
            return


_bootstrap_src()

from compounding_memory.digest_history import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
