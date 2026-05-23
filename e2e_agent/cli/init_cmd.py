"""init command: scaffold .e2e-agent/ config, .gitignore, and Playwright project."""

from __future__ import annotations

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

_FRAMEWORK_BASE_URLS: dict[str, str] = {
    "nextjs": "http://localhost:3000",
    "remix": "http://localhost:3000",
    "vite": "http://localhost:5173",
    "generic": "http://localhost:3000",
}


async def cmd_init(*, project_root: Path, yes: bool = False) -> int:
    """Scaffold .e2e-agent/ directory with config.yaml and .gitignore."""
    e2e_dir = project_root / ".e2e-agent"
    config_path = e2e_dir / "config.yaml"

    if config_path.exists():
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

    print(f"Detected framework: {fingerprint.name}")
    print(f"Initialized e2e-agent config at {config_path}")
    return SUCCESS
