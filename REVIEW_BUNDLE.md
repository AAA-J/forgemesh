# ForgeMesh v0.1.0 Independent Code Review Bundle

Review target: `feat/v0.1-mvp`

## Repository Directory Structure

```text
.
.env.example
.github/
  workflows/
    ci.yml
.gitignore
AGENTS.md
CONTRIBUTING.md
LICENSE
README.md
REVIEW_BUNDLE.md
ROADMAP.md
SECURITY.md
pyproject.toml
src/
  forgemesh/
    __init__.py
    agents.py
    cli.py
    errors.py
    history.py
    models.py
    orchestrator.py
    providers/
      __init__.py
      base.py
      mock.py
      ollama.py
      openai.py
    routing.py
    PKG-INFO
    SOURCES.txt
    dependency_links.txt
    entry_points.txt
    requires.txt
    top_level.txt
tests/
  test_cli.py
  test_orchestrator.py
  test_providers.py
  test_routing.py
```

## `src/forgemesh/__init__.py`

```python
"""ForgeMesh: human-supervised, model-agnostic agent orchestration."""

__version__ = "0.1.0"
```

## `src/forgemesh/agents.py`

```python
"""Built-in Planner, Developer, and Reviewer agents."""

from dataclasses import dataclass

from forgemesh.models import Completion, Role
from forgemesh.providers.base import Provider

_INSTRUCTIONS: dict[Role, str] = {
    "planner": (
        "You are the Planner agent.\n"
        "Create a concise, ordered plan for the user's task. Do not execute actions."
    ),
    "developer": (
        "You are the Developer agent.\n"
        "Produce a proposed text change based on the task and plan. Do not execute code, "
        "access files, or claim that changes have been applied."
    ),
    "reviewer": (
        "You are the Reviewer agent.\n"
        "Review the task, plan, and proposed change for correctness, scope, and safety. "
        "Give concise findings. Do not apply changes."
    ),
}


@dataclass(frozen=True)
class Agent:
    """An agent role that delegates text generation to a provider."""

    role: Role
    provider: Provider
    model: str

    @property
    def system_prompt(self) -> str:
        return _INSTRUCTIONS[self.role]

    def run(self, prompt: str, max_tokens: int) -> Completion:
        return self.provider.complete(
            system_prompt=self.system_prompt,
            user_prompt=prompt,
            model=self.model,
            max_tokens=max_tokens,
        )
```

## `src/forgemesh/cli.py`

```python
"""Command-line entry point for ForgeMesh."""

import argparse
import json
import logging
import sys
from pathlib import Path

from forgemesh.errors import ForgeMeshError
from forgemesh.history import TaskHistory
from forgemesh.orchestrator import Orchestrator, TaskResult
from forgemesh.routing import load_config, provider_factories

logger = logging.getLogger("forgemesh")


class _JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return json.dumps(
            {
                "timestamp": self.formatTime(record),
                "level": record.levelname,
                "logger": record.name,
                "message": record.getMessage(),
            }
        )


def _configure_logging(verbose: bool) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(_JsonFormatter())
    logger.handlers.clear()
    logger.addHandler(handler)
    logger.setLevel(logging.DEBUG if verbose else logging.INFO)
    logger.propagate = False


def _approval_prompt(result: TaskResult, output: Path | None) -> bool:
    print("\n--- Planner ---\n" + result.outputs["planner"])
    print("\n--- Developer proposal (not applied) ---\n" + result.outputs["developer"])
    print("\n--- Reviewer ---\n" + result.outputs["reviewer"])
    if output is not None:
        print(f"\nApproval will write the Developer proposal to: {output}")
    answer = input("\nApprove this result? [y/N] ").strip().lower()
    return answer in {"y", "yes"}


def _write_approved_output(result: TaskResult, output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as destination:
        destination.write(result.outputs["developer"])
        destination.write("\n")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="forgemesh",
        description="Run a human-supervised Planner → Developer → Reviewer workflow.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="submit and orchestrate a task")
    run.add_argument("task", help="task description")
    run.add_argument("--config", help="TOML configuration path")
    run.add_argument("--provider", choices=("mock", "openai", "ollama"))
    run.add_argument("--model")
    run.add_argument("--database")
    run.add_argument("--output", type=Path, help="create a proposal file after approval")
    run.add_argument("--max-agent-calls", type=int)
    run.add_argument("--token-budget", type=int, help="total completion-token budget")
    run.add_argument("--verbose", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    _configure_logging(args.verbose)
    try:
        config = load_config(
            args.config,
            provider_override=args.provider,
            model_override=args.model,
            database_override=args.database,
            max_agent_calls=args.max_agent_calls,
            output_token_budget=args.token_budget,
        )
        with TaskHistory(config.database) as history:
            orchestrator = Orchestrator(
                config, provider_factories(config), history
            )
            result = orchestrator.run(
                args.task, lambda pending: _approval_prompt(pending, args.output)
            )
        if result.approved and args.output is not None:
            _write_approved_output(result, args.output)
        logger.info(
            "Task %s: %s (input_tokens=%d, output_tokens=%d)",
            result.task_id,
            result.status,
            result.input_tokens,
            result.output_tokens,
        )
        return 0 if result.approved else 1
    except (ForgeMeshError, OSError) as exc:
        logger.error("%s: %s", type(exc).__name__, exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
```

