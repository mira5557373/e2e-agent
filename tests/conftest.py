"""Shared pytest fixtures."""

import dramatiq
from dramatiq.brokers.stub import StubBroker as _StubBroker

_dramatiq_broker = _StubBroker()
_dramatiq_broker.emit_after("process_boot")
dramatiq.set_broker(_dramatiq_broker)

import asyncio as _asyncio
import json
from collections.abc import Callable, Generator
from pathlib import Path
from typing import Any

import pytest

from e2e_agent.config import ProjectConfig, default_config_dict
from e2e_agent.coordinator.types import CoordinatorConfig
from e2e_agent.debugger.types import DebuggerConfig
from e2e_agent.events import EventBus
from e2e_agent.explorer.types import ExplorerConfig
from e2e_agent.indexer.types import FrameworkFingerprint, ProjectIndex, RouteInfo
from e2e_agent.knowledge.adapters.sqlite_store import SqliteStore
from e2e_agent.knowledge.store import KnowledgeStore
from e2e_agent.policies import NetworkPolicy, PathPolicy, RedactionPolicy, Redactor
from e2e_agent.run_context import RunContext, build_run_context
from e2e_agent.service.app import create_app as _create_app
from e2e_agent.service.config import ServiceConfig as _ServiceConfig
from e2e_agent.service.database import (
    Base as _Base,
)
from e2e_agent.service.database import (
    create_engine_from_url as _create_engine,
)
from e2e_agent.service.database import (
    create_session_factory as _create_sf,
)
from e2e_agent.service.models import Job as _Job
from e2e_agent.service.models import Project as _Project
from e2e_agent.service.models import User as _User
from e2e_agent.service.orchestrator.stub_backend import StubSandboxBackend
from e2e_agent.service.orchestrator.types import PoolConfig, SandboxConfig
from e2e_agent.tools.context import ToolContext
from e2e_agent.tools.registry import ToolRegistry
from e2e_agent.types import JobSpec


@pytest.fixture
def tmp_project(tmp_path: Path) -> Path:
    """A throwaway project root with tests/ and .e2e-agent/ subdirs."""
    (tmp_path / "tests").mkdir()
    (tmp_path / ".e2e-agent").mkdir()
    (tmp_path / "package.json").write_text('{"name": "fixture"}')
    return tmp_path


@pytest.fixture
def path_policy(tmp_project: Path) -> PathPolicy:
    return PathPolicy(
        project_root=tmp_project,
        test_dirs=[tmp_project / "tests"],
        patchable_paths=[tmp_project / "tests", tmp_project / ".e2e-agent"],
        readable_paths=[tmp_project],
    )


@pytest.fixture
def network_policy() -> NetworkPolicy:
    return NetworkPolicy(
        base_url="http://localhost:3000",
        allow_domains=["localhost"],
        deny_domains=[],
    )


@pytest.fixture
def redactor() -> Redactor:
    return Redactor(RedactionPolicy())


@pytest.fixture
def bus(redactor: Redactor) -> EventBus:
    return EventBus(job_id="job_test", redactor=redactor)


@pytest.fixture
def knowledge_db(tmp_path: Path) -> Path:
    return tmp_path / "knowledge.sqlite"


@pytest.fixture
def sqlite_store(knowledge_db: Path) -> Generator[SqliteStore, None, None]:
    store = SqliteStore(knowledge_db)
    yield store
    store.close()


@pytest.fixture
def knowledge_store(sqlite_store: SqliteStore) -> KnowledgeStore:
    return KnowledgeStore(backend=sqlite_store)


