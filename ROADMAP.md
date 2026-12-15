# ForgeMesh Roadmap

## v0.1.1 — Audit remediation

Implemented:

- OpenAI Chat Completions and opt-in Responses API adapters
- Mocked SDK tests and official-SDK mock-transport tests
- Input, output, total-token limits, model pricing, and estimated costs
- Local-only default privacy policy and explicit cloud-routing opt-in
- TOML validation, token-count validation, and provider error handling
- Separate approval and output persistence status
- Expanded tests and branch coverage enforcement in CI

## Next

- Add retries and exponential backoff for Ollama
- Improve provider cost and retry reconciliation
- Extend local-only guarantees and security threat modeling
- Add secure project-workspace context that is read-only by default
- Add structured proposal types and explicit file-apply workflows
- Add pending-run listing and approval commands

## Future

- Persistent memory with retention and privacy controls
- Intelligent routing and provider fallback
- Additional cloud providers
- Plugin discovery and third-party provider packages
- Remote or team approval workflows
- Visual supervision interface
- Benchmarks and cost dashboards

Distributed execution, Kubernetes, advanced vector databases, and fully autonomous code execution are outside the v0.1.1 scope and will require separate design review.