## `src/forgemesh/errors.py`

```python
"""Public exception types used by the ForgeMesh package."""


class ForgeMeshError(Exception):
    """Base exception for expected ForgeMesh failures."""


class ConfigurationError(ForgeMeshError):
    """Raised when configuration is invalid or incomplete."""


class ProviderError(ForgeMeshError):
    """Raised when a model provider cannot complete a request."""


class ProviderRateLimitError(ProviderError):
    """Raised when a provider rejects a request due to rate limits."""


class TokenLimitError(ForgeMeshError):
    """Raised when a run exhausts its configured completion-token budget."""
```

## `src/forgemesh/history.py`

```python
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

    def finish(self, task_id: str, status: str, approved: bool | None, error: str | None = None) -> None:
        self._connection.execute(
            "UPDATE tasks SET status = ?, approved = ?, error = ?, updated_at = ? WHERE id = ?",
            (status, None if approved is None else int(approved), error, _now(), task_id),
        )
        self._connection.commit()

    def close(self) -> None:
        self._connection.close()

    def __enter__(self) -> "TaskHistory":
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()
```

## `src/forgemesh/models.py`

```python
"""Shared data types for providers, agents, and orchestration."""

from dataclasses import dataclass
from typing import Literal

Role = Literal["planner", "developer", "reviewer"]


@dataclass(frozen=True)
class Completion:
    """A provider response and token usage when available."""

    content: str
    input_tokens: int | None = None
    output_tokens: int | None = None


@dataclass(frozen=True)
class Route:
    """Provider and model selected for a particular agent role."""

    provider: str
    model: str
```

## `src/forgemesh/orchestrator.py`

