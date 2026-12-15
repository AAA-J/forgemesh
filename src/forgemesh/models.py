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
class ModelPricing:
    """Configured estimate per one million input and output tokens."""

    input_per_million: float
    output_per_million: float


@dataclass(frozen=True)
class Route:
    """Provider and model selected for a particular agent role."""

    provider: str
    model: str
