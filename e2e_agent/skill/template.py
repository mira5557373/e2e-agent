"""SKILL.md template for Claude Code skill scaffolding (spec §8.1)."""

SKILL_MD_TEMPLATE = """\
---
name: e2e-agent
description: >
  Author end-to-end Playwright tests from natural language descriptions.
  Invoke when the user asks to write, generate, or create E2E tests for a web
  application, or to test a user flow in the browser.
---

# E2E Test Agent

Generates green, flake-checked Playwright TypeScript tests through a
self-correcting loop: discover flows, author tests, run, classify failures,
fix, and repeat until green or budget exhausted.

## When to invoke

- User asks to write, generate, or create E2E, end-to-end, or integration tests
- User asks to test a user flow or feature in the browser
- User mentions Playwright test authoring or generation

## Prerequisites

1. **CLI installed:** Run `e2e-agent --version`. If not found, tell the user:
   `pipx install e2e-agent`

2. **Project initialized:** Check for `.e2e-agent/config.yaml`. If missing:
   `e2e-agent init`

3. **App running:** The `base_url` in `.e2e-agent/config.yaml` must be reachable.

## Running the agent

Gather a natural-language prompt describing which flows to test, then run:

```bash
e2e-agent run --json-events --prompt "<prompt from user>" [--scope <route>]
```

## Reading output

The CLI emits one JSON object per line on stdout. Each has a `type` field.

### Events to show the user

| `type` | Format |
|--------|--------|
| `FlowDiscovered` | Discovered flow: {title} [{priority}] |
| `FlowCompleted` | Flow {status}: {iterations} iterations, {duration_ms}ms |
| `FlowAbandoned` | Flow abandoned: {reason} |
| `TestRunCompleted` | Test {status} ({duration_ms}ms) |
| `FailureClassified` | Failure: {top_kind} |
| `BudgetWarning` | Budget warning: {tokens_used}/{tokens_limit} tokens |
| `JobCompleted` | Job {status}: {result_count} results (${total_usd}) |

All other event types are internal. Do not display them.

### Handling ConfirmationRequired

When `type` is `ConfirmationRequired`:

1. Show the `prompt` field to the user
2. Present `options` as numbered choices
3. Mark which option is `default`
4. Wait for the user to choose

### Handling ChoiceRequested

When `type` is `ChoiceRequested`:

1. Show the `prompt` field to the user
2. Present `options` as numbered choices
3. Mark which option is `default`
4. Wait for the user to choose
5. Send response on stdin as JSON:
   `{"type": "ChoiceResponse", "choice_id": "<from event>", "selected": "<chosen option>"}`

When `type` is `ChoiceResolved`:

- This confirms the choice was accepted. Show `selected` and `resolved_by` (user/timeout/default).

## Exit codes

| Code | Meaning | Action |
|------|---------|--------|
| 0 | All flows green | Report success |
| 2 | Some flows abandoned | Show failure reasons |
| 10 | Budget exhausted | Suggest increasing budget or narrowing scope |
| 20 | User cancelled | Acknowledge |
| 30 | Target unreachable | Ask user to start dev server |
| 40 | Config error | Run `e2e-agent doctor` |
| 50 | Auth error | Check Anthropic API key |
| 51 | Version mismatch | Run `pipx upgrade e2e-agent` |
| 60 | Internal error | Show stderr, suggest filing a bug |

## Credentials

The agent reads credentials from `.env.e2e` in the project root (not `.env`).
If the user needs auth roles, ensure `.env.e2e` contains the required
`E2E_EMAIL_*` and `E2E_PASSWORD_*` variables. This file should be in `.gitignore`.

## Concurrency

Only one agent job runs per project at a time. A lock file at
`.e2e-agent/lock` prevents concurrent runs. If the CLI reports "another job is
already running", check whether a previous run crashed and left a stale lock.
Delete `.e2e-agent/lock` manually to recover.

## After completion

Summarize: status, flows discovered/completed/abandoned, per-test status and
file paths, total cost and duration.
"""
