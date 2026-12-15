"""OpenAI Chat Completions provider using the official Python SDK."""

from typing import Any

from forgemesh.errors import ConfigurationError, ProviderError, ProviderRateLimitError
from forgemesh.models import Completion


class OpenAIProvider:
    """Adapter for the official ``openai`` package."""

    def __init__(self, api_key: str | None = None) -> None:
        if not api_key:
            raise ConfigurationError("OPENAI_API_KEY is required for the OpenAI provider")
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise ConfigurationError(
                "Install the OpenAI extra with `pip install 'forgemesh[openai]'`"
            ) from exc
        self._client = OpenAI(api_key=api_key)

    def complete(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        model: str,
        max_tokens: int,
    ) -> Completion:
        from openai import APIError, RateLimitError

        try:
            result: Any = self._client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                max_tokens=max_tokens,
            )
        except RateLimitError as exc:
            raise ProviderRateLimitError("OpenAI rate limit reached") from exc
        except APIError as exc:
            raise ProviderError("OpenAI request failed") from exc

        if not result.choices or result.choices[0].message.content is None:
            raise ProviderError("OpenAI returned an empty completion")
        usage = result.usage
        return Completion(
            content=result.choices[0].message.content,
            input_tokens=usage.prompt_tokens if usage else None,
            output_tokens=usage.completion_tokens if usage else None,
        )