```python
"""Sequential orchestration with token budgets and an approval checkpoint."""

from dataclasses import dataclass
from typing import Callable

from forgemesh.agents import Agent
from forgemesh.errors import ConfigurationError, ProviderError, TokenLimitError
from forgemesh.history import TaskHistory
from forgemesh.models import Role
from forgemesh.routing import AppConfig, ProviderFactory

_STAGES: tuple[Role, ...] = ("planner", "developer", "reviewer")


@dataclass(frozen=True)
class TaskResult:
    task_id: str
    task: str
    outputs: dict[Role, str]
    status: str
    approved: bool | None
    input_tokens: int
    output_tokens: int


ApprovalCallback = Callable[[TaskResult], bool]


class Orchestrator:
    """Run built-in agents in order and require approval before completion."""

    def __init__(
        self,
        config: AppConfig,
        provider_factories: dict[str, ProviderFactory],
        history: TaskHistory,
    ) -> None:
        self._config = config
        self._provider_factories = provider_factories
        self._history = history
        self._providers: dict[str, object] = {}

    def run(self, task: str, approval: ApprovalCallback) -> TaskResult:
        if not task.strip():
            raise ValueError("Task must not be empty")
        if self._config.max_agent_calls < len(_STAGES):
            raise ConfigurationError(
                f"The workflow requires at least {len(_STAGES)} agent calls"
            )
        task_id = self._history.start(task)
        outputs: dict[Role, str] = {}
        input_tokens = 0
        output_tokens = 0
        try:
            for role in _STAGES:
                if len(outputs) >= self._config.max_agent_calls:
                    raise ProviderError(
                        f"Agent-call limit reached before the {role} stage"
                    )
                route = self._config.routes[role]
                provider = self._get_provider(route.provider)
                prompt = self._prompt_for(role, task, outputs)
                remaining = self._config.output_token_budget - output_tokens
                if remaining <= 0:
                    raise TokenLimitError("Completion-token budget exhausted")
                max_tokens = min(self._config.max_tokens_per_call, remaining)
                agent = Agent(role=role, provider=provider, model=route.model)
                completion = agent.run(prompt, max_tokens)
                charged_output = (
                    completion.output_tokens
                    if completion.output_tokens is not None
                    else max_tokens
                )
                if charged_output > max_tokens:
                    raise ProviderError(
                        f"{role} provider exceeded its requested completion-token limit"
                    )
                input_tokens += completion.input_tokens or 0
                output_tokens += charged_output
                outputs[role] = completion.content
                self._history.record_event(
                    task_id, role, route.provider, route.model, completion
                )

            pending = TaskResult(
                task_id=task_id,
                task=task,
                outputs=outputs,
                status="awaiting_approval",
                approved=None,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            )
            approved = approval(pending)
            status = "approved" if approved else "rejected"
            self._history.finish(task_id, status, approved)
            return TaskResult(
                task_id=task_id,
                task=task,
                outputs=outputs,
                status=status,
                approved=approved,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            )
        except Exception as exc:
            self._history.finish(task_id, "failed", None, type(exc).__name__)
            raise

    def _get_provider(self, name: str):
        if name not in self._providers:
            try:
                factory = self._provider_factories[name]
            except KeyError as exc:
                raise ProviderError(f"No provider configured for {name}") from exc
            self._providers[name] = factory()
        return self._providers[name]

    @staticmethod
    def _prompt_for(role: Role, task: str, outputs: dict[Role, str]) -> str:
        if role == "planner":
            return f"Task:\n{task}"
        plan = outputs["planner"]
        if role == "developer":
            return f"Task:\n{task}\n\nPlan:\n{plan}"
        proposal = outputs["developer"]
        return f"Task:\n{task}\n\nPlan:\n{plan}\n\nProposed change:\n{proposal}"
```

## `src/forgemesh/providers/__init__.py`

```python
"""Provider implementations."""

from forgemesh.providers.base import Provider
from forgemesh.providers.mock import MockProvider

__all__ = ["MockProvider", "Provider"]
```

## `src/forgemesh/providers/base.py`

```python
"""Provider contract."""

from typing import Protocol

from forgemesh.models import Completion


class Provider(Protocol):
    """Minimal synchronous text-completion interface."""

    def complete(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        model: str,
        max_tokens: int,
    ) -> Completion:
        """Return a completion without performing local side effects."""
```

## `src/forgemesh/providers/mock.py`

```python
"""Deterministic provider for local development and tests."""

from forgemesh.models import Completion


class MockProvider:
    """Return predictable role-specific text without network access."""

    def complete(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        model: str,
        max_tokens: int,
    ) -> Completion:
        role = system_prompt.partition("\n")[0].removeprefix("You are the ")
        content = {
            "Planner agent.": (
                "1. Clarify the requested outcome.\n"
                "2. Identify the smallest safe implementation.\n"
                "3. Verify the result with focused tests."
            ),
            "Developer agent.": (
                "Proposed change: implement the requested behavior with a focused "
                "test. This is a text proposal only; ForgeMesh will not execute it."
            ),
            "Reviewer agent.": (
                "Review: the proposal is scoped and testable. A human should review "
                "and approve it before applying any changes."
            ),
        }.get(role, f"Mock response for: {user_prompt}")
        words = content.split()
        limited_content = " ".join(words[:max_tokens])
        return Completion(
            content=limited_content,
            input_tokens=len((system_prompt + user_prompt).split()),
            output_tokens=len(limited_content.split()),
        )
```

## `src/forgemesh/providers/ollama.py`

