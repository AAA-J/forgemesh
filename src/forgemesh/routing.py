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
