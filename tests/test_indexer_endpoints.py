"""Tests for API endpoint extraction."""

from pathlib import Path

from e2e_agent.indexer.endpoints import extract_endpoints
from e2e_agent.indexer.types import FrameworkFingerprint


def test_app_api_routes_detected(tmp_path: Path):
    app = tmp_path / "app"
    (app / "api" / "users" / "route.ts").parent.mkdir(parents=True)
    (app / "api" / "users" / "route.ts").write_text(
        "export async function GET() { return Response.json({}) }\n"
    )
    fp = FrameworkFingerprint(name="nextjs", router="app", src_dir=False)
    endpoints = extract_endpoints(tmp_path, fp)
    assert len(endpoints) == 1
    assert endpoints[0].path == "/api/users"


def test_app_api_detects_http_methods(tmp_path: Path):
    app = tmp_path / "app"
    (app / "api" / "users" / "route.ts").parent.mkdir(parents=True)
    (app / "api" / "users" / "route.ts").write_text(
        "export async function GET() {}\n"
        "export async function POST() {}\n"
        "export function DELETE() {}\n"
    )
    fp = FrameworkFingerprint(name="nextjs", router="app", src_dir=False)
    endpoints = extract_endpoints(tmp_path, fp)
    assert sorted(endpoints[0].methods) == ["DELETE", "GET", "POST"]


def test_app_api_dynamic_segment(tmp_path: Path):
    app = tmp_path / "app"
    (app / "api" / "users" / "[id]" / "route.ts").parent.mkdir(parents=True)
    (app / "api" / "users" / "[id]" / "route.ts").write_text(
        "export async function GET() {}\nexport async function PUT() {}\n"
    )
    fp = FrameworkFingerprint(name="nextjs", router="app", src_dir=False)
    endpoints = extract_endpoints(tmp_path, fp)
    assert endpoints[0].path == "/api/users/[id]"
    assert sorted(endpoints[0].methods) == ["GET", "PUT"]


def test_pages_api_routes_detected(tmp_path: Path):
    pages = tmp_path / "pages"
    (pages / "api" / "users.ts").parent.mkdir(parents=True)
    (pages / "api" / "users.ts").write_text("export default function handler(req, res) {}")
    fp = FrameworkFingerprint(name="nextjs", router="pages", src_dir=False)
    endpoints = extract_endpoints(tmp_path, fp)
    assert len(endpoints) == 1
    assert endpoints[0].path == "/api/users"
    assert endpoints[0].methods == ["ALL"]


def test_pages_api_nested_route(tmp_path: Path):
    pages = tmp_path / "pages"
    (pages / "api" / "users" / "[id].ts").parent.mkdir(parents=True)
    (pages / "api" / "users" / "[id].ts").write_text("export default function handler() {}")
    fp = FrameworkFingerprint(name="nextjs", router="pages", src_dir=False)
    endpoints = extract_endpoints(tmp_path, fp)
    assert endpoints[0].path == "/api/users/[id]"


def test_no_api_dir_returns_empty(tmp_path: Path):
    (tmp_path / "app" / "page.tsx").parent.mkdir(parents=True)
    (tmp_path / "app" / "page.tsx").write_text("export default function Home() {}")
    fp = FrameworkFingerprint(name="nextjs", router="app", src_dir=False)
    endpoints = extract_endpoints(tmp_path, fp)
    assert endpoints == []


def test_non_nextjs_returns_empty(tmp_path: Path):
    fp = FrameworkFingerprint(name="generic")
    endpoints = extract_endpoints(tmp_path, fp)
    assert endpoints == []


def test_endpoint_file_path_uses_forward_slashes(tmp_path: Path):
    app = tmp_path / "app"
    (app / "api" / "users" / "route.ts").parent.mkdir(parents=True)
    (app / "api" / "users" / "route.ts").write_text("export async function GET() {}")
    fp = FrameworkFingerprint(name="nextjs", router="app", src_dir=False)
    endpoints = extract_endpoints(tmp_path, fp)
    for e in endpoints:
        assert "\\" not in e.file_path
