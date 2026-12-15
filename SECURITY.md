# Security Policy

## Reporting a vulnerability

Please do not open a public issue for a security vulnerability. Report it privately through GitHub's security advisory workflow for this repository, or contact the maintainers through a private channel.

Include affected versions, reproduction steps, impact, and any suggested mitigation.

## Framework boundaries

ForgeMesh v0.1.0:

- Does not execute generated code or shell commands.
- Does not grant agents filesystem or network tools.
- Requires explicit CLI approval before writing a proposal to a requested output path.
- Persists task and agent text locally in SQLite.
- Does not load or transmit secrets unless a provider is explicitly configured.

## Credential handling

Never commit `.env`, API keys, tokens, credentials, or private databases. Use `.env.example` only for variable names and non-secret examples. Provider credentials should be supplied through environment variables or a secret manager.

## Operational limits

Configure `max_agent_calls`, `output_token_budget`, and `max_tokens_per_call` to bound provider activity. Provider failures and rate limits must produce visible, structured errors rather than fallback execution.
