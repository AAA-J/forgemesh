# ForgeMesh

**Open-source, model-agnostic AI agent orchestration for independent developers and small teams.**

## Overview

ForgeMesh is an early-stage open-source framework designed to coordinate specialized AI agents within a unified software development environment.

The project aims to make advanced AI-assisted development accessible without requiring expensive infrastructure or dependence on a single AI provider.

## Mission

Democratize AI-powered software development by combining local and cloud-based intelligence, persistent memory, transparent automation, and human oversight.

## Planned Features

- Persistent project memory beyond task and event history
- Intelligent fallback routing
- Cloud providers beyond OpenAI
- OpenAI-compatible provider integration
- Agent permissions and sandboxing extensions
- Visual supervision dashboard
- Distributed agent execution

## Implemented in v0.1.1

- Sequential Planner, Developer, and Reviewer orchestration
- Provider abstraction with Mock, OpenAI, and Ollama implementations
- OpenAI Chat Completions by default, with opt-in Responses API support
- TOML and environment-based provider/model routing
- SQLite persistence for tasks, agent events, and token usage
- Configurable input, output, total-token, and agent-call limits
- Manually configured per-model cost estimates
- Local-only privacy policy by default; cloud routing requires opt-in
- Human approval callback and CLI approval prompt
- Text-only Developer proposals; generated changes are never executed automatically
- Structured JSON logging and typed error handling
- CLI package entry point and zero-cost mock workflow
- Mocked provider tests and GitHub Actions CI

The mock provider and the CLI require no API key or paid service.

Task history is an audit log of task and agent activity stored in SQLite. It is not persistent project memory: ForgeMesh does not retrieve prior tasks as context for later runs.

## Installation

ForgeMesh requires Python 3.12 or newer.

```bash
git clone https://github.com/AAA-J/forgemesh.git
cd forgemesh
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[test]"
```

To enable the OpenAI provider:

```bash
python -m pip install -e ".[openai,test]"
```

## Configuration

Copy `.env.example` for reference:

```bash
cp .env.example .env
```

ForgeMesh does not load `.env` files automatically; export the values in your shell or let your process manager provide them.

Provider routing can also be configured in TOML:

```toml
provider = "mock"
model = "mock"
database = "forgemesh.db"
max_agent_calls = 3
output_token_budget = 2048
input_token_limit = 32768
total_token_budget = 65536
max_tokens_per_call = 1024
privacy_policy = "local_only"

[routing.planner]
provider = "ollama"
model = "llama3.2"

[routing.developer]
provider = "mock"
model = "mock"

[routing.reviewer]
provider = "mock"
model = "mock"
```

CLI options override environment and configuration values. Supported providers are `mock`, `openai`, and `ollama`.

### OpenAI API and privacy settings

The official OpenAI Python SDK is used. Chat Completions is the default API mode; set `openai.api = "responses"` in TOML to opt into the Responses API when supported by the installed SDK and selected model. Completion-token parameters are selected by model family in `auto` mode, or can be explicitly set to `max_tokens` or `max_completion_tokens`.

```toml
privacy_policy = "cloud_allowed"

[openai]
timeout = 60
max_retries = 0
api = "chat_completions"
completion_token_parameter = "auto"

[pricing."gpt-4o-mini"]
input_per_million = 0.15
output_per_million = 0.60
```

Pricing values are user-maintained USD per million tokens. ForgeMesh reports an estimate from configured rates and token usage; this is not an invoice or a claim about actual provider billing. With no pricing configured for every model used, the task cost estimate is omitted. Failed or retried requests may be billable without producing usage data that ForgeMesh can record.

`local_only` is the default: it blocks OpenAI routes before a run starts and requires Ollama to use a loopback host. Set `privacy_policy = "cloud_allowed"` only when cloud transmission is acceptable. For OpenAI, the task prompt and preceding agent outputs are sent to the configured OpenAI API. Ollama receives the same workflow prompts at the configured Ollama host. The Mock provider performs no transmission. Task prompts and agent outputs are persisted in the local SQLite database in plaintext.

## CLI usage

Run an interactive mock workflow:

```bash
forgemesh run "Create a Python function that validates an email address" --provider mock
```

Route the agents through Ollama:

```bash
export OLLAMA_HOST=http://localhost:11434
forgemesh run "Draft a release checklist" \
  --provider ollama \
  --model llama3.2 \
  --database forgemesh.db
```

Use OpenAI with an API key supplied by the environment:

```bash
export OPENAI_API_KEY="..."
forgemesh run "Review a small data-processing script" \
  --provider openai \
  --model gpt-4o-mini \
  --privacy-policy cloud_allowed
```

An approved Developer proposal can be written to a new file, but only after an explicit `yes` response:

