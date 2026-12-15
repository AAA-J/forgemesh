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
