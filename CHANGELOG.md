# Changelog

## 0.1.2 — Pending human release approval

- Disable OpenAI response storage explicitly for Chat Completions and Responses requests.
- Require OpenAI Python SDK 1.66.0 or newer for the supported Responses API surface.
- Prevent Ollama HTTP redirects and bypass environment proxies in local-only mode.
- Preserve explicit cloud opt-in, local-only defaults, and text-only human-approved workflows.
- Document provider-side retention boundaries, local/cloud inference examples, and release limitations.
- Expand offline regression coverage for provider privacy and API compatibility.

This version has not been published or tagged. Release publication requires human approval.

## 0.1.1

- Added OpenAI Chat Completions and opt-in Responses API support.
- Added token budgets, pricing estimates, local-only routing, and task output persistence status.
- Added typed configuration/provider validation and audit documentation.

## 0.1.0

- Established the initial Planner → Developer → Reviewer workflow.
- Added Mock, OpenAI, and Ollama providers, SQLite task history, and CLI approval.