```python
"""Ollama provider using its local HTTP API and the Python standard library."""

import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from forgemesh.errors import ProviderError, ProviderRateLimitError
from forgemesh.models import Completion


class OllamaProvider:
    """Adapter for Ollama's ``/api/chat`` endpoint."""

    def __init__(self, host: str = "http://localhost:11434", timeout: float = 120) -> None:
        self._url = f"{host.rstrip('/')}/api/chat"
        self._timeout = timeout

    def complete(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        model: str,
        max_tokens: int,
    ) -> Completion:
        body = json.dumps(
            {
                "model": model,
                "stream": False,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "options": {"num_predict": max_tokens},
            }
        ).encode("utf-8")
        request = Request(
            self._url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=self._timeout) as response:
                payload = json.loads(response.read())
        except HTTPError as exc:
            if exc.code == 429:
                raise ProviderRateLimitError("Ollama rate limit reached") from exc
            raise ProviderError(f"Ollama request failed with HTTP {exc.code}") from exc
        except URLError as exc:
            raise ProviderError("Could not connect to Ollama") from exc
        except json.JSONDecodeError as exc:
            raise ProviderError("Ollama returned invalid JSON") from exc

        message = payload.get("message")
        if not isinstance(message, dict) or not isinstance(message.get("content"), str):
            raise ProviderError("Ollama returned an invalid completion")
        return Completion(
            content=message["content"],
            input_tokens=payload.get("prompt_eval_count"),
            output_tokens=payload.get("eval_count"),
        )
```

## `src/forgemesh/providers/openai.py`

```python
"""OpenAI Chat Completions provider using the official Python SDK."""

from typing import Any

from forgemesh.errors import ConfigurationError, ProviderError, ProviderRateLimitError
from forgemesh.models import Completion


class OpenAIProvider:
    """Adapter for the official ``openai`` package."""

    def __init__(self, api_key: str | None = None) -> None:
        if not api_key:
            raise ConfigurationError("OPENAI_API_KEY is required for the OpenAI provider")
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise ConfigurationError(
                "Install the OpenAI extra with `pip install 'forgemesh[openai]'`"
            ) from exc
        self._client = OpenAI(api_key=api_key)

    def complete(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        model: str,
        max_tokens: int,
    ) -> Completion:
        from openai import APIError, RateLimitError

        try:
            result: Any = self._client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                max_tokens=max_tokens,
            )
        except RateLimitError as exc:
            raise ProviderRateLimitError("OpenAI rate limit reached") from exc
        except APIError as exc:
            raise ProviderError("OpenAI request failed") from exc

        if not result.choices or result.choices[0].message.content is None:
            raise ProviderError("OpenAI returned an empty completion")
        usage = result.usage
        return Completion(
            content=result.choices[0].message.content,
            input_tokens=usage.prompt_tokens if usage else None,
            output_tokens=usage.completion_tokens if usage else None,
        )
```

## `src/forgemesh/routing.py`

