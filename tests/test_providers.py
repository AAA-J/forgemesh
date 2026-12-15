import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler

import pytest

from forgemesh.errors import (
    ConfigurationError,
    ProviderError,
    ProviderRateLimitError,
)
from forgemesh.providers.ollama import OllamaProvider
from forgemesh.providers.openai import OpenAIProvider


class APIError(Exception):
    pass


class RateLimitError(APIError):
    pass


class AuthenticationError(APIError):
    pass


class APITimeoutError(APIError):
    pass


def install_openai_stub(monkeypatch, *, chat_result=None, response_result=None, error=None):
    created = {}

    class OpenAI:
        def __init__(self, **kwargs):
            created["kwargs"] = kwargs
            self.chat = SimpleNamespace(
                completions=SimpleNamespace(create=self.chat_create)
            )
            self.responses = SimpleNamespace(create=self.response_create)

        def chat_create(self, **kwargs):
            created["chat_request"] = kwargs
            if error:
                raise error
            return chat_result

        def response_create(self, **kwargs):
            created["response_request"] = kwargs
            if error:
                raise error
            return response_result

    module = ModuleType("openai")
    module.OpenAI = OpenAI
    module.APIError = APIError
    module.RateLimitError = RateLimitError
    monkeypatch.setitem(sys.modules, "openai", module)
    return created


def chat_result(content="hello", usage=None, choices=True):
    choice_list = (
        [SimpleNamespace(message=SimpleNamespace(content=content))]
        if choices else []
    )
    return SimpleNamespace(
        choices=choice_list,
        usage=usage,
    )


def test_openai_provider_requires_key():
    with pytest.raises(ConfigurationError, match="OPENAI_API_KEY"):
        OpenAIProvider()


def test_openai_missing_optional_sdk_has_install_instruction(monkeypatch):
    monkeypatch.setitem(sys.modules, "openai", None)
    with pytest.raises(ConfigurationError, match="forgemesh\\[openai\\]"):
        OpenAIProvider("test-key")


def test_openai_chat_success_with_usage_timeout_and_retries(monkeypatch):
    result = chat_result(
        usage=SimpleNamespace(prompt_tokens=7, completion_tokens=4)
    )
    created = install_openai_stub(monkeypatch, chat_result=result)
    provider = OpenAIProvider(
        "test-key", timeout=12, max_retries=2
    )
    completion = provider.complete(
        system_prompt="system",
        user_prompt="user",
        model="gpt-4o-mini",
        max_tokens=50,
    )
    assert completion.content == "hello"
    assert (completion.input_tokens, completion.output_tokens) == (7, 4)
    assert created["kwargs"] == {
        "api_key": "test-key",
        "timeout": 12,
        "max_retries": 2,
    }
    assert created["chat_request"]["max_tokens"] == 50
    assert created["chat_request"]["store"] is False


@pytest.mark.parametrize(
    ("model", "expected_parameter"),
    [
        ("gpt-4o-mini", "max_tokens"),
        ("o3-mini", "max_completion_tokens"),
        ("gpt-5", "max_completion_tokens"),
    ],
)
def test_openai_selects_model_compatible_completion_parameter(
    monkeypatch, model, expected_parameter
):
    created = install_openai_stub(monkeypatch, chat_result=chat_result())
    OpenAIProvider("test-key").complete(
        system_prompt="s",
        user_prompt="u",
        model=model,
        max_tokens=8,
    )
    assert created["chat_request"][expected_parameter] == 8


def test_openai_explicit_token_parameter_overrides_model_default(monkeypatch):
    created = install_openai_stub(monkeypatch, chat_result=chat_result())
    OpenAIProvider(
        "test-key", completion_token_parameter="max_completion_tokens"
    ).complete(
        system_prompt="s",
        user_prompt="u",
        model="gpt-4o-mini",
        max_tokens=8,
    )
    assert created["chat_request"]["max_completion_tokens"] == 8


def test_openai_accepts_missing_usage(monkeypatch):
    install_openai_stub(monkeypatch, chat_result=chat_result(usage=None))
    completion = OpenAIProvider("test-key").complete(
        system_prompt="s",
        user_prompt="u",
        model="gpt-4o-mini",
        max_tokens=8,
    )
    assert completion.content == "hello"
    assert completion.input_tokens is None
    assert completion.output_tokens is None


