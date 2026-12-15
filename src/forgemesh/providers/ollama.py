"""Ollama provider using its local HTTP API and the Python standard library."""

import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from forgemesh.errors import ProviderError, ProviderRateLimitError
from forgemesh.models import Completion


class OllamaProvider:
    """Adapter for Ollama's ``/api/chat`` endpoint."""

    def __init__(self, host: str = "http://localhost:11434", timeout: float = 120) -> None:
        self._url = f"{host.rstrip('/')}/api/chat"
        self._timeout = timeout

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
            with urlopen(request, timeout=self._timeout) as response:
                payload = json.loads(response.read())
        except HTTPError as exc:
            if exc.code == 429:
                raise ProviderRateLimitError("Ollama rate limit reached") from exc
            raise ProviderError(f"Ollama request failed with HTTP {exc.code}") from exc
        except URLError as exc:
            raise ProviderError("Could not connect to Ollama") from exc
        except json.JSONDecodeError as exc:
            raise ProviderError("Ollama returned invalid JSON") from exc

        message = payload.get("message")
        if not isinstance(message, dict) or not isinstance(message.get("content"), str):
            raise ProviderError("Ollama returned an invalid completion")
        return Completion(
            content=message["content"],
            input_tokens=payload.get("prompt_eval_count"),
            output_tokens=payload.get("eval_count"),
        )
