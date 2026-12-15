import sqlite3
from pathlib import Path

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
    with sqlite3.connect(database) as connection:
        assert connection.execute(
            "SELECT status, output_status FROM tasks"
        ).fetchone() == ("approved", "saved")


def test_output_conflict_keeps_existing_file_and_separates_status(
    tmp_path, monkeypatch, capsys
):
    database = tmp_path / "history.sqlite"
    output = tmp_path / "proposal.txt"
    output.write_text("keep this file", encoding="utf-8")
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
    assert exit_code == 1
    assert output.read_text(encoding="utf-8") == "keep this file"
    assert "could not be saved" in capsys.readouterr().err
    with sqlite3.connect(database) as connection:
        task = connection.execute(
            "SELECT status, approved, output_status, error FROM tasks"
        ).fetchone()
    assert task == ("approved", 1, "failed", "FileExistsError")


def test_output_write_failure_removes_partial_file_and_records_failure(
    tmp_path, monkeypatch
):
    database = tmp_path / "history.sqlite"
    output = tmp_path / "proposal.txt"
    original_open = Path.open

    class BrokenOutput:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def write(self, content):
            raise OSError("disk full")

    def patched_open(path, *args, **kwargs):
        if path == output and args and args[0] == "x":
            original_open(path, *args, **kwargs).close()
            return BrokenOutput()
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", patched_open)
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
    assert exit_code == 1
    assert not output.exists()
    with sqlite3.connect(database) as connection:
        assert connection.execute(
            "SELECT status, approved, output_status FROM tasks"
        ).fetchone() == ("approved", 1, "failed")


def test_eof_during_approval_marks_task_failed(tmp_path, monkeypatch):
    database = tmp_path / "history.sqlite"

    def eof(prompt):
        raise EOFError

    monkeypatch.setattr("builtins.input", eof)
    exit_code = main(
        ["run", "Task", "--provider", "mock", "--database", str(database)]
    )
    assert exit_code == 1
    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT status FROM tasks").fetchone() == ("failed",)


def test_keyboard_interrupt_returns_130_and_marks_task_failed(tmp_path, monkeypatch):
    database = tmp_path / "history.sqlite"

    def interrupt(prompt):
        raise KeyboardInterrupt

    monkeypatch.setattr("builtins.input", interrupt)
    exit_code = main(
        ["run", "Task", "--provider", "mock", "--database", str(database)]
    )
    assert exit_code == 130
    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT status FROM tasks").fetchone() == ("failed",)


def test_empty_task_is_reported_without_traceback(tmp_path, capsys):
    database = tmp_path / "history.sqlite"
    exit_code = main(
        ["run", " ", "--provider", "mock", "--database", str(database)]
    )
    assert exit_code == 1
    assert "Task must not be empty" in capsys.readouterr().err