@pytest.fixture
def nextjs_app_project(tmp_path: Path) -> Path:
    """A Next.js App Router project for indexer tests."""
    (tmp_path / "package.json").write_text(
        json.dumps(
            {
                "name": "test-app",
                "dependencies": {"next": "14.2.3", "react": "^18.2.0", "react-dom": "^18.2.0"},
                "devDependencies": {"typescript": "^5.3.0"},
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "next.config.mjs").write_text("export default {}", encoding="utf-8")
    (tmp_path / "tsconfig.json").write_text("{}", encoding="utf-8")
    app = tmp_path / "app"
    (app / "page.tsx").parent.mkdir(parents=True, exist_ok=True)
    (app / "page.tsx").write_text("export default function Home() { return <div>Home</div> }")
    (app / "layout.tsx").write_text(
        "export default function Layout({children}) { return children }"
    )
    (app / "about" / "page.tsx").parent.mkdir(parents=True)
    (app / "about" / "page.tsx").write_text("export default function About() { return <div/> }")
    (app / "blog" / "[slug]" / "page.tsx").parent.mkdir(parents=True)
    (app / "blog" / "[slug]" / "page.tsx").write_text(
        "export default function Blog() { return <div/> }"
    )
    (app / "api" / "users" / "route.ts").parent.mkdir(parents=True)
    (app / "api" / "users" / "route.ts").write_text(
        "export async function GET() { return Response.json({}) }\n"
        "export async function POST() { return Response.json({}) }\n"
    )
    (app / "api" / "users" / "[id]" / "route.ts").parent.mkdir(parents=True)
    (app / "api" / "users" / "[id]" / "route.ts").write_text(
        "export async function GET() {}\n"
        "export async function PUT() {}\n"
        "export async function DELETE() {}\n"
    )
    (tmp_path / "components" / "Header.tsx").parent.mkdir(parents=True)
    (tmp_path / "components" / "Header.tsx").write_text("export function Header() {}")
    (tmp_path / "components" / "Footer.tsx").write_text("export function Footer() {}")
    (tmp_path / "tests").mkdir(exist_ok=True)
    (tmp_path / ".e2e-agent").mkdir(exist_ok=True)
    return tmp_path


@pytest.fixture
def nextjs_pages_project(tmp_path: Path) -> Path:
    """A Next.js Pages Router project for indexer tests."""
    (tmp_path / "package.json").write_text(
        json.dumps(
            {
                "name": "test-pages",
                "dependencies": {"next": "12.3.0", "react": "^18.2.0"},
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "next.config.js").write_text("module.exports = {}", encoding="utf-8")
    pages = tmp_path / "pages"
    (pages / "index.tsx").parent.mkdir(parents=True, exist_ok=True)
    (pages / "index.tsx").write_text("export default function Home() {}")
    (pages / "about.tsx").write_text("export default function About() {}")
    (pages / "blog" / "[slug].tsx").parent.mkdir(parents=True)
    (pages / "blog" / "[slug].tsx").write_text("export default function Blog() {}")
    (pages / "_app.tsx").write_text("export default function App() {}")
    (pages / "_document.tsx").write_text("export default function Document() {}")
    (pages / "api" / "users.ts").parent.mkdir(parents=True)
    (pages / "api" / "users.ts").write_text("export default function handler(req, res) {}")
    return tmp_path


@pytest.fixture
def generic_project(tmp_path: Path) -> Path:
    """A generic (non-framework) project for indexer tests."""
    (tmp_path / "package.json").write_text(
        json.dumps({"name": "generic-app", "dependencies": {"express": "^4.18.0"}}),
        encoding="utf-8",
    )
    (tmp_path / "index.html").write_text("<html><body>Hello</body></html>")
    (tmp_path / "about.html").write_text("<html><body>About</body></html>")
    (tmp_path / "src" / "components" / "App.tsx").parent.mkdir(parents=True)
    (tmp_path / "src" / "components" / "App.tsx").write_text("export function App() {}")
    return tmp_path


@pytest.fixture
def tool_registry() -> ToolRegistry:
    return ToolRegistry()


@pytest.fixture
def tool_context(
    tmp_project: Path,
    path_policy: PathPolicy,
    network_policy: NetworkPolicy,
    bus: EventBus,
    knowledge_store: KnowledgeStore,
) -> ToolContext:
    return ToolContext(
        project_root=tmp_project,
        path_policy=path_policy,
        network_policy=network_policy,
        bus=bus,
        store=knowledge_store,
        correlation_id="test-corr-001",
    )


@pytest.fixture
def explorer_config() -> ExplorerConfig:
    return ExplorerConfig(base_url="http://localhost:3000")


@pytest.fixture
def explorer_index() -> ProjectIndex:
    """A ProjectIndex with a mix of P0/P1/P2 routes for explorer tests."""
    return ProjectIndex(
        framework=FrameworkFingerprint(name="nextjs", version="14.2.3", router="app"),
        routes=[
            RouteInfo(path="/", file_path="app/page.tsx"),
            RouteInfo(path="/login", file_path="app/login/page.tsx"),
            RouteInfo(path="/signup", file_path="app/signup/page.tsx"),
            RouteInfo(path="/dashboard", file_path="app/dashboard/page.tsx"),
            RouteInfo(path="/search", file_path="app/search/page.tsx"),
            RouteInfo(path="/about", file_path="app/about/page.tsx"),
            RouteInfo(
                path="/blog/[slug]",
                file_path="app/blog/[slug]/page.tsx",
                dynamic_segments=["slug"],
            ),
            RouteInfo(path="/api/users", file_path="app/api/users/route.ts"),
        ],
    )


@pytest.fixture
def debugger_config() -> DebuggerConfig:
    return DebuggerConfig()


@pytest.fixture
def sample_test_dir(tmp_path: Path) -> Path:
    """Create a test directory with sample Playwright test files."""
    test_dir = tmp_path / "tests"
    test_dir.mkdir()

    (test_dir / "login.spec.ts").write_text(
        'import { test, expect } from "@playwright/test";\n'
        'test("should login", async ({ page }) => {\n'
        '  await page.goto("/login");\n'
        '  await page.getByRole("button", { name: "Sign in" }).click();\n'
        '  await expect(page).toHaveURL("/dashboard");\n'
        "});\n",
        encoding="utf-8",
    )

    (test_dir / "checkout.spec.ts").write_text(
        'import { test, expect } from "@playwright/test";\n'
        'test("should complete checkout", async ({ page }) => {\n'
        '  await page.goto("/checkout");\n'
        '  await page.getByTestId("pay-button").click();\n'
        '  await expect(page.getByText("Order confirmed")).toBeVisible();\n'
        "});\n",
        encoding="utf-8",
    )

    support = test_dir / "support"
    support.mkdir()
    (support / "fixtures.ts").write_text(
        'import { test as base } from "@playwright/test";\nexport const test = base.extend({});\n',
        encoding="utf-8",
    )

    return test_dir


@pytest.fixture
def coordinator_config(tmp_project: Path) -> CoordinatorConfig:
    return CoordinatorConfig(
        project_root=str(tmp_project),
        test_dir="tests",
        base_url="http://localhost:3000",
    )


@pytest.fixture
def make_event():
    """Factory that builds Event subclass instances with sensible defaults for base fields."""

    def _make(cls, **overrides):
        base = {
            "event_id": "01TEST00000000000000000000",
            "seq": 1,
            "parent_event_id": None,
            "job_id": "test-job",
            "flow_id": None,
            "subagent": None,
            "timestamp": 1700000000.0,
            "level": "info",
        }
        base.update(overrides)
        return cls(**base)

    return _make


@pytest.fixture
def project_config(tmp_project: Path) -> ProjectConfig:
    data = default_config_dict()
    data["project_root"] = str(tmp_project)
    return ProjectConfig.model_validate(data)


@pytest.fixture
def run_context(
    bus: EventBus,
    knowledge_store: KnowledgeStore,
    path_policy: PathPolicy,
    network_policy: NetworkPolicy,
    project_config: ProjectConfig,
) -> RunContext:
    job = JobSpec(
        job_id="job-fixture-001",
        mode="run",
        prompt=None,
        scope=[],
        target_paths=[],
    )
    return build_run_context(
        job=job,
        config=project_config,
        store=knowledge_store,
        bus=bus,
        path_policy=path_policy,
        network_policy=network_policy,
    )


@pytest.fixture
def integration_project(tmp_path: Path) -> Path:
    """A Next.js App Router project suitable for full pipeline integration tests."""
    (tmp_path / "package.json").write_text(
        json.dumps(
            {
                "name": "integration-test-app",
                "dependencies": {"next": "14.2.3", "react": "^18.2.0", "react-dom": "^18.2.0"},
                "devDependencies": {"@playwright/test": "1.40.0", "typescript": "^5.3.0"},
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "next.config.mjs").write_text("export default {}", encoding="utf-8")
    (tmp_path / "tsconfig.json").write_text("{}", encoding="utf-8")

    app = tmp_path / "app"
    (app / "page.tsx").parent.mkdir(parents=True, exist_ok=True)
    (app / "page.tsx").write_text("export default function Home() { return <div>Home</div> }")
    (app / "layout.tsx").write_text(
        "export default function Layout({children}) { return children }"
    )
    (app / "login" / "page.tsx").parent.mkdir(parents=True)
    (app / "login" / "page.tsx").write_text(
        "export default function Login() { return <div>Login</div> }"
    )
    (app / "signup" / "page.tsx").parent.mkdir(parents=True)
    (app / "signup" / "page.tsx").write_text(
        "export default function Signup() { return <div>Signup</div> }"
    )
    (app / "dashboard" / "page.tsx").parent.mkdir(parents=True)
    (app / "dashboard" / "page.tsx").write_text(
        "export default function Dashboard() { return <div>Dashboard</div> }"
    )

    (tmp_path / "tests").mkdir(exist_ok=True)
    (tmp_path / ".e2e-agent").mkdir(exist_ok=True)
    return tmp_path


@pytest.fixture
def integration_bus(redactor):
    """EventBus for integration tests with a stable job_id."""
    return EventBus(job_id="integration-job-001", redactor=redactor)


@pytest.fixture
def integration_store(tmp_path: Path):
    """Fresh KnowledgeStore for integration tests."""
    db = tmp_path / "integration-knowledge.sqlite"
    backend = SqliteStore(db)
    store = KnowledgeStore(backend=backend)
    yield store
    backend.close()


class MockCdpClient:
    """Mock CDP session for testing (satisfies CdpClient protocol)."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self._handlers: dict[str, list[Callable[..., Any]]] = {}

    async def send(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self.calls.append((method, params or {}))
        return {}

    def on(self, event: str, handler: Callable[..., Any]) -> None:
        self._handlers.setdefault(event, []).append(handler)

    def off(self, event: str, handler: Callable[..., Any]) -> None:
        if event in self._handlers:
            self._handlers[event] = [h for h in self._handlers[event] if h != handler]

    def simulate_frame(
        self,
        data_b64: str = "AAAA",
        session_id: int = 1,
        device_width: int = 1280,
        device_height: int = 720,
        timestamp: float = 0.0,
    ) -> None:
        """Test helper: fire a Page.screencastFrame CDP event."""
        params: dict[str, Any] = {
            "data": data_b64,
            "metadata": {
                "deviceWidth": device_width,
                "deviceHeight": device_height,
                "timestamp": timestamp,
            },
            "sessionId": session_id,
        }
        for handler in self._handlers.get("Page.screencastFrame", []):
            handler(params)


@pytest.fixture
def mock_cdp() -> MockCdpClient:
    return MockCdpClient()


@pytest.fixture
def sandbox_config():
    return SandboxConfig()


@pytest.fixture
def pool_config():
    return PoolConfig()


@pytest.fixture
def stub_backend():
    return StubSandboxBackend()


# --- API test fixtures (P3.M5) ---


class _FakePipeline:
    def __init__(self):
        self._results: list = []

    def zremrangebyscore(self, *a, **kw):
        self._results.append(0)
        return self

    def zadd(self, *a, **kw):
        self._results.append(1)
        return self

    def zcard(self, *a, **kw):
        self._results.append(0)
        return self

    def expire(self, *a, **kw):
        self._results.append(True)
        return self

    async def execute(self):
        return list(self._results)


class _FakePubSub:
    def __init__(self, queue: _asyncio.Queue):
        self._queue = queue

    async def subscribe(self, *channels):
        pass

    async def unsubscribe(self, *channels):
        pass

    async def listen(self):
        while True:
            try:
                msg = await _asyncio.wait_for(self._queue.get(), timeout=0.5)
            except TimeoutError:
                continue
            yield msg

    async def aclose(self):
        pass


class FakeRedis:
    """Minimal fake Redis for API tests. Rate limiter sees 0 count (always allows)."""

    def __init__(self):
        self._data: dict[str, str] = {}
        self._pubsub_queue: _asyncio.Queue = _asyncio.Queue()

    async def get(self, key):
        return self._data.get(key)

    async def set(self, key, value, **kw):
        self._data[key] = value

    async def setex(self, key, ttl, value):
        self._data[key] = value

    async def exists(self, key):
        return 1 if key in self._data else 0

    async def delete(self, *keys):
        for k in keys:
            self._data.pop(k, None)

    async def publish(self, channel, message):
        await self._pubsub_queue.put(
            {
                "type": "message",
                "channel": channel.encode() if isinstance(channel, str) else channel,
                "data": message.encode() if isinstance(message, str) else message,
            }
        )
        return 1

    def pipeline(self):
        return _FakePipeline()

    def pubsub(self):
        return _FakePubSub(self._pubsub_queue)

    async def aclose(self):
        pass


_API_SECRET = "test-secret-key-for-api-tests-only!"


@pytest.fixture
async def api_app():
    """FastAPI test app with in-memory SQLite + FakeRedis."""
    config = _ServiceConfig(
        database_url="sqlite+aiosqlite:///:memory:",
        secret_key=_API_SECRET,
    )
    app = _create_app(config)
    engine = _create_engine(config.database_url, echo=False)
    app.state.engine = engine
    app.state.session_factory = _create_sf(engine)
    app.state.redis = FakeRedis()
    async with engine.begin() as conn:
        await conn.run_sync(_Base.metadata.create_all)
    yield app
    await engine.dispose()


@pytest.fixture
async def api_client(api_app):
    """httpx AsyncClient wired to the test app (no lifespan, no real Redis)."""
    from httpx import ASGITransport, AsyncClient

    async with AsyncClient(transport=ASGITransport(app=api_app), base_url="http://test") as ac:
        yield ac


@pytest.fixture
async def api_user(api_app):
    """Create a regular user; return ``(User, access_token)``."""
    from e2e_agent.service.auth.passwords import hash_password
    from e2e_agent.service.auth.tokens import create_access_token

    async with api_app.state.session_factory() as session:
        user = _User(email="test@example.com", password_hash=hash_password("testpass"))
        session.add(user)
        await session.commit()
        await session.refresh(user)
    token = create_access_token(str(user.id), api_app.state.config.secret_key)
    return user, token


@pytest.fixture
async def api_admin(api_app):
    """Create an admin user; return ``(User, access_token)``."""
    from e2e_agent.service.auth.passwords import hash_password
    from e2e_agent.service.auth.tokens import create_access_token

    async with api_app.state.session_factory() as session:
        admin = _User(
            email="admin@example.com",
            password_hash=hash_password("adminpass"),
            is_admin=True,
        )
        session.add(admin)
        await session.commit()
        await session.refresh(admin)
    token = create_access_token(str(admin.id), api_app.state.config.secret_key)
    return admin, token


def auth_headers(token: str) -> dict[str, str]:
    """Return Authorization header dict for Bearer token."""
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def p3_project(api_app, api_user):
    """Managed-mode project for P3 integration tests."""
    user, _ = api_user
    async with api_app.state.session_factory() as session:
        project = _Project(
            user_id=user.id,
            git_url="https://github.com/test-org/test-repo",
            base_url="http://localhost:3000",
            runner_mode="managed",
        )
        session.add(project)
        await session.commit()
        await session.refresh(project)
    return project


@pytest.fixture
async def p3_job(api_app, p3_project):
    """QUEUED job under p3_project for P3 integration tests."""
    async with api_app.state.session_factory() as session:
        job = _Job(
            project_id=p3_project.id,
            mode="run",
            status="queued",
            prompt="Test the login flow",
        )
        session.add(job)
        await session.commit()
        await session.refresh(job)
    return job


@pytest.fixture
async def p3_byo_project(api_app, api_user):
    """BYO-mode project for P3 integration tests."""
    user, _ = api_user
    async with api_app.state.session_factory() as session:
        project = _Project(
            user_id=user.id,
            git_url="https://github.com/test-org/byo-repo",
            base_url="http://localhost:3000",
            runner_mode="byo",
        )
        session.add(project)
        await session.commit()
        await session.refresh(project)
    return project
