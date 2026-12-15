# Contributing to ForgeMesh

## Development setup

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[test]"
python -m pytest
```

## Before submitting

- Keep changes focused and maintain existing architecture boundaries.
- Add or update Pytest coverage for behavior changes.
- Use only mock providers or local doubles in tests.
- Update documentation for new CLI options or configuration fields.
- Do not include API keys, `.env` files, databases, or personal task data.
- Never add automatic code execution or unrestricted shell/filesystem access.

## Pull requests

Create a branch from `main`, commit your changes, push the branch, and open a pull request against `main`. All changes require human review; do not merge directly or enable bypassing approval gates.

Include:

- A summary of implemented behavior
- Architectural decisions
- Installation and demonstration instructions
- Actual test results
- Known limitations
- Security considerations
- Recommended next milestones
