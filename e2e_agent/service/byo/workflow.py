"""GitHub Actions workflow template for BYO runner mode (spec §9.6)."""

from __future__ import annotations

_WORKFLOW_TEMPLATE = """\
name: "e2e-agent tests ({job_id})"
"on":
  push:
    branches:
      - "{branch}"

permissions:
  contents: read

jobs:
  e2e-tests:
    runs-on: ubuntu-latest
    timeout-minutes: 30
    steps:
      - uses: actions/checkout@v4

      - uses: actions/setup-node@v4
        with:
          node-version: "22"

      - name: Install dependencies
        run: |
          if [ -f pnpm-lock.yaml ]; then
            corepack enable && pnpm install
          else
            npm ci
          fi

      - name: Install Playwright browsers
        run: npx playwright install --with-deps chromium

      - name: Run Playwright tests
        id: tests
        continue-on-error: true
        run: {test_command}

      - name: Report results to e2e-agent
        if: always()
        env:
          E2E_AGENT_SIGNING_KEY: ${{{{ secrets.E2E_AGENT_SIGNING_KEY }}}}
          CALLBACK_URL: "{callback_url}"
        run: |
          if [ "${{{{ steps.tests.outcome }}}}" = "success" ]; then
            STATUS="passed"
          else
            STATUS="failed"
          fi
          BODY='{{"status":"'"$STATUS"'","report":{{}}}}'
          TIMESTAMP=$(date +%s)
          SIGNATURE=$(echo -n "$TIMESTAMP.$BODY" | openssl dgst -sha256 -hmac "$E2E_AGENT_SIGNING_KEY" | sed 's/^.* //')
          curl -s -X POST "$CALLBACK_URL" \\
            -H "Content-Type: application/json" \\
            -H "X-E2E-Agent-Signature: t=$TIMESTAMP,v=$SIGNATURE" \\
            -d "$BODY"
"""


def generate_workflow(
    *,
    job_id: str,
    callback_url: str,
    branch: str,
    test_command: str = "npx playwright test --reporter=json",
) -> str:
    """Generate a GitHub Actions workflow YAML for BYO runner mode."""
    return _WORKFLOW_TEMPLATE.format(
        job_id=job_id,
        callback_url=callback_url,
        branch=branch,
        test_command=test_command,
    )
