#!/usr/bin/env python3

from __future__ import annotations

import contextlib
import importlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path


def _bootstrap_src() -> None:
    root = Path(__file__).resolve().parents[1]
    for candidate in (root, root / "src"):
        if (candidate / "compounding_memory").exists():
            sys.path.insert(0, str(candidate))
            return


def _resolve_codex_home() -> Path:
    env = os.environ.get("CODEX_HOME")
    if env:
        return Path(env).expanduser().resolve()
    return (Path.home() / ".codex").expanduser().resolve()


def _cache_root(codex_home: Path) -> Path:
    return codex_home / ".cache" / "compounding-memory"


def _venv_dir(codex_home: Path) -> Path:
    return _cache_root(codex_home) / ".venv"


def _venv_python(venv_dir: Path) -> Path:
    if os.name == "nt":
        return venv_dir / "Scripts" / "python.exe"
    return venv_dir / "bin" / "python"


def _arg_value(argv: list[str], name: str) -> str | None:
    for i, a in enumerate(argv):
        if a == name and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith(name + "="):
            return a.split("=", 1)[1]
    return None


def _should_skip_bootstrap(argv: list[str]) -> bool:
    if "--help" in argv or "-h" in argv:
        return True
    backend = _arg_value(argv, "--embed-backend")
    return backend in {"hash", "test"}


def _setup_failed_marker_path(codex_home: Path) -> Path:
    return _cache_root(codex_home) / "setup_failed.json"


def _recent_setup_failure(codex_home: Path, *, cooldown_secs: int = 3600) -> bool:
    marker = _setup_failed_marker_path(codex_home)
    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return False
    except Exception:
        return False

    failed_at = data.get("failed_at")
    if not isinstance(failed_at, (int, float)):
        return False
    return (time.time() - float(failed_at)) < float(cooldown_secs)


def _write_setup_failure(codex_home: Path, reason: str) -> None:
    marker = _setup_failed_marker_path(codex_home)
    marker.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "failed_at": time.time(),
        "reason": reason,
        "python": sys.executable,
    }
    marker.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _clear_setup_failure(codex_home: Path) -> None:
    marker = _setup_failed_marker_path(codex_home)
    with contextlib.suppress(FileNotFoundError):
        marker.unlink()


def _acquire_lock(lock_dir: Path, *, timeout_secs: float = 120.0) -> bool:
    deadline = time.time() + timeout_secs
    while True:
        try:
            lock_dir.mkdir(parents=True, exist_ok=False)
            return True
        except FileExistsError:
            if time.time() >= deadline:
                return False
            time.sleep(0.2)


def _release_lock(lock_dir: Path) -> None:
    # Best-effort.
    with contextlib.suppress(Exception):
        lock_dir.rmdir()


def _run(cmd: list[str], *, log_path: Path) -> int:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("ab") as log:
        log.write(("\n$ " + " ".join(cmd) + "\n").encode("utf-8", errors="replace"))
        proc = subprocess.run(cmd, stdout=log, stderr=log)
        return int(proc.returncode)


def _ensure_fastembed_env(codex_home: Path) -> tuple[bool, str]:
    """Ensure fastembed is importable in the managed venv.

    Returns (ok, reason).
    """

    vdir = _venv_dir(codex_home)
    py = _venv_python(vdir)
    cache_root = _cache_root(codex_home)
    log_path = cache_root / "bootstrap.log"
    lock_dir = cache_root / ".venv.lock"

    if not _acquire_lock(lock_dir):
        return False, "lock-timeout"
    try:
        printed = False

        if not py.exists():
            if not printed:
                print(
                    "compounding-memory: bootstrapping semantic embeddings (one-time). "
                    f"Logs: {log_path}",
                    file=sys.stderr,
                )
                printed = True
            cache_root.mkdir(parents=True, exist_ok=True)
            rc = _run([sys.executable, "-m", "venv", str(vdir)], log_path=log_path)
            if rc != 0 or not py.exists():
                return False, "venv-create-failed"

        # Check if fastembed is importable.
        rc = _run([str(py), "-c", "import fastembed"], log_path=log_path)
        if rc == 0:
            _clear_setup_failure(codex_home)
            return True, "ok"

        if not printed:
            print(
                "compounding-memory: bootstrapping semantic embeddings (one-time). "
                f"Logs: {log_path}",
                file=sys.stderr,
            )
            printed = True

        # Install/upgrade dependencies quietly (logged to file).
        rc = _run([str(py), "-m", "pip", "install", "--upgrade", "pip"], log_path=log_path)
        if rc != 0:
            return False, "pip-upgrade-failed"
        rc = _run(
            [
                str(py),
                "-m",
                "pip",
                "install",
                "--upgrade",
                "fastembed>=0.7.4,<0.8",
            ],
            log_path=log_path,
        )
        if rc != 0:
            return False, "fastembed-install-failed"

        rc = _run([str(py), "-c", "import fastembed"], log_path=log_path)
        if rc != 0:
            return False, "fastembed-import-failed"

        _clear_setup_failure(codex_home)
        return True, "ok"
    finally:
        _release_lock(lock_dir)


def _maybe_reexec_in_managed_venv() -> list[str]:
    """Bootstrap semantic env and possibly re-exec.

    Returns argv to run in this process if we did not exec.
    """

    argv = sys.argv[1:]
    if os.environ.get("COMPOUNDING_MEMORY_MANAGED_VENV") == "1":
        return argv

    if _should_skip_bootstrap(argv):
        return argv

    backend = _arg_value(argv, "--embed-backend")
    backend = backend or os.environ.get("COMPOUNDING_MEMORY_EMBED_BACKEND") or "auto"

    if backend in {"hash", "test"}:
        return argv

    codex_home = _resolve_codex_home()
    if backend == "auto" and _recent_setup_failure(codex_home):
        # Avoid repeated network attempts; fall back quietly.
        try:
            importlib.import_module("fastembed")
            return argv
        except Exception:
            pass
        if _arg_value(argv, "--embed-backend") is None:
            return argv + ["--embed-backend", "hash"]
        return argv

    ok, reason = _ensure_fastembed_env(codex_home)
    if not ok:
        _write_setup_failure(codex_home, reason)
        if backend == "auto":
            # If fastembed is already available in the current environment, use it.
            try:
                importlib.import_module("fastembed")
                return argv
            except Exception:
                pass
        if backend == "auto" and _arg_value(argv, "--embed-backend") is None:
            log_path = _cache_root(codex_home) / "bootstrap.log"
            print(
                "compounding-memory: semantic setup failed; using hash clustering. "
                f"Logs: {log_path}",
                file=sys.stderr,
            )
            return argv + ["--embed-backend", "hash"]
        return argv

    py = _venv_python(_venv_dir(codex_home))
    if not py.exists():
        if backend == "auto" and _arg_value(argv, "--embed-backend") is None:
            return argv + ["--embed-backend", "hash"]
        return argv

    # Re-exec under managed venv.
    env = os.environ.copy()
    env["COMPOUNDING_MEMORY_MANAGED_VENV"] = "1"
    os.execve(str(py), [str(py), str(Path(__file__).resolve()), *argv], env)
    return argv


_bootstrap_src()
argv = _maybe_reexec_in_managed_venv()


def _main(argv: list[str]) -> int:
    mod = importlib.import_module("compounding_memory.digest_history")
    return int(mod.main(argv))


if __name__ == "__main__":
    raise SystemExit(_main(argv))
