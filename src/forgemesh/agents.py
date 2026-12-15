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
