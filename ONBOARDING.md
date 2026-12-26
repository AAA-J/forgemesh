# ForgeMesh contributor onboarding

ForgeMesh is a small, human-supervised, text-proposal orchestrator. Read [README](README.md), [AGENTS](AGENTS.md), [SECURITY](SECURITY.md), and [contribution rules](CONTRIBUTING.md). Roadmap items are not implemented capabilities. No agent can authorize its own execution, cloud disclosure, release or merge.

## First working checkout

Use Python 3.12 or newer and Git. Check the current CI matrix before claiming a Python/OS combination is supported. Work in a virtual environment; no provider credentials are needed for onboarding.

```sh
python -m venv .venv
# POSIX: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -e ".[test,openai]"
python -m pytest
coverage run --branch --source=forgemesh -m pytest
coverage report --fail-under=95
python -m unittest discover -s release_tests -v
forgemesh --help
```

The optional provider SDK is installed here only to exercise mocked transports. Tests must not call a live provider. Installation downloads dependencies; the tests themselves use mocks/local doubles. `.env` is not automatically loaded. Never paste a token into a command, issue, test fixture or commit.

For a harmless manual exercise, run `forgemesh run "Write a greeting" --provider mock --model mock --privacy-policy local_only --database onboarding-local.db --output onboarding-proposal.txt` in a temporary directory. Inspect the proposal before approving it. Approval writes text, not executable changes. A second attempt at the same output path must not overwrite it. Reject another task and verify no proposal is written. Task history is plaintext; remove synthetic local artifacts afterward, never real records without authorization.

## Architecture tour

| Boundary | Location | Responsibility |
|---|---|---|
| Command interface | `src/forgemesh/cli.py` | Arguments, approval interaction, exits and output persistence |
| Coordination | `src/forgemesh/orchestrator.py` | Stage order, budgets and results |
| Configuration | `src/forgemesh/routing.py` | Validated policies, models and provider factories |
| Providers | `src/forgemesh/providers/` | Provider-specific transport, no orchestration policy |
| Persistence | `src/forgemesh/history.py` | Local task/event/usage history; not retrieved project memory |
| Contracts | `src/forgemesh/models.py`, `errors.py` | Common values and typed failures |

Trace one mock task through these boundaries before changing a provider. Start with a narrowly scoped bug fix and a failing regression test. Record environment, exact revision, actual commands/results and limitations. Read [release procedure](docs/RELEASING.md) only when changing packaging or preparing a release; read [maintenance](docs/MAINTENANCE.md) when assuming maintainer responsibility.

Onboarding succeeds when a newcomer can run the mock workflow, explain what data can leave the machine, distinguish approval from file persistence, run tests, and submit a small reviewed PR. Fix unclear instructions rather than relying on undocumented oral knowledge.
