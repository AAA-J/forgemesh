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
