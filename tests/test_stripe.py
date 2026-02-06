from __future__ import annotations

from pathlib import Path

from compounding_memory.stripe import main as stripe_main


def test_stripe_writes_journal_and_runs_lint(tmp_path, capsys) -> None:
    codex_home = tmp_path / "codex"
    rc = stripe_main(
        [
            "--codex-home",
            str(codex_home),
            "--context",
            "context",
            "--hard-part",
            "hard",
            "--what-worked",
            "worked",
            "--lesson",
            "lesson",
            "--tags",
            "python,rag",
        ]
    )
    assert rc == 0

    out = capsys.readouterr().out.strip().splitlines()
    out = [line.strip() for line in out if line.strip()]
    assert out[0] == "OK"

    journal_path = Path(out[-1])
    assert journal_path.exists()
    text = journal_path.read_text(encoding="utf-8")
    assert "Context: context" in text
    assert "Hard part: hard" in text
    assert "What worked: worked" in text
    assert "Lesson: lesson" in text


def test_stripe_rejects_secret_like_input(tmp_path, capsys) -> None:
    codex_home = tmp_path / "codex"
    token = "ghp_0123456789abcdef0123456789"
    rc = stripe_main(
        [
            "--codex-home",
            str(codex_home),
            "--context",
            token,
            "--hard-part",
            "hard",
            "--what-worked",
            "worked",
            "--lesson",
            "lesson",
        ]
    )
    assert rc == 2

    err = capsys.readouterr().err
    assert "Refusing to write stripe" in err
    assert token not in err


def test_stripe_no_lint(tmp_path, capsys) -> None:
    codex_home = tmp_path / "codex"
    rc = stripe_main(
        [
            "--codex-home",
            str(codex_home),
            "--context",
            "context",
            "--hard-part",
            "hard",
            "--what-worked",
            "worked",
            "--lesson",
            "lesson",
            "--no-lint",
        ]
    )
    assert rc == 0
    out = capsys.readouterr().out.strip().splitlines()
    out = [line.strip() for line in out if line.strip()]
    assert len(out) == 1
    assert out[0].endswith(".md")
