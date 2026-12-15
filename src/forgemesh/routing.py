"""TOML and environment based model routing."""

import math
import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable
from urllib.parse import urlparse

from forgemesh.errors import ConfigurationError
from forgemesh.models import ModelPricing, Role, Route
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
    openai_api_key: str | None = field(repr=False)
    ollama_host: str = field(repr=False)
    input_token_limit: int = 32768
    total_token_budget: int = 65536
    privacy_policy: str = "local_only"
    openai_timeout: float = 60.0
    openai_max_retries: int = 0
    openai_api: str = "chat_completions"
    openai_completion_token_parameter: str = "auto"
    pricing: dict[str, ModelPricing] = field(default_factory=dict)


def load_config(
    path: str | Path | None = None,
    *,
    provider_override: str | None = None,
    model_override: str | None = None,
    database_override: str | None = None,
    max_agent_calls: int | None = None,
    output_token_budget: int | None = None,
    input_token_limit: int | None = None,
    total_token_budget: int | None = None,
    privacy_policy: str | None = None,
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

    allowed_keys = {
        "provider", "model", "database", "max_agent_calls",
        "output_token_budget", "input_token_limit", "total_token_budget",
        "max_tokens_per_call", "privacy_policy", "ollama_host", "openai",
        "routing", "pricing",
    }
    _require_mapping(data, "configuration")
    unknown = set(data) - allowed_keys
    if unknown:
        raise ConfigurationError(f"Unknown configuration key: {sorted(unknown)[0]}")

    base_provider = os.getenv("FORGEMESH_PROVIDER", data.get("provider", "mock"))
    base_model = os.getenv("FORGEMESH_MODEL", data.get("model", "mock"))
    _require_string(base_provider, "provider")
    _require_string(base_model, "model")
    if provider_override is not None:
        base_provider = provider_override
    if model_override is not None:
        base_model = model_override
    _require_string(base_provider, "provider")
    _require_string(base_model, "model")
    routing = data.get("routing", {})
    _require_mapping(routing, "routing")
    unknown_roles = set(routing) - set(ROLES)
    if unknown_roles:
        raise ConfigurationError(f"Unknown routing role: {sorted(unknown_roles)[0]}")
    routes: dict[Role, Route] = {}
    for role in ROLES:
        role_data = routing.get(role, {})
        _require_mapping(role_data, f"routing.{role}")
        unknown_route = set(role_data) - {"provider", "model"}
        if unknown_route:
            raise ConfigurationError(
                f"Unknown routing.{role} key: {sorted(unknown_route)[0]}"
            )
        route_provider = role_data.get("provider", base_provider)
        route_model = role_data.get("model", base_model)
        _require_string(route_provider, f"routing.{role}.provider")
        _require_string(route_model, f"routing.{role}.model")
        selected_provider = (
            provider_override if provider_override is not None else route_provider
        )
        selected_model = model_override if model_override is not None else route_model
        _require_string(selected_provider, f"routing.{role}.provider")
        _require_string(selected_model, f"routing.{role}.model")
        routes[role] = Route(provider=selected_provider, model=selected_model)
        if routes[role].provider not in {"mock", "openai", "ollama"}:
            raise ConfigurationError(
                f"Unsupported provider for {role}: {routes[role].provider}"
            )

    configured_calls = _override(max_agent_calls, data, "max_agent_calls", 3)
    configured_budget = _override(
        output_token_budget, data, "output_token_budget", 2048
    )
    configured_input_limit = _override(
        input_token_limit, data, "input_token_limit", 32768
    )
    configured_total_budget = _override(
        total_token_budget, data, "total_token_budget", 65536
    )
    configured_per_call = data.get("max_tokens_per_call", 1024)
    for key, value in (
        ("max_agent_calls", configured_calls),
        ("output_token_budget", configured_budget),
        ("input_token_limit", configured_input_limit),
        ("total_token_budget", configured_total_budget),
        ("max_tokens_per_call", configured_per_call),
    ):
        _require_positive_int(value, key)

    policy = privacy_policy
    if policy is None:
        policy = os.getenv(
            "FORGEMESH_PRIVACY_POLICY", data.get("privacy_policy", "local_only")
        )
    _require_string(policy, "privacy_policy")
    if policy not in {"local_only", "cloud_allowed"}:
        raise ConfigurationError("privacy_policy must be local_only or cloud_allowed")
    openai_settings = data.get("openai", {})
    _require_mapping(openai_settings, "openai")
    unknown_openai = set(openai_settings) - {
        "timeout", "max_retries", "api", "completion_token_parameter"
    }
    if unknown_openai:
        raise ConfigurationError(
            f"Unknown openai setting: {sorted(unknown_openai)[0]}"
        )
    timeout = openai_settings.get("timeout", 60.0)
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
        raise ConfigurationError("openai.timeout must be a positive number")
    if not math.isfinite(timeout) or timeout <= 0:
        raise ConfigurationError("openai.timeout must be a positive number")
    retries = openai_settings.get("max_retries", 0)
    _require_nonnegative_int(retries, "openai.max_retries")
    api = openai_settings.get("api", "chat_completions")
    _require_string(api, "openai.api")
    if api not in {"chat_completions", "responses"}:
        raise ConfigurationError("openai.api must be chat_completions or responses")
    token_parameter = openai_settings.get("completion_token_parameter", "auto")
    _require_string(token_parameter, "openai.completion_token_parameter")
    if token_parameter not in {
        "auto", "max_tokens", "max_completion_tokens"
    }:
        raise ConfigurationError("Invalid openai.completion_token_parameter")

    pricing_data = data.get("pricing", {})
    _require_mapping(pricing_data, "pricing")
    pricing: dict[str, ModelPricing] = {}
    for model, rates in pricing_data.items():
        _require_string(model, "pricing model")
        _require_mapping(rates, f"pricing.{model}")
        if set(rates) != {"input_per_million", "output_per_million"}:
            raise ConfigurationError(
                f"pricing.{model} requires input_per_million and output_per_million"
            )
        input_price = _require_price(rates["input_per_million"], model)
        output_price = _require_price(rates["output_per_million"], model)
        pricing[model] = ModelPricing(input_price, output_price)

    database = (
        database_override if database_override is not None
        else os.getenv("FORGEMESH_DATABASE", data.get("database", "forgemesh.db"))
    )
    _require_string(database, "database")
    ollama_host = os.getenv(
        "OLLAMA_HOST", data.get("ollama_host", "http://localhost:11434")
    )
    _require_string(ollama_host, "ollama_host")
    try:
        parsed_ollama_host = urlparse(ollama_host)
        hostname = (parsed_ollama_host.hostname or "").lower()
        if (
            parsed_ollama_host.scheme not in {"http", "https"}
            or not hostname
            or parsed_ollama_host.username is not None
            or parsed_ollama_host.password is not None
        ):
            raise ConfigurationError(
                "ollama_host must be an HTTP(S) URL without embedded credentials"
            )
    except ValueError as exc:
        raise ConfigurationError("Invalid Ollama host URL") from exc
    if policy == "local_only":
        for role, route in routes.items():
            if route.provider == "openai":
                raise ConfigurationError(
                    f"local_only policy forbids the OpenAI route for {role}"
                )
            if route.provider == "ollama":
                if hostname not in {"localhost", "127.0.0.1", "::1"}:
                    raise ConfigurationError(
                        "local_only policy requires an Ollama loopback host"
                    )

    return AppConfig(
        routes=routes,
        database=database,
        max_agent_calls=configured_calls,
        output_token_budget=configured_budget,
        max_tokens_per_call=configured_per_call,
        openai_api_key=os.getenv("OPENAI_API_KEY"),
        ollama_host=ollama_host,
        input_token_limit=configured_input_limit,
        total_token_budget=configured_total_budget,
        privacy_policy=policy,
        openai_timeout=float(timeout),
        openai_max_retries=retries,
        openai_api=api,
        openai_completion_token_parameter=token_parameter,
        pricing=pricing,
    )


def provider_factories(config: AppConfig) -> dict[str, ProviderFactory]:
    """Return lazy constructors so unused providers need no credentials/dependencies."""
    return {
        "mock": MockProvider,
        "openai": lambda: OpenAIProvider(
            api_key=config.openai_api_key,
            timeout=config.openai_timeout,
            max_retries=config.openai_max_retries,
            api=config.openai_api,
            completion_token_parameter=config.openai_completion_token_parameter,
        ),
        "ollama": lambda: OllamaProvider(
            host=config.ollama_host,
            privacy_policy=config.privacy_policy,
        ),
    }


def _require_mapping(value: object, name: str) -> None:
    if not isinstance(value, dict):
        raise ConfigurationError(f"{name} must be a table")


def _require_string(value: object, name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ConfigurationError(f"{name} must be a non-empty string")


def _require_positive_int(value: object, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ConfigurationError(f"{name} must be a positive integer")


def _require_nonnegative_int(value: object, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ConfigurationError(f"{name} must be a non-negative integer")


def _require_price(value: object, model: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigurationError(f"pricing.{model} values must be non-negative numbers")
    if not math.isfinite(value) or value < 0:
        raise ConfigurationError(f"pricing.{model} values must be non-negative numbers")
    return float(value)


def _override(override: int | None, data: dict, key: str, default: int) -> int:
    return override if override is not None else data.get(key, default)
