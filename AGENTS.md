# ForgeMesh Agent Instructions

## Architecture

- Keep provider adapters, agents, orchestration, persistence, routing, and CLI boundaries separate.
- `src/forgemesh/providers/` implements model communication only.
- `src/forgemesh/agents.py` contains role prompts and text-generation behavior.
- `src/forgemesh/orchestrator.py` coordinates stages and enforces limits.
- `src/forgemesh/history.py` owns SQLite persistence.
- `src/forgemesh/cli.py` owns user interaction and process exits.

## Coding conventions

- Target Python 3.12 and use type annotations.
- Prefer the standard library and small, explicit dependencies.
- Keep public exceptions in `src/forgemesh/errors.py`.
- Do not create provider-specific behavior in the orchestrator or agents.
- Add docstrings only where behavior or public contracts are not obvious.
- Keep generated data text-only and never execute model output.

## Testing

- Add focused Pytest tests for behavior changes.
- Tests must use the mock provider or local doubles and must not require API credentials or network access.
- Run `python -m pip install -e ".[test]"` followed by `python -m pytest`.
- Measure coverage with `coverage run --branch -m pytest` and `coverage report -m`.
- Preserve test isolation by using temporary SQLite databases and paths.

## Security requirements

- Never commit credentials, API keys, private `.env` files, or real task databases.
- Keep `.env.example` credential-free.
- Do not add unrestricted filesystem or shell tools to agents.
- Preserve explicit human approval before applying or writing generated changes.
- Enforce or extend configurable call and token limits rather than bypassing them.
- Preserve `local_only` as the default policy; cloud routes require explicit `cloud_allowed`.
- Treat user tasks and all agent output as untrusted prompt content.
- Never log API keys or include them in configuration representations.
- Keep approval state separate from output-file persistence status.
- Handle provider failures and rate limits with typed errors.
- Do not log task content or persist secrets. Document that task history stores plaintext user and agent text.

## Documentation

- Update `README.md` when commands, providers, configuration, or public behavior change.
- Distinguish implemented functionality from planned capabilities.
- Add assumptions and unresolved technical decisions to project documentation.
- Preserve Apache License 2.0 and its attribution.

## Dependencies

- Use minimal dependencies.
- Keep provider SDK dependencies optional unless core functionality requires them.
- Evaluate security and license implications of new dependencies before adding them.
- Do not add paid APIs or secrets to the automated test suite.

## Git and pull requests

- Never commit or push directly to `main`.
- Create a focused branch for each change.
- Use concise commits and include the required Copilot co-author trailer when applicable.
- Open a pull request for human review; do not merge automatically.
- PR summaries must include architectural decisions, setup instructions, test results, known limitations, security considerations, and next milestones.
- Report actual test output; never fabricate validation results.

## Human approval

ForgeMesh is not an autonomous code-execution framework. Provider responses may be proposals or recommendations only. A human must approve the workflow result before the CLI writes an output file or a developer applies changes outside ForgeMesh.
