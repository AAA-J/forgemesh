# ForgeMesh v0.1.1 Audit Remediation

## Review findings and remediation

| Area | Finding | Remediation |
|---|---|---|
| OpenAI compatibility | No mocked success/error coverage; completion parameter compatibility and Responses API behavior were unverified. | Added offline SDK-stub tests for successful Chat Completions, Responses API, auth/API failures, rate limits, timeouts, malformed payloads, and missing/invalid usage. Added official-SDK mock-HTTP tests for both APIs. Added model-family token parameter selection and explicit override. |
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

Fresh environment install:

```text
python -m venv /tmp/forgemesh-v011-clean-6b1f
python -m pip install --upgrade pip
python -m pip install -e ".[test,openai]"
```

The clean install succeeded on Python 3.12.3. The complete test suite was run in that environment with the OpenAI optional extra installed; provider tests use stubs and an in-process mock HTTP transport, not paid API calls:

```text
87 passed in 1.78s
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
| `providers/ollama.py` | 36 | 0 | 10 | 0 | 100% |
| `providers/openai.py` | 65 | 0 | 26 | 0 | 100% |
| `routing.py` | 165 | 0 | 60 | 0 | 100% |
| **Total** | **567** | **1** | **148** | **2** | **99%** |

The single missed statement is the module-only `sys.exit(main())` entrypoint guard in `cli.py`. Branch totals are measured separately; the aggregate report rounds to 99%. OpenAI provider statement coverage is 100%.

The mock CLI demonstration ran in the clean environment with explicit approval: exit code `0`, SQLite task state `('approved', 1, 'saved')`, and the approved proposal file was created. A separate rejection test confirms no proposal file is written without approval.

## Known limitations and unresolved issues

- Provider-specific tokenization is not available generically. Preflight input limits use UTF-8 byte counts and are conservative estimates, not exact guarantees. Provider-reported usage is checked after inference; an overage cannot undo prior transmission or charges.
- When usage is missing, output is conservatively charged at the requested completion-token allowance. This can overestimate task usage and cost.
- Model prices are manually configured by the operator and may become stale. Cost estimates omit unpriced models and are not provider invoices.
- SDK retries and failed requests may incur provider charges without usage data available to ForgeMesh; those charges cannot be reliably reconciled.
- OpenAI Responses API availability depends on the installed SDK version and selected model. The implementation uses plain text input/output only; it does not support tools, function calls, streaming, or multimodal payloads.
- `local_only` prevents configured OpenAI routing and requires loopback Ollama, but cannot defend against a compromised local model server, operating system, or network stack.
- Prompt-injection protections are textual framing and escaping, not a guarantee of model compliance. Human review remains necessary.
- SQLite task and agent text is stored in plaintext. Encryption, retention controls, deletion commands, and multi-user access controls are not implemented.
- Approval is interactive and not recoverable across CLI process termination. A crash during output saving can leave `output_status = "saving"` for human investigation.
- No live OpenAI/Ollama endpoints are contacted by automated tests; all provider tests use mocks or a local mock HTTP transport.
