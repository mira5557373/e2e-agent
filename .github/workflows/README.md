# Workflows

This directory contains GitHub Actions workflows for continuous integration.

## Running tests locally vs. CI

### Local execution

Install dev dependencies:

```bash
pip install -e .[dev]
pip install mypy pip-audit
```

Then run:

- **Tests:** `pytest -q`
- **Linting:** `ruff check .`
- **Formatting:** `ruff format --check .`
- **Type checking:** `mypy e2e_agent --ignore-missing-imports` (requires `pip install mypy`)
- **Security audit:** `pip-audit` (requires `pip install pip-audit`)

### CI execution

The `.github/workflows/test.yml` workflow runs automatically on:
- Push to `main` branch
- All pull requests

It tests on a matrix of:
- OS: Ubuntu 22.04, Windows Server 2022
- Python: 3.11, 3.12

The workflow will cancel previous runs if a new push arrives while one is
in progress (concurrency control).
