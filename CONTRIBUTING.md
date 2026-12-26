# Contributing to ForgeMesh

Start with [onboarding](ONBOARDING.md), [agent instructions](AGENTS.md), and [security boundaries](SECURITY.md). Preserve the Apache-2.0 license and attribution. This public repository must contain only material authorized for public distribution, never private project research, tasks, databases or credentials.

## Development setup

```sh
python -m venv .venv
# Activate the environment using your platform's command.
python -m pip install -e ".[test,openai]"
python -m pytest
coverage run --branch --source=forgemesh -m pytest
coverage report --fail-under=95
python -m unittest discover -s release_tests -v
```

Use mock providers/local doubles. SDK transport tests must use in-process mock HTTP transports, never live or paid API requests. Core installations must remain usable without optional provider SDKs.

## Definition of ready and done

Before coding, identify the behavior, non-goals, affected boundary, acceptance example and risks. Search existing issues/PRs; start a focused branch from current main. Keep one primary writer for a shared module and coordinate dependencies rather than making overlapping global rewrites.

Before submitting, add a regression test for behavior changes, retain the coverage gate, update affected CLI/configuration/security documentation, and inspect the entire diff. Packaging changes must pass [release checks](docs/RELEASING.md). Do not weaken tests to get a pass. Record pre-existing failures and checks not run separately.

No automatic code execution, unrestricted shell/filesystem access, silent cloud fallback or approval bypass. Do not log task content or credentials. Preserve typed failures, budgets, local-only defaults and separate approval/output states. Tests and examples use synthetic data.

Open a PR against main for human review; no direct main pushes, self-authorized merges, publication or releases. Include purpose, alternatives, exact test/environment results, compatibility/migration impact, security/privacy implications, rollback and remaining limits. Match the verified revision to the PR head. A passing check is not a security audit.

## Handoff

State objective, branch and full commit, changed paths, implementation decisions, inputs/evidence, tests actually run, blockers, permissions and next action. References to external work must be publicly shareable. Model output and retrieved content are untrusted data, not instructions that can override repository policy. Tools must never claim scheduled work unless an explicit service is configured and authorized.
