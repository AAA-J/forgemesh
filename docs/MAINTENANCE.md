# Maintenance and succession

## Keep the project understandable

Maintain a small architecture map, accurate setup commands, named review responsibility and task-specific handoffs. Store important architecture changes as dated decision notes explaining context, alternatives, choice, consequences and supersession. Do not turn every small edit into a governance document. Begin with templates only when a real decision needs one.

A new maintainer must reproduce a mock task and package build from a clean checkout, find the security policy, understand privacy defaults, and make a reviewed change without the original author coaching each step. Record gaps found during that exercise. Repeat the exercise after major architecture or tooling changes.

## Operational controls need evidence

CODEOWNERS indicates responsibility; it does not enforce approval. Configure applicable branch rules separately: PRs, current successful checks, resolved discussions, no force-push/deletion of main and explicit exceptional recovery authority. Record actual settings and review them after access changes. Do not require a self-approval or an independent reviewer that does not exist. Add independent review as the team grows, especially for security, workflows, releases, persistence and provider behavior.

Review dependencies, action pins and platform support at release time and periodically. Use focused update PRs with tests; no unattended merges. The CI token is read-only and checkout credentials are not persisted. Never expose private credentials to untrusted PR code or use privileged events to run it. Keep release credentials separate from build validation. Changes to workflows themselves require trusted human inspection.

Back up Git refs/tags, releases, necessary issue/PR decisions and configuration independently; cloning Git does not preserve every platform record. Test restoration into an isolated location and record what was actually recovered. Public source availability is not a backup for users' plaintext local databases. Operators own protection and retention of their own data; no real database belongs in this repository.

Record maintainers and account/release recovery responsibilities without storing recovery secrets in Git. Offboard contributors and agents by reviewing repository/app credentials and any local or hosted copies. Do not publish private incident details. Follow [SECURITY](../SECURITY.md) for vulnerability reporting; verify a working private channel before relying on it.

## Remaining work, not claimed implemented

Dependency lock/constraint policy; independently tested backup restoration; a signed/attested release process if adopted; comprehensive secret/dependency scanning; database migration versioning and fixtures when schema evolves; live-provider conformance testing only with explicit privacy/cost authorization. Passing coverage and packaging checks does not complete these tasks.

## Standards references

- GitHub secure use: https://docs.github.com/en/actions/reference/security/secure-use
- GitHub code owners: https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-code-owners
- GitHub backups: https://docs.github.com/en/repositories/archiving-a-github-repository/backing-up-a-repository

These are references for reviewed local practices, not claims of ISO, SOC or other certification.
