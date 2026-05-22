"""Fixture detection and scaffolding (spec section 5.2)."""

from __future__ import annotations

import os

from e2e_agent.author.types import FixtureStatus


def detect_fixture_status(test_dir: str) -> FixtureStatus:
    """Check what fixture files exist in the test directory."""
    support_dir = os.path.join(test_dir, "support")
    auth_path = os.path.join(support_dir, "auth.ts")
    fixtures_path = os.path.join(support_dir, "fixtures.ts")
    has_auth = os.path.isfile(auth_path)
    has_fixtures = os.path.isfile(fixtures_path)
    return FixtureStatus(
        has_auth=has_auth,
        has_fixtures=has_fixtures,
        auth_path=auth_path if has_auth else None,
        fixtures_path=fixtures_path if has_fixtures else None,
    )


def scaffold_auth_fixture() -> str:
    """Generate content for a default auth fixture file."""
    return (
        "import { Page } from '@playwright/test';\n"
        "\n"
        "export async function login(\n"
        "  page: Page,\n"
        "  email: string,\n"
        "  password: string,\n"
        "): Promise<void> {\n"
        "  await page.goto('/login');\n"
        "  await page.getByLabel(/email/i).fill(email);\n"
        "  await page.getByLabel(/password/i).fill(password);\n"
        "  await page.getByRole('button', { name: /sign in|log in|submit/i }).click();\n"
        "  await page.waitForURL(/\\/(dashboard|home)/);\n"
        "}\n"
    )


def scaffold_test_fixtures() -> str:
    """Generate content for a default test fixtures file."""
    return (
        "import { test as base } from '@playwright/test';\n"
        "\n"
        "export const test = base.extend<{ authenticated: void }>({\n"
        "  authenticated: [\n"
        "    async ({ page }, use) => {\n"
        "      await use();\n"
        "    },\n"
        "    { auto: false },\n"
        "  ],\n"
        "});\n"
        "\n"
        "export { expect } from '@playwright/test';\n"
    )
