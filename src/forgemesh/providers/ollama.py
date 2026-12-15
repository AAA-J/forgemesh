"""Ollama provider using its local HTTP API and the Python standard library."""

import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import (
    BaseHandler,
    HTTPRedirectHandler,
    ProxyHandler,
    Request,
    build_opener,
)

from forgemesh.errors import ConfigurationError, ProviderError, ProviderRateLimitError
from forgemesh.models import Completion


class _NoRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, request, file, code, message, headers, new_url):
        return None


class OllamaProvider:
    """Adapter for Ollama's ``/api/chat`` endpoint."""

    def __init__(
        self,
        host: str = "http://localhost:11434",
        timeout: float = 120,
        privacy_policy: str = "local_only",
    ) -> None:
        if not isinstance(privacy_policy, str) or privacy_policy not in {
            "local_only", "cloud_allowed"
        }:
            raise ConfigurationError("Invalid Ollama privacy policy")
        try:
            parsed_host = urlparse(host)
            hostname = (parsed_host.hostname or "").lower()
            if (
                parsed_host.scheme not in {"http", "https"}
                or not hostname
                or parsed_host.username is not None
                or parsed_host.password is not None
            ):
                raise ConfigurationError(
                    "Ollama host must be an HTTP(S) URL without embedded credentials"
                )
        except ValueError as exc:
            raise ConfigurationError("Invalid Ollama host URL") from exc
        if privacy_policy == "local_only" and hostname not in {
            "localhost", "127.0.0.1", "::1"
        }:
            raise ConfigurationError("local_only policy requires an Ollama loopback host")
        self._url = f"{host.rstrip('/')}/api/chat"
        self._timeout = timeout
        handlers: list[BaseHandler] = [_NoRedirectHandler()]
        if privacy_policy == "local_only":
            handlers.append(ProxyHandler({}))
        self._opener = build_opener(*handlers)

    def complete(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        model: str,
        max_tokens: int,
    ) -> Completion:
        body = json.dumps(
            {
                "model": model,
                "stream": False,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "options": {"num_predict": max_tokens},
            }
        ).encode("utf-8")
        request = Request(
            self._url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with self._opener.open(request, timeout=self._timeout) as response:
                payload = json.loads(response.read())
        except HTTPError as exc:
            if exc.code == 429:
                raise ProviderRateLimitError("Ollama rate limit reached") from exc
            raise ProviderError(f"Ollama request failed with HTTP {exc.code}") from exc
        except URLError as exc:
            raise ProviderError("Could not connect to Ollama") from exc
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ProviderError("Ollama returned invalid JSON") from exc
        except TimeoutError as exc:
            raise ProviderError("Ollama request timed out") from exc

        if not isinstance(payload, dict):
            raise ProviderError("Ollama returned an invalid completion")
        message = payload.get("message")
        if (
            not isinstance(message, dict)
            or not isinstance(message.get("content"), str)
            or not message["content"]
        ):
            raise ProviderError("Ollama returned an invalid completion")
        input_tokens = payload.get("prompt_eval_count")
        output_tokens = payload.get("eval_count")
        for value in (input_tokens, output_tokens):
            if value is not None and (
                isinstance(value, bool) or not isinstance(value, int) or value < 0
            ):
                raise ProviderError("Ollama returned invalid token usage")
        return Completion(
            content=message["content"],
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )
