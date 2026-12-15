# ForgeMesh Roadmap

## v0.1.0 — Foundation

Implemented:

- Modular provider and agent abstractions
- Mock, OpenAI, and Ollama providers
- Sequential Planner/Developer/Reviewer workflow
- SQLite task history
- Configurable routing and limits
- CLI approval checkpoint
- Pytest and GitHub Actions foundation

## Next

- Improve TOML and environment validation
- Add provider retry and exponential backoff policies
- Add unit-cost configuration and provider-reported usage summaries
- Extend Ollama and OpenAI-compatible provider tests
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

Distributed execution, Kubernetes, advanced vector databases, and fully autonomous code execution are outside the v0.1.0 scope and will require separate design review.
