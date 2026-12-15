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
