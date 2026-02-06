from __future__ import annotations

from compounding_memory.lint_memories import main as lint_main


def test_lint_detects_and_redacts_secret(tmp_path, capsys) -> None:
    codex_home = tmp_path / "codex"
    codex_home.mkdir(parents=True, exist_ok=True)
    memory = codex_home / "memory.md"
    token = "sk-0123456789abcdef0123456789abcdef"
    memory.write_text(f"token: {token}\n", encoding="utf-8")

    rc = lint_main(["--codex-home", str(codex_home)])
    assert rc == 1

    captured = capsys.readouterr()
    assert "FAIL" in captured.err
    assert "<REDACTED>" in captured.err
    assert token not in captured.err


def test_lint_size_caps(tmp_path, capsys) -> None:
    codex_home = tmp_path / "codex"
    codex_home.mkdir(parents=True, exist_ok=True)
    memory = codex_home / "memory.md"
    memory.write_text("\n".join(["x"] * 151) + "\n", encoding="utf-8")

    rc = lint_main(["--codex-home", str(codex_home)])
    assert rc == 1
    assert "exceeds 150 lines" in capsys.readouterr().err
