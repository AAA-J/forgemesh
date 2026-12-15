"""OpenAI Chat Completions and Responses adapters using the official SDK."""

import math
import re
from typing import Any

from forgemesh.errors import ConfigurationError, ProviderError, ProviderRateLimitError
from forgemesh.models import Completion


class OpenAIProvider:
    """Adapter for the official ``openai`` package.

    Chat Completions remains the default for compatibility. The Responses API
    can be selected explicitly where the installed SDK and model support it.
    """

    def __init__(
        self,
        api_key: str | None = None,
        *,
        timeout: float = 60,
        max_retries: int = 0,
        api: str = "chat_completions",
        completion_token_parameter: str = "auto",
    ) -> None:
        if not api_key:
            raise ConfigurationError("OPENAI_API_KEY is required for the OpenAI provider")
        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or not math.isfinite(timeout)
            or timeout <= 0
            or isinstance(max_retries, bool)
            or not isinstance(max_retries, int)
            or max_retries < 0
        ):
            raise ConfigurationError("OpenAI timeout must be positive and retries non-negative")
        if not isinstance(api, str):
            raise ConfigurationError("OpenAI API must be chat_completions or responses")
        if api not in {"chat_completions", "responses"}:
            raise ConfigurationError("OpenAI API must be chat_completions or responses")
        if not isinstance(completion_token_parameter, str):
            raise ConfigurationError("Unsupported OpenAI completion-token parameter")
        if completion_token_parameter not in {
            "auto", "max_tokens", "max_completion_tokens"
        }:
            raise ConfigurationError("Unsupported OpenAI completion-token parameter")
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise ConfigurationError(
                "Install the OpenAI extra with `pip install 'forgemesh[openai]'`"
            ) from exc
        self._client = OpenAI(
            api_key=api_key,
            timeout=timeout,
            max_retries=max_retries,
        )
        self._api = api
        self._completion_token_parameter = completion_token_parameter

    def complete(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        model: str,
        max_tokens: int,
    ) -> Completion:
        try:
            from openai import APIError, RateLimitError

            if self._api == "responses":
                result: Any = self._client.responses.create(
                    model=model,
                    instructions=system_prompt,
                    input=user_prompt,
                    max_output_tokens=max_tokens,
                    store=False,
                )
                content = result.output_text
                usage = result.usage
                input_tokens = usage.input_tokens if usage else None
                output_tokens = usage.output_tokens if usage else None
            else:
                token_parameter = self._token_parameter(model)
                result = self._client.chat.completions.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    store=False,
                    **{token_parameter: max_tokens},
                )
                if not result.choices:
                    raise ProviderError("OpenAI returned no completion choices")
                content = result.choices[0].message.content
                usage = result.usage
                input_tokens = usage.prompt_tokens if usage else None
                output_tokens = usage.completion_tokens if usage else None
        except RateLimitError as exc:
            raise ProviderRateLimitError("OpenAI rate limit reached") from exc
        except APIError as exc:
            raise ProviderError("OpenAI request failed") from exc
        except (AttributeError, IndexError, TypeError, ValueError) as exc:
            raise ProviderError("OpenAI returned a malformed completion") from exc
        except ProviderError:
            raise

        if not isinstance(content, str) or not content:
            raise ProviderError("OpenAI returned an empty completion")
        _validate_usage(input_tokens, output_tokens)
        return Completion(content, input_tokens, output_tokens)

    def _token_parameter(self, model: str) -> str:
        if self._completion_token_parameter != "auto":
            return self._completion_token_parameter
        if re.match(r"^(o[134]|gpt-5)", model, re.IGNORECASE):
            return "max_completion_tokens"
        return "max_tokens"


def _validate_usage(input_tokens: Any, output_tokens: Any) -> None:
    for value in (input_tokens, output_tokens):
        if value is not None and (
            isinstance(value, bool) or not isinstance(value, int) or value < 0
        ):
            raise ProviderError("OpenAI returned invalid token usage")
