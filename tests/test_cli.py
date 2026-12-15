import sqlite3

from forgemesh.cli import main


def test_mock_cli_requires_approval_before_writing_output(tmp_path, monkeypatch, capsys):
    database = tmp_path / "history.sqlite"
    output = tmp_path / "proposal.txt"
    monkeypatch.setattr("builtins.input", lambda prompt: "n")
    exit_code = main(
        [
            "run",
            "Create a safe example",
            "--provider",
            "mock",
            "--database",
            str(database),
            "--output",
            str(output),
        ]
    )
    assert exit_code == 1
    assert not output.exists()
    assert "Developer proposal" in capsys.readouterr().out
    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT status FROM tasks").fetchone() == ("rejected",)


def test_mock_cli_writes_new_proposal_after_approval(tmp_path, monkeypatch):
    database = tmp_path / "history.sqlite"
    output = tmp_path / "proposal.txt"
    monkeypatch.setattr("builtins.input", lambda prompt: "yes")
    exit_code = main(
        [
            "run",
            "Create a safe example",
            "--provider",
            "mock",
            "--database",
            str(database),
            "--output",
            str(output),
        ]
    )
    assert exit_code == 0
    assert "Proposed change:" in output.read_text(encoding="utf-8")