@pytest.mark.parametrize(
    "error",
    [
        AuthenticationError("unauthorized"),
        APITimeoutError("secret-ish timeout details"),
    ],
)
def test_openai_maps_auth_and_timeout_failures_without_leaking_details(
    monkeypatch, error
):
    install_openai_stub(monkeypatch, error=error)
    with pytest.raises(ProviderError) as raised:
        OpenAIProvider("test-key").complete(
            system_prompt="s",
            user_prompt="u",
            model="gpt-4o-mini",
            max_tokens=8,
        )
    assert "secret-ish" not in str(raised.value)


def test_openai_maps_rate_limit(monkeypatch):
    install_openai_stub(monkeypatch, error=RateLimitError("slow down"))
    with pytest.raises(ProviderRateLimitError):
        OpenAIProvider("test-key").complete(
            system_prompt="s",
            user_prompt="u",
            model="gpt-4o-mini",
            max_tokens=8,
        )


@pytest.mark.parametrize(
    "result",
    [
        chat_result(choices=False),
        chat_result(content=None),
        SimpleNamespace(choices=None, usage=None),
        SimpleNamespace(choices=[SimpleNamespace()], usage=None),
    ],
)
def test_openai_rejects_malformed_responses(monkeypatch, result):
    install_openai_stub(monkeypatch, chat_result=result)
    with pytest.raises(ProviderError):
        OpenAIProvider("test-key").complete(
            system_prompt="s",
            user_prompt="u",
            model="gpt-4o-mini",
            max_tokens=8,
        )


@pytest.mark.parametrize(
    "usage",
    [
        SimpleNamespace(prompt_tokens=-1, completion_tokens=1),
        SimpleNamespace(prompt_tokens=True, completion_tokens=1),
        SimpleNamespace(prompt_tokens="3", completion_tokens=1),
    ],
)
def test_openai_rejects_malformed_usage(monkeypatch, usage):
    install_openai_stub(monkeypatch, chat_result=chat_result(usage=usage))
    with pytest.raises(ProviderError, match="invalid token usage"):
        OpenAIProvider("test-key").complete(
            system_prompt="s",
            user_prompt="u",
            model="gpt-4o-mini",
            max_tokens=8,
        )


def test_openai_responses_api_success(monkeypatch):
    response = SimpleNamespace(
        output_text="response text",
        usage=SimpleNamespace(input_tokens=9, output_tokens=5),
    )
    created = install_openai_stub(monkeypatch, response_result=response)
    completion = OpenAIProvider("test-key", api="responses").complete(
        system_prompt="system",
        user_prompt="user",
        model="gpt-4.1",
        max_tokens=17,
    )
    assert completion.content == "response text"
    assert (completion.input_tokens, completion.output_tokens) == (9, 5)
    assert created["response_request"] == {
        "model": "gpt-4.1",
        "instructions": "system",
        "input": "user",
        "max_output_tokens": 17,
        "store": False,
    }


def test_official_openai_sdk_uses_mock_http_transport():
    openai = pytest.importorskip("openai")
    try:
        import httpx
    except ImportError:
        httpx = pytest.importorskip("httpx2")
    requests = []

    def respond(request):
        requests.append(request)
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-mock",
                "object": "chat.completion",
                "created": 0,
                "model": "gpt-4o-mini",
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": "mocked"},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {
                    "prompt_tokens": 6,
                    "completion_tokens": 2,
                    "total_tokens": 8,
                },
            },
        )

    provider = OpenAIProvider("test-key", max_retries=0)
    provider._client = openai.OpenAI(
        api_key="test-key",
        max_retries=0,
        http_client=httpx.Client(transport=httpx.MockTransport(respond)),
    )
    completion = provider.complete(
        system_prompt="system",
        user_prompt="user",
        model="gpt-4o-mini",
        max_tokens=8,
    )
    assert completion.content == "mocked"
    assert (completion.input_tokens, completion.output_tokens) == (6, 2)
    assert requests[0].url.path.endswith("/chat/completions")
    assert json.loads(requests[0].content)["store"] is False


