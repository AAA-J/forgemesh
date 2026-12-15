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
