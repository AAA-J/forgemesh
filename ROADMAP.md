# ForgeMesh Roadmap

## v0.1.2 — Release readiness

Implemented:

- OpenAI Chat Completions and opt-in Responses API adapters (SDK minimum 1.66.0)
- Mocked SDK tests and official-SDK mock-transport tests
- Explicit `store=false` request preference for OpenAI
- Ollama no-redirect transport and proxy isolation in local-only mode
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

Distributed execution, Kubernetes, advanced vector databases, and fully autonomous code execution are outside the v0.1.2 scope and will require separate design review.
