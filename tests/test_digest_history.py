from __future__ import annotations

import json

from compounding_memory.digest_history import main as digest_main


def test_digest_history_aggregate_only(tmp_path) -> None:
    codex_home = tmp_path / "codex"
    codex_home.mkdir(parents=True, exist_ok=True)

    unique = "VERY_UNIQUE_TOKEN_DO_NOT_COPY"
    history_path = codex_home / "history.jsonl"
    history_lines = [
        {"ts": 100, "text": f"pytest Traceback {unique}"},
        {"ts": 200, "text": "docker compose ModuleNotFoundError: No module named 'httpx'"},
    ]
    history_path.write_text("".join(json.dumps(x) + "\n" for x in history_lines), encoding="utf-8")

    rc = digest_main(["--codex-home", str(codex_home), "--embed-backend", "test"])
    assert rc == 0

    # Find newest digest.
    ingest = codex_home / "memories" / "_ingest"
    digests = sorted(ingest.glob("history-digest-*.md"))
    assert digests
    digest_text = digests[-1].read_text(encoding="utf-8")
    assert "Codex History Digest" in digest_text
    assert unique not in digest_text

    state_path = codex_home / "memories" / "_state.json"
    assert state_path.exists()
    state = json.loads(state_path.read_text(encoding="utf-8"))
    assert state["last_history_ts"] == 200