```python
"""TOML and environment based model routing."""

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from forgemesh.errors import ConfigurationError
from forgemesh.models import Role, Route
from forgemesh.providers.base import Provider
from forgemesh.providers.mock import MockProvider
from forgemesh.providers.ollama import OllamaProvider
from forgemesh.providers.openai import OpenAIProvider

ROLES: tuple[Role, ...] = ("planner", "developer", "reviewer")
ProviderFactory = Callable[[], Provider]


@dataclass(frozen=True)
class AppConfig:
    routes: dict[Role, Route]
    database: str
    max_agent_calls: int
    output_token_budget: int
    max_tokens_per_call: int
    openai_api_key: str | None
    ollama_host: str


def load_config(
    path: str | Path | None = None,
    *,
    provider_override: str | None = None,
    model_override: str | None = None,
    database_override: str | None = None,
    max_agent_calls: int | None = None,
    output_token_budget: int | None = None,
) -> AppConfig:
    """Load defaults, optional TOML settings, then environment and CLI overrides."""
    data: dict = {}
    if path is not None:
        try:
            with Path(path).open("rb") as config_file:
                data = tomllib.load(config_file)
        except OSError as exc:
            raise ConfigurationError(f"Could not read config file: {path}") from exc
        except tomllib.TOMLDecodeError as exc:
            raise ConfigurationError(f"Invalid TOML config file: {path}") from exc

    base_provider = os.getenv("FORGEMESH_PROVIDER", data.get("provider", "mock"))
    base_model = os.getenv("FORGEMESH_MODEL", data.get("model", "mock"))
    if provider_override is not None:
        base_provider = provider_override
    if model_override is not None:
        base_model = model_override
    routing = data.get("routing", {})
    routes: dict[Role, Route] = {}
    for role in ROLES:
        role_data = routing.get(role, {})
        routes[role] = Route(
            provider=provider_override or role_data.get("provider", base_provider),
            model=model_override or role_data.get("model", base_model),
        )
        if routes[role].provider not in {"mock", "openai", "ollama"}:
            raise ConfigurationError(
                f"Unsupported provider for {role}: {routes[role].provider}"
            )
        if not routes[role].model:
            raise ConfigurationError(f"Model for {role} cannot be empty")

    configured_calls = (
        max_agent_calls if max_agent_calls is not None
        else data.get("max_agent_calls", 3)
    )
    configured_budget = (
        output_token_budget if output_token_budget is not None
        else data.get("output_token_budget", 2048)
    )
    configured_per_call = data.get("max_tokens_per_call", 1024)
    if configured_calls < 1:
        raise ConfigurationError("max_agent_calls must be at least 1")
    if configured_budget < 1 or configured_per_call < 1:
        raise ConfigurationError("Token limits must be positive integers")
    return AppConfig(
        routes=routes,
        database=database_override or os.getenv(
            "FORGEMESH_DATABASE", data.get("database", "forgemesh.db")
        ),
        max_agent_calls=configured_calls,
        output_token_budget=configured_budget,
        max_tokens_per_call=configured_per_call,
        openai_api_key=os.getenv("OPENAI_API_KEY"),
        ollama_host=os.getenv(
            "OLLAMA_HOST", data.get("ollama_host", "http://localhost:11434")
        ),
    )


def provider_factories(config: AppConfig) -> dict[str, ProviderFactory]:
    """Return lazy constructors so unused providers need no credentials/dependencies."""
    return {
        "mock": MockProvider,
        "openai": lambda: OpenAIProvider(api_key=config.openai_api_key),
        "ollama": lambda: OllamaProvider(host=config.ollama_host),
    }
```

## `tests/test_cli.py`

```python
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
```

## `tests/test_orchestrator.py`

```python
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
```

## `tests/test_providers.py`

```python
import json
from unittest.mock import patch

import pytest

from forgemesh.errors import ConfigurationError, ProviderError, ProviderRateLimitError
from forgemesh.providers.ollama import OllamaProvider
from forgemesh.providers.openai import OpenAIProvider


def test_openai_provider_requires_key():
    with pytest.raises(ConfigurationError, match="OPENAI_API_KEY"):
        OpenAIProvider()


def test_ollama_parses_completion_and_usage():
    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def read(self):
            return json.dumps(
                {
                    "message": {"content": "hello"},
                    "prompt_eval_count": 4,
                    "eval_count": 2,
                }
            ).encode()

    with patch("forgemesh.providers.ollama.urlopen", return_value=Response()):
        result = OllamaProvider().complete(
            system_prompt="system",
            user_prompt="user",
            model="local-model",
            max_tokens=20,
        )
    assert result.content == "hello"
    assert (result.input_tokens, result.output_tokens) == (4, 2)


def test_ollama_maps_http_rate_limit():
    from urllib.error import HTTPError

    error = HTTPError("http://localhost", 429, "busy", {}, None)
    with patch("forgemesh.providers.ollama.urlopen", side_effect=error):
        with pytest.raises(ProviderRateLimitError):
            OllamaProvider().complete(
                system_prompt="s",
                user_prompt="u",
                model="local",
                max_tokens=5,
            )


def test_ollama_rejects_malformed_response():
    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def read(self):
            return b'{"unexpected": true}'

    with patch("forgemesh.providers.ollama.urlopen", return_value=Response()):
        with pytest.raises(ProviderError, match="invalid completion"):
            OllamaProvider().complete(
                system_prompt="s",
                user_prompt="u",
                model="local",
                max_tokens=5,
            )
```

## `tests/test_routing.py`

```python
from forgemesh.routing import load_config, provider_factories
from forgemesh.providers.mock import MockProvider


def test_loads_role_routes_from_toml_and_cli_overrides(tmp_path):
    config_path = tmp_path / "forgemesh.toml"
    config_path.write_text(
        """
provider = "mock"
model = "baseline"
database = "tasks.sqlite"

[routing.planner]
provider = "ollama"
model = "llama3.2"
""",
        encoding="utf-8",
    )
    config = load_config(config_path, provider_override="mock")
    assert config.routes["planner"].provider == "mock"
    assert config.routes["planner"].model == "llama3.2"
    assert config.routes["developer"].model == "baseline"
    assert config.database == "tasks.sqlite"
    assert isinstance(provider_factories(config)["mock"](), MockProvider)
```

