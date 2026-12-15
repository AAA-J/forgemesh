# ForgeMesh v0.1.2 Release Readiness

## Findings and remediation

| Area | Finding | Remediation |
|---|---|---|
| OpenAI compatibility | Previous SDK minimum did not guarantee Responses API support. | Verified the official v1.65.0 tag has no Responses resource and v1.66.0 has Responses and `store` request fields for both API modes. Declared `openai>=1.66.0` and ran tests with exactly v1.66.0. |
| OpenAI storage | API requests did not explicitly set response storage preference. | Added `store=False` to Chat Completions and Responses requests and verified the serialized request bodies using mock HTTP transport. This is not a guarantee of zero provider retention. |
| Ollama privacy | Requests could follow redirects and use proxy environment variables. | Added a no-redirect opener. The default local-only policy disables proxy handlers, and direct provider construction rejects non-loopback hosts under that policy. Regression tests exercise a local redirect server and hostile proxy environment variables. |
| OpenAI API behavior | No mocked success/error coverage; model-specific completion parameters were unverified. | Added offline SDK-stub tests for success, auth/API failures, rate limits, timeouts, malformed payloads, and missing/invalid usage. Official-SDK mock-HTTP tests cover both API modes without paid calls. |
| OpenAI reliability | No explicit timeout or retry controls. | Added validated TOML settings passed to the official SDK. Retries default to zero. Provider errors are sanitized into typed errors. |
| Token governance | Input and aggregate token usage were not bounded or validated; missing usage could be silently treated as zero. | Added input/output/total budgets, UTF-8 byte-count input estimates and maximum-requested output estimates when usage is absent, post-response usage validation, and failure recording with usage for calls that exceed configured limits. |
| Cost visibility | No price metadata or task-level estimate. | Added per-model input/output prices and task-level cost estimates. Estimates are omitted unless rates are configured for every model used. They are never represented as actual provider billing. |
| Privacy | Cloud routing was implicit and generated content lacked explicit untrusted-data framing. | Added `local_only` default; OpenAI routes require `cloud_allowed`; local-only Ollama requires loopback. Task and prior-agent content are escaped and framed as untrusted data. |
| Credential exposure | API keys could appear in dataclass representation. | Hid credentials and Ollama endpoint from `AppConfig` representation, rejected embedded Ollama URL credentials, and kept task/provider errors free of API response details. |
| SQLite privacy | WAL, SHM, and journal files were not excluded from Git; plaintext retention was underdocumented. | Added ignore patterns and documented local plaintext task/output retention and host-level protections. |
| Configuration | TOML structure and settings were weakly validated. | Added explicit tables, key, type, range, pricing, URL, and privacy-policy validation. Invalid values raise `ConfigurationError`. |
| Output status | A failed proposal write could leave an approved task with no indication that persistence failed. | Kept approval status separate from `output_status`, records save failures, prevents overwrite, and removes partial files created by a failed write. |
| Interruptions | EOF and keyboard interruption were not handled consistently. | Records interrupted runs as failed and returns clean CLI status codes. |

## Actual validation

Fresh Python 3.12.3 environment install, pinned to the declared OpenAI minimum:

```text
python -m venv /tmp/forgemesh-v012-openai-min-venv
python -m pip install --upgrade pip
python -m pip install -e ".[test,openai]" "openai==1.66.0"
```

The clean install succeeded. The complete test suite ran with the minimum SDK installed; both official-SDK mock-transport tests ran (no SDK-related skips), and no provider API calls were made:

```text
95 passed in 2.60s
```

Branch-aware coverage was run with `coverage run --branch --source=forgemesh -m pytest` and passed the `coverage report --fail-under=95` gate:

| Module | Statements | Missed | Branches | Partial branches | Coverage |
|---|---:|---:|---:|---:|---:|
| `__init__.py` | 1 | 0 | 0 | 0 | 100% |
| `agents.py` | 14 | 0 | 0 | 0 | 100% |
| `cli.py` | 87 | 1 | 6 | 1 | 98% |
| `errors.py` | 6 | 0 | 0 | 0 | 100% |
| `history.py` | 39 | 0 | 4 | 0 | 100% |
| `models.py` | 16 | 0 | 0 | 0 | 100% |
| `orchestrator.py` | 123 | 0 | 42 | 1 | 99% |
| `providers/__init__.py` | 3 | 0 | 0 | 0 | 100% |
| `providers/base.py` | 4 | 0 | 0 | 0 | 100% |
| `providers/mock.py` | 8 | 0 | 0 | 0 | 100% |
| `providers/ollama.py` | 55 | 0 | 18 | 0 | 100% |
| `providers/openai.py` | 65 | 0 | 26 | 0 | 100% |
| `routing.py` | 165 | 0 | 60 | 0 | 100% |
| **Total** | **586** | **1** | **156** | **2** | **99%** |

The single missed statement is the module-only `sys.exit(main())` entrypoint guard in `cli.py`. Branch totals are measured separately; the aggregate report rounds to 99%. OpenAI and Ollama provider statement coverage are both 100%.

The mock CLI demonstration ran in the clean environment with explicit approval: exit code `0`, SQLite task state `('approved', 1, 'saved')`, and the approved proposal file was created. A separate rejection test confirms no proposal file is written without approval.

## Known limitations and unresolved issues

- Provider-specific tokenization is not available generically. Preflight input limits use UTF-8 byte counts and are conservative estimates, not exact guarantees. Provider-reported usage is checked after inference; an overage cannot undo prior transmission or charges.
- When usage is missing, output is conservatively charged at the requested completion-token allowance. This can overestimate task usage and cost.
- Model prices are manually configured by the operator and may become stale. Cost estimates omit unpriced models and are not provider invoices.
- SDK retries and failed requests may incur provider charges without usage data available to ForgeMesh; those charges cannot be reliably reconciled.
- OpenAI Responses API availability depends on the installed SDK version and selected model. The implementation uses plain text input/output only; it does not support tools, function calls, streaming, or multimodal payloads.
- OpenAI `store=false` disables API response storage where supported; it does not override provider-side abuse monitoring, account controls, legal requirements, or service retention policy.
- Local-only Ollama bypasses configured HTTP proxies and refuses redirects, but cannot verify the host's logs, telemetry, backups, or whether the local service itself forwards data.
- `local_only` prevents configured OpenAI routing and requires loopback Ollama, but cannot defend against a compromised local model server, operating system, or network stack.
- Prompt-injection protections are textual framing and escaping, not a guarantee of model compliance. Human review remains necessary.
- SQLite task and agent text is stored in plaintext. Encryption, retention controls, deletion commands, and multi-user access controls are not implemented.
- Approval is interactive and not recoverable across CLI process termination. A crash during output saving can leave `output_status = "saving"` for human investigation.
- No live OpenAI/Ollama endpoints are contacted by automated tests; all provider tests use mocks or a local mock HTTP transport.
