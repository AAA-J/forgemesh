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