## `pyproject.toml`

```toml
[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[project]
name = "forgemesh"
version = "0.1.0"
description = "A model-agnostic, human-supervised AI agent orchestration framework."
readme = "README.md"
requires-python = ">=3.12"
license = "Apache-2.0"
license-files = ["LICENSE"]
authors = [{ name = "ForgeMesh contributors" }]
dependencies = []

[project.optional-dependencies]
openai = ["openai>=1.0"]
test = ["pytest>=8.0"]

[project.scripts]
forgemesh = "forgemesh.cli:main"

[tool.setuptools.packages.find]
where = ["src"]

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-ra"
```

## `.github/workflows/ci.yml`

```yaml
name: CI

on:
  push:
  pull_request:

permissions:
  contents: read

jobs:
  test:
    runs-on: ubuntu-latest
    strategy:
      matrix:
        python-version: ["3.12", "3.13"]
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: ${{ matrix.python-version }}
          cache: pip
      - name: Install package
        run: python -m pip install --upgrade pip && python -m pip install -e ".[test]"
      - name: Run tests
        run: python -m pytest
```

## `AGENTS.md`

```markdown
# ForgeMesh Agent Instructions

## Architecture

- Keep provider adapters, agents, orchestration, persistence, routing, and CLI boundaries separate.
- `src/forgemesh/providers/` implements model communication only.
- `src/forgemesh/agents.py` contains role prompts and text-generation behavior.
- `src/forgemesh/orchestrator.py` coordinates stages and enforces limits.
- `src/forgemesh/history.py` owns SQLite persistence.
- `src/forgemesh/cli.py` owns user interaction and process exits.

## Coding conventions

- Target Python 3.12 and use type annotations.
- Prefer the standard library and small, explicit dependencies.
- Keep public exceptions in `src/forgemesh/errors.py`.
- Do not create provider-specific behavior in the orchestrator or agents.
- Add docstrings only where behavior or public contracts are not obvious.
- Keep generated data text-only and never execute model output.

## Testing

- Add focused Pytest tests for behavior changes.
- Tests must use the mock provider or local doubles and must not require API credentials or network access.
- Run `python -m pip install -e ".[test]"` followed by `python -m pytest`.
- Preserve test isolation by using temporary SQLite databases and paths.

## Security requirements

- Never commit credentials, API keys, private `.env` files, or real task databases.
- Keep `.env.example` credential-free.
- Do not add unrestricted filesystem or shell tools to agents.
- Preserve explicit human approval before applying or writing generated changes.
- Enforce or extend configurable call and token limits rather than bypassing them.
- Handle provider failures and rate limits with typed errors.
- Redact or avoid logging secrets and sensitive task content.

## Documentation

- Update `README.md` when commands, providers, configuration, or public behavior change.
- Distinguish implemented functionality from planned capabilities.
- Add assumptions and unresolved technical decisions to project documentation.
- Preserve Apache License 2.0 and its attribution.

## Dependencies

- Use minimal dependencies.
- Keep provider SDK dependencies optional unless core functionality requires them.
- Evaluate security and license implications of new dependencies before adding them.
- Do not add paid APIs or secrets to the automated test suite.

## Git and pull requests

- Never commit or push directly to `main`.
- Create a focused branch for each change.
- Use concise commits and include the required Copilot co-author trailer when applicable.
- Open a pull request for human review; do not merge automatically.
- PR summaries must include architectural decisions, setup instructions, test results, known limitations, security considerations, and next milestones.
- Report actual test output; never fabricate validation results.

## Human approval

ForgeMesh is not an autonomous code-execution framework. Provider responses may be proposals or recommendations only. A human must approve the workflow result before the CLI writes an output file or a developer applies changes outside ForgeMesh.
```

## `README.md`

