# Security Policy

## Reporting a vulnerability

Please do not open a public issue for a security vulnerability. Report it privately through GitHub's security advisory workflow for this repository, or contact the maintainers through a private channel.

Include affected versions, reproduction steps, impact, and any suggested mitigation.

## Framework boundaries

ForgeMesh v0.1.2:

- Does not execute generated code or shell commands.
- Does not grant agents filesystem or network tools.
- Requires explicit CLI approval before writing a proposal to a requested output path.
- Persists task and agent text locally in SQLite.
- Defaults to `local_only`, blocks OpenAI routes unless `cloud_allowed` is explicitly selected, and permits Ollama only on loopback under local-only policy.
- Local-only Ollama transport disables environment-configured proxies and refuses all HTTP redirects.
- Sends `store=false` for OpenAI Chat Completions and Responses requests.
- Never includes API credentials in the application configuration representation or normal task logs.

## Data transmission and storage

The Mock provider sends no network traffic. Ollama receives the task and agent prompts at the configured `OLLAMA_HOST`; under `local_only`, that host must be loopback. OpenAI receives the task and prior agent outputs when the OpenAI route is used with `privacy_policy = "cloud_allowed"`. Do not send sensitive content unless its transmission is authorized by your organization and the provider's data terms.

OpenAI requests set `store=false` to opt out of API response storage where supported. This setting does not promise zero retention: abuse monitoring, account settings, legal requirements, and provider service terms may still apply. Review current OpenAI data controls and terms for the account in use. Local Ollama avoids cloud routing only when the configured service and host are genuinely local; ForgeMesh cannot audit host telemetry, logs, backups, or model-server behavior.

SQLite stores task text, agent outputs, approval status, usage totals, and estimated costs in plaintext. The database is local-only by default, but ForgeMesh does not encrypt it, redact it, or enforce filesystem permissions. Protect database files and backups using host-level controls. SQLite WAL, SHM, and journal files are excluded from Git by `.gitignore`.

Prompt-injection defenses are instruction-level only: task and agent outputs are labeled as untrusted content, but language models cannot be guaranteed to follow those instructions. Human review remains mandatory, and generated code is never executed.

## Credential handling

Never commit `.env`, API keys, tokens, credentials, or private databases. Use `.env.example` only for variable names and non-secret examples. Provider credentials should be supplied through environment variables or a secret manager.

## Operational limits

Configure `max_agent_calls`, `input_token_limit`, `output_token_budget`, `total_token_budget`, and `max_tokens_per_call` to bound provider activity. Input token limits use a conservative byte-count estimate when usage is missing; model-specific tokenization means precise pre-inference enforcement cannot be guaranteed. Provider failures and rate limits produce typed errors; the framework does not silently fallback to another provider.

OpenAI request timeout and SDK retry count are configurable. SDK retries may incur provider-side charges not visible to ForgeMesh, especially for failed requests without usage data. Cost output is an estimate based on operator-maintained rates, not actual billing.
