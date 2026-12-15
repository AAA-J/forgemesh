"""SQLite-backed task and agent activity history."""

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from forgemesh.models import Completion, Role


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class TaskHistory:
    """Persist task state, agent outputs, and token usage in SQLite."""

    def __init__(self, database: str | Path) -> None:
        self._connection = sqlite3.connect(database)
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id TEXT PRIMARY KEY,
                task TEXT NOT NULL,
                status TEXT NOT NULL,
                approved INTEGER,
                error TEXT,
                output_status TEXT NOT NULL DEFAULT 'not_requested',
                input_tokens INTEGER NOT NULL DEFAULT 0,
                output_tokens INTEGER NOT NULL DEFAULT 0,
                estimated_cost_usd REAL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS agent_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id TEXT NOT NULL REFERENCES tasks(id),
                role TEXT NOT NULL,
                provider TEXT NOT NULL,
                model TEXT NOT NULL,
                output TEXT NOT NULL,
                input_tokens INTEGER,
                output_tokens INTEGER,
                created_at TEXT NOT NULL
            );
            """
        )
        columns = {
            row["name"]
            for row in self._connection.execute("PRAGMA table_info(tasks)")
        }
        for name, declaration in (
            ("output_status", "TEXT NOT NULL DEFAULT 'not_requested'"),
            ("input_tokens", "INTEGER NOT NULL DEFAULT 0"),
            ("output_tokens", "INTEGER NOT NULL DEFAULT 0"),
            ("estimated_cost_usd", "REAL"),
        ):
            if name not in columns:
                self._connection.execute(
                    f"ALTER TABLE tasks ADD COLUMN {name} {declaration}"
                )
        self._connection.commit()

    def start(self, task: str) -> str:
        task_id = str(uuid4())
        now = _now()
        self._connection.execute(
            "INSERT INTO tasks (id, task, status, created_at, updated_at) "
            "VALUES (?, ?, 'running', ?, ?)",
            (task_id, task, now, now),
        )
        self._connection.commit()
        return task_id

    def record_event(
        self,
        task_id: str,
        role: Role,
        provider: str,
        model: str,
        completion: Completion,
    ) -> None:
        self._connection.execute(
            "INSERT INTO agent_events "
            "(task_id, role, provider, model, output, input_tokens, output_tokens, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                task_id,
                role,
                provider,
                model,
                completion.content,
                completion.input_tokens,
                completion.output_tokens,
                _now(),
            ),
        )
        self._connection.commit()

    def finish(
        self,
        task_id: str,
        status: str,
        approved: bool | None,
        error: str | None = None,
        *,
        input_tokens: int = 0,
        output_tokens: int = 0,
        estimated_cost_usd: float | None = None,
    ) -> None:
        self._connection.execute(
            "UPDATE tasks SET status = ?, approved = ?, error = ?, input_tokens = ?, "
            "output_tokens = ?, estimated_cost_usd = ?, updated_at = ? WHERE id = ?",
            (
                status,
                None if approved is None else int(approved),
                error,
                input_tokens,
                output_tokens,
                estimated_cost_usd,
                _now(),
                task_id,
            ),
        )
        self._connection.commit()

    def set_output_status(
        self, task_id: str, output_status: str, error: str | None = None
    ) -> None:
        self._connection.execute(
            "UPDATE tasks SET output_status = ?, error = ?, updated_at = ? WHERE id = ?",
            (output_status, error, _now(), task_id),
        )
        self._connection.commit()

    def close(self) -> None:
        self._connection.close()

    def __enter__(self) -> "TaskHistory":
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()
