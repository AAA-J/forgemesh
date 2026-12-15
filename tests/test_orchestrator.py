import sqlite3

import pytest

from forgemesh.errors import ConfigurationError, ProviderError, TokenLimitError
from forgemesh.history import TaskHistory
from forgemesh.models import Completion, Route
from forgemesh.orchestrator import Orchestrator
from forgemesh.routing import AppConfig


class RecordingProvider:
    def __init__(self, output_tokens=2):
        self.calls = []
        self.output_tokens = output_tokens

    def complete(self, *, system_prompt, user_prompt, model, max_tokens):
        self.calls.append((system_prompt, user_prompt, model, max_tokens))
        return Completion(
            content=f"response-{len(self.calls)}",
            input_tokens=3,
            output_tokens=min(self.output_tokens, max_tokens),
        )


def make_config(database, *, budget=30, max_calls=3):
    return AppConfig(
        routes={
            role: Route("recording", f"{role}-model")
            for role in ("planner", "developer", "reviewer")
        },
        database=str(database),
        max_agent_calls=max_calls,
        output_token_budget=budget,
        max_tokens_per_call=10,
        openai_api_key=None,
        ollama_host="http://localhost:11434",
    )


def test_runs_agents_sequentially_and_persists_approval(tmp_path):
    database = tmp_path / "history.sqlite"
    provider = RecordingProvider()
    with TaskHistory(database) as history:
        result = Orchestrator(
            make_config(database),
            {"recording": lambda: provider},
            history,
        ).run("Add a feature", lambda pending: True)

    assert result.status == "approved"
    assert result.approved is True
    assert list(result.outputs) == ["planner", "developer", "reviewer"]
    assert "response-1" in provider.calls[1][1]
    assert "response-2" in provider.calls[2][1]
    with sqlite3.connect(database) as connection:
        task = connection.execute(
            "SELECT status, approved FROM tasks WHERE id = ?", (result.task_id,)
        ).fetchone()
        events = connection.execute(
            "SELECT role, input_tokens, output_tokens FROM agent_events "
            "WHERE task_id = ? ORDER BY id",
            (result.task_id,),
        ).fetchall()
    assert task == ("approved", 1)
    assert events == [
        ("planner", 3, 2),
        ("developer", 3, 2),
        ("reviewer", 3, 2),
    ]


def test_rejection_is_persisted_without_approval(tmp_path):
    database = tmp_path / "history.sqlite"
    with TaskHistory(database) as history:
        result = Orchestrator(
            make_config(database),
            {"recording": lambda: RecordingProvider()},
            history,
        ).run("Change something", lambda pending: False)

    assert result.status == "rejected"
    assert result.approved is False
    with sqlite3.connect(database) as connection:
        assert connection.execute(
            "SELECT status, approved FROM tasks WHERE id = ?", (result.task_id,)
        ).fetchone() == ("rejected", 0)


def test_token_budget_stops_workflow_before_it_can_exceed_budget(tmp_path):
    database = tmp_path / "history.sqlite"
    provider = RecordingProvider(output_tokens=3)
    with TaskHistory(database) as history:
        with pytest.raises(TokenLimitError, match="budget exhausted"):
            Orchestrator(
                make_config(database, budget=5),
                {"recording": lambda: provider},
                history,
            ).run("Do work", lambda pending: pytest.fail("must not approve"))
    assert [call[3] for call in provider.calls] == [5, 2]
    assert len(provider.calls) == 2


def test_provider_failure_marks_task_failed(tmp_path):
    database = tmp_path / "history.sqlite"

    def fail():
        raise ProviderError("offline")

    with TaskHistory(database) as history:
        with pytest.raises(ProviderError, match="offline"):
            Orchestrator(
                make_config(database),
                {"recording": fail},
                history,
            ).run("Do work", lambda pending: True)
    with sqlite3.connect(database) as connection:
        row = connection.execute(
            "SELECT status, error FROM tasks"
        ).fetchone()
    assert row == ("failed", "ProviderError")


def test_agent_call_limit_prevents_incomplete_run_from_approval(tmp_path):
    database = tmp_path / "history.sqlite"
    provider = RecordingProvider()
    with TaskHistory(database) as history:
        with pytest.raises(ConfigurationError, match="requires at least 3"):
            Orchestrator(
                make_config(database, max_calls=2),
                {"recording": lambda: provider},
                history,
            ).run("Do work", lambda pending: pytest.fail("must not approve"))
    assert len(provider.calls) == 0