def test_official_openai_responses_api_uses_mock_transport():
    openai = pytest.importorskip("openai")
    try:
        import httpx
    except ImportError:
        httpx = pytest.importorskip("httpx2")

    def respond(request):
        assert request.url.path.endswith("/responses")
        assert json.loads(request.content)["store"] is False
        return httpx.Response(
            200,
            json={
                "id": "resp_mock",
                "object": "response",
                "created_at": 0,
                "status": "completed",
                "model": "gpt-4.1",
                "output": [
                    {
                        "id": "msg_mock",
                        "type": "message",
                        "status": "completed",
                        "role": "assistant",
                        "content": [
                            {
                                "type": "output_text",
                                "text": "responses mocked",
                                "annotations": [],
                            }
                        ],
                    }
                ],
                "usage": {
                    "input_tokens": 3,
                    "output_tokens": 2,
                    "total_tokens": 5,
                    "input_tokens_details": {"cached_tokens": 0},
                    "output_tokens_details": {"reasoning_tokens": 0},
                },
            },
        )

    provider = OpenAIProvider("test-key", api="responses", max_retries=0)
    provider._client = openai.OpenAI(
        api_key="test-key",
        max_retries=0,
        http_client=httpx.Client(transport=httpx.MockTransport(respond)),
    )
    completion = provider.complete(
        system_prompt="system",
        user_prompt="user",
        model="gpt-4.1",
        max_tokens=8,
    )
    assert completion.content == "responses mocked"
    assert (completion.input_tokens, completion.output_tokens) == (3, 2)


def test_openai_responses_api_handles_missing_usage_and_malformed_payload(monkeypatch):
    install_openai_stub(
        monkeypatch, response_result=SimpleNamespace(output_text="response", usage=None)
    )
    completion = OpenAIProvider("key", api="responses").complete(
        system_prompt="s",
        user_prompt="u",
        model="gpt-4.1",
        max_tokens=8,
    )
    assert completion.input_tokens is None
    assert completion.output_tokens is None

    install_openai_stub(
        monkeypatch, response_result=SimpleNamespace(output_text=None, usage=None)
    )
    with pytest.raises(ProviderError, match="empty completion"):
        OpenAIProvider("key", api="responses").complete(
            system_prompt="s",
            user_prompt="u",
            model="gpt-4.1",
            max_tokens=8,
        )


def test_openai_rejects_invalid_constructor_settings():
    with pytest.raises(ConfigurationError):
        OpenAIProvider("key", timeout=0)
    with pytest.raises(ConfigurationError):
        OpenAIProvider("key", max_retries=-1)
    with pytest.raises(ConfigurationError):
        OpenAIProvider("key", api="unknown")
    with pytest.raises(ConfigurationError):
        OpenAIProvider("key", completion_token_parameter="unknown")
    with pytest.raises(ConfigurationError):
        OpenAIProvider("key", timeout=float("nan"))
    with pytest.raises(ConfigurationError):
        OpenAIProvider("key", max_retries=True)
    with pytest.raises(ConfigurationError):
        OpenAIProvider("key", api=[])
    with pytest.raises(ConfigurationError):
        OpenAIProvider("key", completion_token_parameter=[])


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

    opener = SimpleNamespace(open=Mock(return_value=Response()))
    with patch("forgemesh.providers.ollama.build_opener", return_value=opener):
        result = OllamaProvider().complete(
            system_prompt="system",
            user_prompt="user",
            model="local-model",
            max_tokens=20,
        )
    assert result.content == "hello"
    assert (result.input_tokens, result.output_tokens) == (4, 2)


def test_ollama_maps_http_rate_limit():
    error = HTTPError("http://localhost", 429, "busy", {}, None)
    opener = SimpleNamespace(open=Mock(side_effect=error))
    with patch("forgemesh.providers.ollama.build_opener", return_value=opener):
        with pytest.raises(ProviderRateLimitError):
            OllamaProvider().complete(
                system_prompt="s",
                user_prompt="u",
                model="local",
                max_tokens=5,
            )


