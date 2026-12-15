import pytest

from forgemesh.errors import ConfigurationError
from forgemesh.models import ModelPricing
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


def test_loads_limits_privacy_openai_and_pricing_settings(tmp_path):
    config_path = tmp_path / "forgemesh.toml"
    config_path.write_text(
        """
provider = "openai"
model = "gpt-4o-mini"
privacy_policy = "cloud_allowed"
input_token_limit = 5000
total_token_budget = 6000

[openai]
timeout = 3.5
max_retries = 2
api = "responses"
completion_token_parameter = "max_completion_tokens"

[pricing."gpt-4o-mini"]
input_per_million = 0.15
output_per_million = 0.6
""",
        encoding="utf-8",
    )
    config = load_config(config_path)
    assert config.input_token_limit == 5000
    assert config.total_token_budget == 6000
    assert config.privacy_policy == "cloud_allowed"
    assert config.openai_timeout == 3.5
    assert config.openai_max_retries == 2
    assert config.openai_api == "responses"
    assert config.pricing["gpt-4o-mini"] == ModelPricing(0.15, 0.6)


@pytest.mark.parametrize(
    "contents",
    [
        "max_agent_calls = true",
        "privacy_policy = 'remote'",
        "openai_timeout = 10",
        "routing = []",
        "max_tokens_per_call = 1.5",
        "[openai]\nmax_retries = -1",
        "[pricing.model]\ninput_per_million = -1\noutput_per_million = 2",
        "[routing.unknown]\nprovider = 'mock'\nmodel = 'mock'",
        "api_key = 'do-not-accept-secrets'",
    ],
)
def test_rejects_malformed_or_unknown_config_values(tmp_path, contents):
    config_path = tmp_path / "bad.toml"
    config_path.write_text(contents, encoding="utf-8")
    with pytest.raises(ConfigurationError):
        load_config(config_path)


def test_rejects_openai_in_local_only_mode_and_remote_ollama(tmp_path, monkeypatch):
    config_path = tmp_path / "cloud.toml"
    config_path.write_text('provider = "openai"\nmodel = "gpt-4o-mini"', encoding="utf-8")
    with pytest.raises(ConfigurationError, match="local_only"):
        load_config(config_path)

    config_path.write_text(
        'provider = "ollama"\nmodel = "local"\nollama_host = "https://example.test"',
        encoding="utf-8",
    )
    with pytest.raises(ConfigurationError, match="loopback"):
        load_config(config_path)


def test_privacy_policy_environment_is_used_but_cli_override_wins(monkeypatch):
    monkeypatch.setenv("FORGEMESH_PROVIDER", "mock")
    monkeypatch.setenv("FORGEMESH_PRIVACY_POLICY", "cloud_allowed")
    config = load_config()
    assert config.privacy_policy == "cloud_allowed"
    assert load_config(privacy_policy="local_only").privacy_policy == "local_only"


def test_config_repr_never_includes_api_key(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sensitive-test-value")
    monkeypatch.setenv("OLLAMA_HOST", "http://localhost:11434")
    config = load_config(privacy_policy="cloud_allowed")
    assert "sensitive-test-value" not in repr(config)
    assert "host-secret" not in repr(config)


def test_ollama_host_rejects_embedded_credentials(tmp_path):
    config_path = tmp_path / "host.toml"
    config_path.write_text(
        'ollama_host = "http://user:password@localhost:11434"',
        encoding="utf-8",
    )
    with pytest.raises(ConfigurationError, match="without embedded credentials"):
        load_config(config_path)


def test_local_only_accepts_loopback_ollama_host(tmp_path):
    config_path = tmp_path / "local.toml"
    config_path.write_text(
        'provider = "ollama"\nmodel = "local"\n'
        'ollama_host = "http://127.0.0.1:11434"',
        encoding="utf-8",
    )
    config = load_config(config_path)
    assert config.routes["planner"].provider == "ollama"


def test_invalid_ollama_url_is_reported(tmp_path):
    config_path = tmp_path / "bad-host.toml"
    config_path.write_text('ollama_host = "http://["', encoding="utf-8")
    with pytest.raises(ConfigurationError, match="Invalid Ollama host URL"):
        load_config(config_path)


def test_config_file_errors_are_reported(tmp_path):
    with pytest.raises(ConfigurationError, match="Could not read"):
        load_config(tmp_path / "missing.toml")
    malformed = tmp_path / "malformed.toml"
    malformed.write_text("provider = [", encoding="utf-8")
    with pytest.raises(ConfigurationError, match="Invalid TOML"):
        load_config(malformed)


@pytest.mark.parametrize(
    "contents",
    [
        "provider = 'not-a-provider'",
        "[routing.planner]\nmodel = 'local'\nextra = 'bad'",
        "[openai]\nextra = 1",
        "[openai]\ntimeout = 0",
        "[openai]\ntimeout = '60'",
        "[openai]\ntimeout = inf",
        "[openai]\napi = 'legacy'",
        "[openai]\ncompletion_token_parameter = 'max_new_tokens'",
        "[pricing.model]\ninput_per_million = 1",
        "[pricing.model]\ninput_per_million = 'free'\noutput_per_million = 2",
        "model = ''",
    ],
)
def test_rejects_remaining_malformed_config_options(tmp_path, contents):
    config_path = tmp_path / "bad.toml"
    config_path.write_text(contents, encoding="utf-8")
    with pytest.raises(ConfigurationError):
        load_config(config_path)


def test_cli_overrides_config_limits_and_model(tmp_path):
    config_path = tmp_path / "forgemesh.toml"
    config_path.write_text(
        'provider = "mock"\nmodel = "baseline"\n',
        encoding="utf-8",
    )
    config = load_config(
        config_path,
        provider_override="mock",
        model_override="override",
        max_agent_calls=4,
        output_token_budget=99,
        input_token_limit=101,
        total_token_budget=202,
    )
    assert {route.model for route in config.routes.values()} == {"override"}
    assert config.max_agent_calls == 4
    assert config.output_token_budget == 99
    assert config.input_token_limit == 101
    assert config.total_token_budget == 202