```markdown
# ForgeMesh

**Open-source, model-agnostic AI agent orchestration for independent developers and small teams.**

## Overview

ForgeMesh is an early-stage open-source framework designed to coordinate specialized AI agents within a unified software development environment.

The project aims to make advanced AI-assisted development accessible without requiring expensive infrastructure or dependence on a single AI provider.

## Mission

Democratize AI-powered software development by combining local and cloud-based intelligence, persistent memory, transparent automation, and human oversight.

## Planned Features

- Persistent project memory beyond task and event history
- Intelligent fallback routing
- Cloud providers beyond OpenAI
- OpenAI-compatible provider integration
- Agent permissions and sandboxing extensions
- Visual supervision dashboard
- Distributed agent execution

## Implemented in v0.1.0

- Sequential Planner, Developer, and Reviewer orchestration
- Provider abstraction with Mock, OpenAI, and Ollama implementations
- TOML and environment-based provider/model routing
- SQLite persistence for tasks, agent events, and token usage
- Configurable agent-call and completion-token limits
- Human approval callback and CLI approval prompt
- Text-only Developer proposals; generated changes are never executed automatically
- Structured JSON logging and typed error handling
- CLI package entry point and zero-cost mock workflow
- Pytest coverage and GitHub Actions CI

The mock provider and the CLI require no API key or paid service.

## Installation

ForgeMesh requires Python 3.12 or newer.

```bash
git clone https://github.com/AAA-J/forgemesh.git
cd forgemesh
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[test]"
```

To enable the OpenAI provider:

```bash
python -m pip install -e ".[openai,test]"
```

## Configuration

Copy `.env.example` for reference:

```bash
cp .env.example .env
```

ForgeMesh does not load `.env` files automatically; export the values in your shell or let your process manager provide them.

Provider routing can also be configured in TOML:

```toml
provider = "mock"
model = "mock"
database = "forgemesh.db"
max_agent_calls = 3
output_token_budget = 2048
max_tokens_per_call = 1024

[routing.planner]
provider = "ollama"
model = "llama3.2"

[routing.developer]
provider = "mock"
model = "mock"

[routing.reviewer]
provider = "mock"
model = "mock"
```

CLI options override environment and configuration values. Supported providers are `mock`, `openai`, and `ollama`.

## CLI usage

Run an interactive mock workflow:

```bash
forgemesh run "Create a Python function that validates an email address" --provider mock
```

Route the agents through Ollama:

```bash
export OLLAMA_HOST=http://localhost:11434
forgemesh run "Draft a release checklist" \
  --provider ollama \
  --model llama3.2 \
  --database forgemesh.db
```

Use OpenAI with an API key supplied by the environment:

```bash
export OPENAI_API_KEY="..."
forgemesh run "Review a small data-processing script" \
  --provider openai \
  --model gpt-4o-mini
```

An approved Developer proposal can be written to a new file, but only after an explicit `yes` response:

```bash
forgemesh run "Draft a configuration template" \
  --provider mock \
  --output proposal.txt
```

The CLI rejects overwriting an existing output file and never executes generated text.

## Mock provider demonstration

```bash
forgemesh run "Add input validation to a sample command" --provider mock --database demo.sqlite
```

The mock provider performs no network requests and deterministic responses let the complete Planner → Developer → Reviewer flow be demonstrated and tested without API credentials.

## Automated testing

```bash
python -m pip install -e ".[test]"
python -m pytest
```

GitHub Actions runs the package test suite on supported Python versions from `.github/workflows/ci.yml`.

## Known limitations

- OpenAI integration requires the optional `openai` dependency and a valid API key.
- Ollama must be installed and running for Ollama provider calls.
- Agents produce text proposals only; ForgeMesh does not access the filesystem or execute shell commands.
- Approval currently occurs in the CLI callback; no web dashboard or remote approval service is included.
- Mock token counts are estimated; provider-reported usage is retained when available.
- No retry backoff, response caching, fallback routing, or context compaction is implemented in v0.1.0.
- SQLite is a local task-history store, not a distributed or replicated memory system.

## Planned Model Integrations

| Provider | Deployment |
|----------|------------|
| OpenAI | Cloud |
| Anthropic | Cloud |
| Google Gemini | Cloud |
| Ollama | Local |
| OpenAI-compatible providers | Local / Cloud |

## Architecture

```mermaid
flowchart TD
    A[Human Supervisor] --> B[ForgeMesh Orchestrator]
    B --> C[Planner Agent]
    B --> D[Coding Agent]
    B --> E[Testing Agent]
    B --> F[Review Agent]
    C --> G[Shared Memory]
    D --> G
    E --> G
    F --> G
    C --> H[Model Router]
    D --> H
    E --> H
    F --> H
    H --> I[Local Models]
    H --> J[Cloud Models]