```bash
forgemesh run "Draft a configuration template" \
  --provider mock \
  --output proposal.txt
```

The CLI rejects overwriting an existing output file and never executes generated text. Approval and output persistence are tracked independently; an approved task remains approved if writing its proposal fails, and the CLI reports the persistence failure.

## Mock provider demonstration

```bash
forgemesh run "Add input validation to a sample command" --provider mock --database demo.sqlite
```

The mock provider performs no network requests and deterministic responses let the complete Planner → Developer → Reviewer flow be demonstrated and tested without API credentials.

## Automated testing

```bash
python -m pip install -e ".[test]"
python -m pytest
coverage run --branch -m pytest
coverage report -m
```

GitHub Actions runs the package test suite on supported Python versions from `.github/workflows/ci.yml`. Coverage includes branch measurement locally.

## Known limitations

- OpenAI integration requires the optional `openai` dependency, a valid API key, and explicit `cloud_allowed` policy.
- Chat Completions is the default; Responses API requires a compatible installed SDK and model. This workflow does not use tools, function calling, or streaming.
- Ollama must be installed and running for Ollama provider calls.
- Agents produce text proposals only; ForgeMesh does not access the filesystem or execute shell commands.
- Approval currently occurs in the CLI callback; no web dashboard or remote approval service is included.
- Missing usage is handled with conservative UTF-8 byte-count input estimates and the requested output-token allowance; provider tokenization can differ, so limits cannot be guaranteed exactly before inference.
- Cost estimates require manually maintained per-model pricing and are not actual provider billing. SDK retries and failed-call charges may not have corresponding usage data.
- SQLite is a local task-history store, not persistent project memory, a distributed store, or encrypted storage.
- No fallback routing, response caching, context compaction, or automatic credential loading is implemented.

## Planned Model Integrations

| Provider | Deployment |
|----------|------------|
| OpenAI | Cloud |
| Anthropic | Cloud |
| Google Gemini | Cloud |
| Ollama | Local |
| OpenAI-compatible providers | Local / Cloud |

## Architecture

```mermaid
flowchart TD
    A[Human Supervisor] --> B[ForgeMesh Orchestrator]
    B --> C[Planner Agent]
    B --> D[Coding Agent]
    B --> E[Testing Agent]
    B --> F[Review Agent]
    C --> G[Shared Memory]
    D --> G
    E --> G
    F --> G
    C --> H[Model Router]
    D --> H
    E --> H
    F --> H
    H --> I[Local Models]
    H --> J[Cloud Models]
```

*Proposed architecture subject to development and testing.*

## Initial Use Case

Independent game development will serve as the initial testing environment for ForgeMesh, evaluating complex workflows involving programming, creative design, testing, documentation, and project management.

The underlying architecture will remain applicable to general software development.

## Development Roadmap

### Phase 1 — Foundation

- [x] Core orchestration engine
- [x] Built-in Planner, Developer, and Reviewer agents
- [x] OpenAI Chat Completions integration
- [x] Local Ollama integration
- [x] Basic task execution through the CLI

### Phase 2 — Intelligence

- [ ] Persistent project memory (task history exists, but is not reused as context)
- [x] Per-role provider/model routing
- [ ] Automatic model fallback and capability-aware routing
- [ ] Multi-agent collaboration
- [ ] Context management

### Phase 3 — Reliability

- [x] Automated offline testing
- [x] Basic privacy and token-limit controls
- [x] CLI human approval checkpoint
- [ ] Performance benchmarks
- [x] Token usage accounting and opt-in cost estimates
- [ ] Cost optimization and billing reconciliation

### Phase 4 — Accessibility

- [ ] Visual management dashboard
- [ ] Developer documentation
- [ ] Plugin ecosystem
- [ ] Community contributions

## Design Principles

- **Model agnostic:** Avoid dependence on a single AI provider.
- **Local-first:** Utilize local computing resources whenever practical.
- **Human oversight:** Maintain meaningful human control over autonomous workflows.
- **Transparency:** Provide visibility into agent decisions, actions, and costs.
- **Modularity:** Enable developers to extend and customize the framework.
- **Security:** Apply least-privilege principles to agent permissions.
- **Accessibility:** Reduce financial and technical barriers to AI-assisted development.

## Project Status

ForgeMesh v0.1.1 provides the implemented foundation described above. Features left unchecked in this roadmap remain planned. See [AUDIT.md](AUDIT.md) for remediation notes and unresolved issues.

## Contributing

ForgeMesh welcomes community feedback, technical discussions, and future open-source contributions.

Contribution guidelines will be published as the project develops.

## License

Licensed under the [Apache License 2.0](LICENSE).