def test_ollama_maps_other_http_and_connection_failures():
    for error in (
        HTTPError("http://localhost", 500, "error", {}, None),
        URLError("offline"),
        TimeoutError("timed out"),
    ):
        opener = SimpleNamespace(open=Mock(side_effect=error))
        with patch("forgemesh.providers.ollama.build_opener", return_value=opener):
            with pytest.raises(ProviderError):
                OllamaProvider().complete(
                    system_prompt="s",
                    user_prompt="u",
                    model="local",
                    max_tokens=5,
                )


def test_ollama_rejects_invalid_json_and_usage():
    class Response:
        def __init__(self, body):
            self.body = body

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def read(self):
            return self.body

    for body, message in (
        (b"not-json", "invalid JSON"),
        (b'{"message":{"content":"hi"},"eval_count":-1}', "invalid token usage"),
        (b'{"unexpected":true}', "invalid completion"),
        (b"[]", "invalid completion"),
    ):
        opener = SimpleNamespace(open=Mock(return_value=Response(body)))
        with patch("forgemesh.providers.ollama.build_opener", return_value=opener):
            with pytest.raises(ProviderError, match=message):
                OllamaProvider().complete(
                    system_prompt="s",
                    user_prompt="u",
                    model="local",
                    max_tokens=5,
                )


def _start_local_server(handler_type):
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler_type)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def _stop_local_server(server, thread):
    server.shutdown()
    thread.join(timeout=2)
    server.server_close()


def test_ollama_does_not_follow_redirects():
    class RedirectHandler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.server.request_paths.append(self.path)
            self.send_response(302)
            self.send_header("Location", "/redirect-target")
            self.end_headers()

        def log_message(self, format, *args):
            return

    server, thread = _start_local_server(RedirectHandler)
    server.request_paths = []
    provider = OllamaProvider(
        host=f"http://127.0.0.1:{server.server_port}",
        privacy_policy="local_only",
    )
    try:
        with pytest.raises(ProviderError, match="HTTP 302"):
            provider.complete(
                system_prompt="s",
                user_prompt="u",
                model="local",
                max_tokens=5,
            )
        assert server.request_paths == ["/api/chat"]
    finally:
        _stop_local_server(server, thread)


def test_ollama_local_only_bypasses_environment_proxies(monkeypatch):
    class CompletionHandler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.server.request_paths.append(self.path)
            payload = json.dumps(
                {"message": {"content": "local"}, "prompt_eval_count": 1, "eval_count": 1}
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format, *args):
            return

    server, thread = _start_local_server(CompletionHandler)
    server.request_paths = []
    for key in (
        "HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy",
        "ALL_PROXY", "all_proxy",
    ):
        monkeypatch.setenv(key, "http://127.0.0.1:1")
    monkeypatch.setenv("NO_PROXY", "")
    monkeypatch.setenv("no_proxy", "")
    provider = OllamaProvider(
        host=f"http://127.0.0.1:{server.server_port}",
        privacy_policy="local_only",
    )
    try:
        completion = provider.complete(
            system_prompt="s",
            user_prompt="u",
            model="local",
            max_tokens=5,
        )
        assert completion.content == "local"
        assert server.request_paths == ["/api/chat"]
    finally:
        _stop_local_server(server, thread)


@pytest.mark.parametrize(
    "host",
    [
        "https://remote.example",
        "http://user:password@localhost:11434",
        "http://[",
    ],
)
def test_ollama_local_only_rejects_nonlocal_or_credentialed_hosts(host):
    with pytest.raises(ConfigurationError):
        OllamaProvider(host=host, privacy_policy="local_only")


@pytest.mark.parametrize("policy", ["invalid", []])
def test_ollama_rejects_invalid_privacy_policy(policy):
    with pytest.raises(ConfigurationError, match="privacy policy"):
        OllamaProvider(privacy_policy=policy)


def test_ollama_cloud_allowed_uses_configured_transport():
    provider = OllamaProvider(
        host="https://ollama.example:11434",
        privacy_policy="cloud_allowed",
    )
    assert provider._url == "https://ollama.example:11434/api/chat"