```

*Proposed architecture subject to development and testing.*

## Initial Use Case

Independent game development will serve as the initial testing environment for ForgeMesh, evaluating complex workflows involving programming, creative design, testing, documentation, and project management.

The underlying architecture will remain applicable to general software development.

## Development Roadmap

### Phase 1 — Foundation

- [ ] Core orchestration engine
- [ ] Agent registration
- [ ] OpenAI API integration
- [ ] Local model integration
- [ ] Basic task execution

### Phase 2 — Intelligence

- [ ] Persistent memory
- [ ] Intelligent model routing
- [ ] Multi-agent collaboration
- [ ] Context management

### Phase 3 — Reliability

- [ ] Automated testing
- [ ] Security and permission controls
- [ ] Human approval workflows
- [ ] Performance benchmarks
- [ ] Token and cost optimization

### Phase 4 — Accessibility

- [ ] Visual management dashboard
- [ ] Developer documentation
- [ ] Plugin ecosystem
- [ ] Community contributions

## Design Principles

- **Model agnostic:** Avoid dependence on a single AI provider.
- **Local-first:** Utilize local computing resources whenever practical.
- **Human oversight:** Maintain meaningful human control over autonomous workflows.
- **Transparency:** Provide visibility into agent decisions, actions, and costs.
- **Modularity:** Enable developers to extend and customize the framework.
- **Security:** Apply least-privilege principles to agent permissions.
- **Accessibility:** Reduce financial and technical barriers to AI-assisted development.

## Project Status

ForgeMesh v0.1.0 provides the implemented foundation described above. Additional features in this document and roadmap remain planned.

## Contributing

ForgeMesh welcomes community feedback, technical discussions, and future open-source contributions.

Contribution guidelines will be published as the project develops.

## License

Licensed under the [Apache License 2.0](LICENSE).
```

## Actual Test Execution Results

The following output was captured by executing `.venv/bin/python -m pytest` from the repository root on Python 3.12.3:

```text
============================= test session starts ==============================
platform linux -- Python 3.12.3, pytest-9.2.0, pluggy-1.7.0
rootdir: /workspaces/forgemesh/AAA-J/forgemesh
configfile: pyproject.toml
testpaths: tests
collected 12 items

tests/test_cli.py ..                                                     [ 16%]
tests/test_orchestrator.py .....                                         [ 58%]
tests/test_providers.py ....                                             [ 91%]
tests/test_routing.py .                                                  [100%]

============================== 12 passed in 0.31s ==============================
```

## Known Limitations and Unresolved Issues

- OpenAI integration uses the official `openai` package but was not exercised against a live API or paid account in this environment.
- Ollama HTTP integration was unit-tested with mocked responses but was not exercised against a live Ollama service.
- Automated tests use the Mock provider and local doubles; they require no API credentials or network access.
- Generated agent output is text-only. ForgeMesh does not execute code or expose shell/filesystem tools.
- The CLI approval callback is interactive only; there is no remote, multi-user, or persistent approval workflow.
- `--output` creates a single text file only after approval and rejects existing files. It does not apply patches or modify source control.
- Mock-provider token counts are estimated; OpenAI and Ollama usage depends on provider response fields.
- The configured output-token budget counts provider-reported or mock-calculated output tokens, but input/context limits are not globally enforced.
- No provider retries, exponential backoff, response caching, fallback routing, context compaction, or cost calculation are implemented.
- SQLite stores local task history and agent events only; it is not distributed, replicated, encrypted at rest, or treated as a memory/search system.
- The package has no live provider integration tests because those require external services and credentials.
- The `.env` file is deliberately not loaded automatically; users must export environment variables or use a process manager.
- ValueError handling in `main()` is incomplete for an empty CLI task: the orchestrator raises `ValueError("Task must not be empty")`, while `main()` currently catches only `ForgeMeshError` and `OSError`.
- No application-level redaction policy is implemented for sensitive task text stored in SQLite or written to logs.
- No formal threat model or provider data-retention analysis is included in v0.1.0.
- The project does not implement web dashboards, distributed execution, Kubernetes, advanced vector databases, or fully autonomous code execution.
