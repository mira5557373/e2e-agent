"""init command: scaffold .e2e-agent/ config, .gitignore, and Playwright project."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import yaml

from e2e_agent.cli.exit_codes import SUCCESS
from e2e_agent.config import default_config_dict
from e2e_agent.indexer.detect import detect_framework

_GITIGNORE = """\
# Managed by e2e-agent — do not edit manually
auth_state/
secrets/
jobs/
.env.e2e
*.sqlite
*.sqlite-wal
*.sqlite-shm
"""

_ROOT_GITIGNORE_ENTRIES = [
    "# e2e-agent",
    ".env.e2e",
]

_FRAMEWORK_BASE_URLS: dict[str, str] = {
    "nextjs": "http://localhost:3000",
    "remix": "http://localhost:3000",
    "vite": "http://localhost:5173",
    "generic": "http://localhost:3000",
}


def _ensure_root_gitignore(project_root: Path) -> list[str]:
    """Ensure project root .gitignore includes .env.e2e. Returns added entries."""
    gi_path = project_root / ".gitignore"
    existing = gi_path.read_text(encoding="utf-8") if gi_path.exists() else ""
    existing_lines = set(existing.splitlines())
    missing = [e for e in _ROOT_GITIGNORE_ENTRIES if e not in existing_lines]
    if missing:
        with gi_path.open("a", encoding="utf-8") as f:
            if existing and not existing.endswith("\n"):
                f.write("\n")
            f.write("\n".join(missing) + "\n")
    return [m for m in missing if not m.startswith("#")]


def detect_playwright(project_root: Path) -> bool:
    """Check whether @playwright/test is listed in package.json."""
    pkg_json = project_root / "package.json"
    if not pkg_json.exists():
        return False
    try:
        data = json.loads(pkg_json.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return False
    deps = data.get("dependencies", {})
    dev_deps = data.get("devDependencies", {})
    return "@playwright/test" in deps or "@playwright/test" in dev_deps


async def install_playwright(project_root: Path) -> bool:
    """Run ``npm install --save-dev @playwright/test``."""
    try:
        proc = await asyncio.create_subprocess_exec(
            "npm",
            "install",
            "--save-dev",
            "@playwright/test",
            cwd=str(project_root),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        await proc.communicate()
        return proc.returncode == 0
    except FileNotFoundError:
        return False


_PLAYWRIGHT_CONFIG_TEMPLATE = """\
import {{ defineConfig }} from "@playwright/test";

export default defineConfig({{
  testDir: "./tests",
  use: {{
    baseURL: "{base_url}",
  }},
}});
"""


def scaffold_playwright_config(project_root: Path, *, base_url: str) -> None:
    """Write a minimal ``playwright.config.ts`` unless one already exists."""
    cfg_path = project_root / "playwright.config.ts"
    if cfg_path.exists():
        return
    cfg_path.write_text(
        _PLAYWRIGHT_CONFIG_TEMPLATE.format(base_url=base_url),
        encoding="utf-8",
    )


def _scaffold_skill_md(project_root: Path) -> None:
    """Write .claude/skills/e2e-agent/SKILL.md if it does not already exist."""
    from e2e_agent.skill.template import SKILL_MD_TEMPLATE

    skill_path = project_root / ".claude" / "skills" / "e2e-agent" / "SKILL.md"
    if skill_path.exists():
        return
    skill_path.parent.mkdir(parents=True, exist_ok=True)
    skill_path.write_text(SKILL_MD_TEMPLATE, encoding="utf-8")


async def cmd_init(*, project_root: Path, yes: bool = False) -> int:
    """Scaffold .e2e-agent/ directory with config.yaml and .gitignore."""
    e2e_dir = project_root / ".e2e-agent"
    config_path = e2e_dir / "config.yaml"

    if config_path.exists():
        _scaffold_skill_md(project_root)
        _ensure_root_gitignore(project_root)
        base_url = "http://localhost:3000"
        try:
            data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and "base_url" in data:
                base_url = data["base_url"]
        except Exception:
            pass
        scaffold_playwright_config(project_root, base_url=base_url)
        print(f"Already initialized: {config_path}")
        return SUCCESS

    e2e_dir.mkdir(exist_ok=True)

    fingerprint = detect_framework(project_root)
    cfg = default_config_dict()
    base_url = _FRAMEWORK_BASE_URLS.get(fingerprint.name, "http://localhost:3000")
    cfg["base_url"] = base_url
    cfg["network_policy"]["base_url"] = base_url

    config_path.write_text(
        yaml.dump(cfg, default_flow_style=False, sort_keys=False),
        encoding="utf-8",
    )

    gi_path = e2e_dir / ".gitignore"
    gi_path.write_text(_GITIGNORE, encoding="utf-8")

    if not detect_playwright(project_root):
        if yes:
            do_install = True
        else:
            answer = input("Install @playwright/test? [Y/n] ").strip().lower()
            do_install = answer in ("", "y", "yes")
        if do_install:
            print("Installing @playwright/test...")
            if await install_playwright(project_root):
                print("Playwright installed.")
            else:
                print("Failed to install Playwright. Install manually: npm i -D @playwright/test")

    scaffold_playwright_config(project_root, base_url=base_url)
    _scaffold_skill_md(project_root)
    _ensure_root_gitignore(project_root)

    print(f"Detected framework: {fingerprint.name}")
    print(f"Initialized e2e-agent config at {config_path}")
    return SUCCESS
