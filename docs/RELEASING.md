# Build and release contract

## Scope and authority

These commands validate packages; they do not publish anything. Maintainer approval is required for a version/tag/release, dependency-policy change or registry upload. The workflow does not contain publishing credentials or an upload step. Preserve existing release tags and artifacts; correct a release with a new version rather than silently replacing its bytes.

## Build from a clean revision

Record the full commit, Python version, OS, build tools and resolved dependencies. Use a clean checkout and an empty `dist` directory, not a working tree with real task databases. Install `build` and `twine` in the build environment.

```sh
python -m pip install build twine
python -m build
python -m twine check dist/*
python scripts/check_dist.py
python -m unittest discover -s release_tests -v
python -m pip freeze
```

The default build command creates an sdist and builds the wheel from that sdist. Check both archives. Install the wheel without development dependencies into a fresh virtual environment; change to a directory outside the checkout; run `forgemesh --help` and a mock/local-only workflow. Verify approval creates a new proposal, rejection creates none, and no provider credentials are needed. Also run the full mocked test suite from source before release.

The archive checker validates metadata, entry points, license presence, required source/test/release files and selected sensitive/generated-file patterns without extracting or executing archive members. It is not a complete secret, malware, license or privacy scanner. Review archive contents manually too. Hashes detect byte differences; they do not establish trustworthy authorship.

## Compatibility and reproducibility

Python runtime support and build-backend requirements are separate. This project uses SPDX license metadata and `project.license-files`, so the backend floor is `setuptools>=77.0.3`, not the earlier 68 floor. The package remains version 0.1.2 in this standards change; no product release is implied.

CI tests specified Python/OS combinations, not every interpreter allowed by `requires-python`. Optional SDK tests are mocked; they are not a live-provider certification. Before adding or dropping supported versions, review upstream support, consumers and compatibility tests.

Action commits are pinned; Python package dependency ranges are not a complete environment lock. A passing build is not evidence of bit-for-bit reproducibility. For a real release, preserve the resolved environment/build report, source revision, artifacts and SHA-256 manifest in independently backed-up release storage. Introduce reviewed constraints/lock files and repeated clean-build comparisons when reproducibility becomes a release requirement. Do not freeze dependencies forever or silently accept update automation.

## Changes and recovery

Document breaking API/CLI/configuration or SQLite changes, compatibility windows, deprecation notices and migration/rollback steps. Back up and restore-test a synthetic database before migrations. Never downgrade a real database without checking schema compatibility. Roll back code using reviewed forward commits; reverting code does not undo provider disclosure or restore deleted data.

## References

Checked 2026-12-26: PyPA packaging flow and downstream packaging guidance; setuptools PEP 639 guidance. These are adopted practices, not a compliance certification.

- https://packaging.python.org/en/latest/flow/
- https://packaging.python.org/en/latest/discussions/downstream-packaging/
- https://setuptools.pypa.io/en/stable/userguide/license_migration.html
