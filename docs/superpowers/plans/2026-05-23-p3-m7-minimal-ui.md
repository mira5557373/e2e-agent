# P3.M7 Minimal UI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the P3 minimal frontend: project list, project detail, job submit form, job detail with text-only timeline, settings page, and login/register auth flow (spec 10 phase note, 10.1, 10.1.1).

**Architecture:** React 19 SPA in `frontend/` served by Vite in dev (port 3000, proxied to FastAPI on 8000). TanStack Query for server state. React Router v7 for client routing. Auth via Bearer JWT stored in memory with localStorage persistence. Backend additions: auth register/login endpoints + project/job read endpoints + `/api` prefix on all API routers for clean SPA/API path separation. In production, FastAPI serves the built frontend via SPA catch-all for non-`/api` paths.

**Key routing decision:** All API routes are prefixed with `/api` (e.g., `/api/projects`, `/api/auth/login`) to avoid collision with SPA client-side routes (`/`, `/projects/:id`, `/jobs/:id`). The frontend API client uses `/api/...` paths. Vite proxies `/api/*` to the backend in dev. In production, FastAPI serves the SPA for all non-`/api` paths.

**Tech Stack:** React 19, TypeScript, Vite, Tailwind CSS, TanStack Query v5, React Router v7, Vitest + Testing Library (frontend tests), pytest (backend endpoint tests)

---

## File Structure

### New backend files

| File | Responsibility |
|------|---------------|
| `e2e_agent/service/routers/auth_router.py` | POST /auth/register, POST /auth/login endpoints |
| `tests/test_api_auth_endpoints.py` | Auth endpoint tests (register, login, validation, duplicates) |
| `tests/test_api_project_reads.py` | GET /projects, GET /projects/:id, GET /projects/:id/jobs tests |

### Modified backend files

| File | Changes |
|------|---------|
| `e2e_agent/service/routers/schemas.py` | Add RegisterRequest, LoginRequest, AuthResponse, ProjectListResponse, JobListResponse |
| `e2e_agent/service/routers/projects.py` | Add GET /projects, GET /projects/{id}, GET /projects/{id}/jobs (using `load_user_project`) |
| `e2e_agent/service/routers/__init__.py` | Export auth_router + new schemas |
| `e2e_agent/service/app.py` | Add `/api` prefix to all router includes, include auth_router, add SPA catch-all |
| `e2e_agent/service/auth/csrf.py` | Exempt `/api/auth/*` paths from CSRF (unauthenticated public endpoints) |
| `e2e_agent/service/__init__.py` | Add auth_router export |

### New frontend files

| File | Responsibility |
|------|---------------|
| `frontend/package.json` | Dependencies and scripts |
| `frontend/tsconfig.json` | TypeScript config |
| `frontend/vite.config.ts` | Vite dev server + proxy + build config |
| `frontend/tailwind.config.ts` | Tailwind CSS config |
| `frontend/postcss.config.js` | PostCSS with Tailwind plugin |
| `frontend/index.html` | SPA entry HTML |
| `frontend/vitest.config.ts` | Vitest test config with jsdom |
| `frontend/src/main.tsx` | React root mount |
| `frontend/src/App.tsx` | Router + QueryClient + AuthProvider wiring |
| `frontend/src/vite-env.d.ts` | Vite type declarations |
| `frontend/src/api/client.ts` | Fetch wrapper with Bearer injection |
| `frontend/src/api/types.ts` | TypeScript types matching backend schemas |
| `frontend/src/auth/AuthContext.tsx` | Auth state context + useAuth hook |
| `frontend/src/components/Layout.tsx` | App shell: header + nav + outlet |
| `frontend/src/components/ProtectedRoute.tsx` | Redirect to /login if unauthenticated |
| `frontend/src/pages/LoginPage.tsx` | Email + password login form |
| `frontend/src/pages/RegisterPage.tsx` | Email + password registration form |
| `frontend/src/pages/ProjectListPage.tsx` | Project cards with last-job status |
| `frontend/src/pages/ProjectDetailPage.tsx` | Config display + recent jobs + new job button |
| `frontend/src/pages/JobSubmitPage.tsx` | Prompt textarea + mode selector + submit |
| `frontend/src/pages/JobDetailPage.tsx` | Job status + text-only event timeline |
| `frontend/src/pages/SettingsPage.tsx` | Account info + telemetry toggle |
| `frontend/src/test/setup.ts` | jest-dom matcher import |

### Frontend test files

| File | Covers |
|------|--------|
| `frontend/src/__tests__/client.test.ts` | API client: token injection, error handling |
| `frontend/src/__tests__/AuthContext.test.tsx` | Auth hook: login, logout, token persistence |
| `frontend/src/__tests__/ProjectListPage.test.tsx` | Renders projects, loading state, empty state |
| `frontend/src/__tests__/ProjectDetailPage.test.tsx` | Config display, recent jobs, link to submit |
| `frontend/src/__tests__/JobDetailPage.test.tsx` | Status display, event timeline rendering |
| `frontend/src/__tests__/SettingsPage.test.tsx` | Account info display |

---

## Tasks

### Task 1: Auth request/response schemas + auth router (backend)

**Files:**
- Modify: `e2e_agent/service/routers/schemas.py`
- Create: `e2e_agent/service/routers/auth_router.py`
- Test: `tests/test_api_auth_endpoints.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_api_auth_endpoints.py
"""Tests for auth register/login endpoints."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.fixture
async def client(api_app):
    async with AsyncClient(
        transport=ASGITransport(app=api_app), base_url="http://test"
    ) as ac:
        yield ac


class TestRegister:
    async def test_register_success(self, client):
        resp = await client.post(
            "/api/auth/register",
            json={"email": "new@example.com", "password": "securepassword123"},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert "token" in data
        assert data["user"]["email"] == "new@example.com"
        assert "id" in data["user"]

    async def test_register_duplicate_email(self, client):
        await client.post(
            "/api/auth/register",
            json={"email": "dup@example.com", "password": "securepassword123"},
        )
        resp = await client.post(
            "/api/auth/register",
            json={"email": "dup@example.com", "password": "otherpassword123"},
        )
        assert resp.status_code == 409

    async def test_register_short_password(self, client):
        resp = await client.post(
            "/api/auth/register",
            json={"email": "a@b.com", "password": "short"},
        )
        assert resp.status_code == 422

    async def test_register_invalid_email(self, client):
        resp = await client.post(
            "/api/auth/register",
            json={"email": "not-an-email", "password": "securepassword123"},
        )
        assert resp.status_code == 422


class TestLogin:
    async def test_login_success(self, client):
        await client.post(
            "/api/auth/register",
            json={"email": "login@example.com", "password": "securepassword123"},
        )
        resp = await client.post(
            "/api/auth/login",
            json={"email": "login@example.com", "password": "securepassword123"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "token" in data
        assert data["user"]["email"] == "login@example.com"

    async def test_login_wrong_password(self, client):
        await client.post(
            "/api/auth/register",
            json={"email": "wrong@example.com", "password": "securepassword123"},
        )
        resp = await client.post(
            "/api/auth/login",
            json={"email": "wrong@example.com", "password": "badpassword"},
        )
        assert resp.status_code == 401

    async def test_login_nonexistent_user(self, client):
        resp = await client.post(
            "/api/auth/login",
            json={"email": "ghost@example.com", "password": "securepassword123"},
        )
        assert resp.status_code == 401

    async def test_login_token_works_for_api(self, client):
        await client.post(
            "/api/auth/register",
            json={"email": "works@example.com", "password": "securepassword123"},
        )
        login = await client.post(
            "/api/auth/login",
            json={"email": "works@example.com", "password": "securepassword123"},
        )
        token = login.json()["token"]
        resp = await client.get(
            "/api/me/quotas", headers={"Authorization": f"Bearer {token}"}
        )
        assert resp.status_code == 200
```

> **Note:** All API paths use the `/api` prefix. The CSRF middleware must exempt
> `/api/auth/*` paths since these are unauthenticated public endpoints (no session
> to abuse). Add this exemption in Step 5 below.

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_api_auth_endpoints.py -v`
Expected: FAIL — `auth_router` does not exist yet

- [ ] **Step 3: Add auth schemas to schemas.py**

Add to `e2e_agent/service/routers/schemas.py`:

```python
class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str
    password: str

    @field_validator("email")
    @classmethod
    def _validate_email(cls, v: str) -> str:
        if "@" not in v or "." not in v.split("@")[-1]:
            raise ValueError("invalid email address")
        return v.lower().strip()

    @field_validator("password")
    @classmethod
    def _validate_password(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("password must be at least 8 characters")
        return v


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str
    password: str

    @field_validator("email")
    @classmethod
    def _validate_email(cls, v: str) -> str:
        return v.lower().strip()


class AuthUserResponse(BaseModel):
    id: str
    email: str


class AuthResponse(BaseModel):
    token: str
    user: AuthUserResponse
```

- [ ] **Step 4: Implement auth_router.py**

```python
# e2e_agent/service/routers/auth_router.py
"""Auth register/login endpoints (spec $9.1, $11)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from e2e_agent.service.auth.passwords import hash_password, verify_password
from e2e_agent.service.auth.tokens import create_access_token
from e2e_agent.service.config import ServiceConfig
from e2e_agent.service.deps import get_config, get_db
from e2e_agent.service.models import User
from e2e_agent.service.routers.schemas import (
    AuthResponse,
    AuthUserResponse,
    LoginRequest,
    RegisterRequest,
)

auth_router = APIRouter(prefix="/auth", tags=["auth"])
DbDep = Annotated[AsyncSession, Depends(get_db)]
ConfigDep = Annotated[ServiceConfig, Depends(get_config)]


@auth_router.post("/register", status_code=201)
async def register(body: RegisterRequest, db: DbDep, config: ConfigDep) -> AuthResponse:
    existing = await db.execute(select(User).where(User.email == body.email))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(status_code=409, detail="email already registered")

    user = User(email=body.email, password_hash=hash_password(body.password))
    db.add(user)
    await db.commit()
    await db.refresh(user)

    token = create_access_token(str(user.id), config.secret_key)
    return AuthResponse(
        token=token,
        user=AuthUserResponse(id=str(user.id), email=user.email),
    )


@auth_router.post("/login")
async def login(body: LoginRequest, db: DbDep, config: ConfigDep) -> AuthResponse:
    result = await db.execute(select(User).where(User.email == body.email))
    user = result.scalar_one_or_none()
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="invalid credentials")

    token = create_access_token(str(user.id), config.secret_key)
    return AuthResponse(
        token=token,
        user=AuthUserResponse(id=str(user.id), email=user.email),
    )
```

- [ ] **Step 5: Exempt /api/auth/* from CSRF + wire auth_router into app.py**

In `e2e_agent/service/auth/csrf.py`, update the `dispatch` method to skip CSRF for auth
endpoints (they are unauthenticated public endpoints — no session to abuse):

```python
        if request.method in _MUTATING_METHODS:
            # Auth endpoints are public (no session), skip CSRF
            if request.url.path.startswith("/api/auth/"):
                return await call_next(request)
            auth = request.headers.get("authorization", "")
```

In `e2e_agent/service/app.py`, add `/api` prefix to **all** router includes and add
the auth_router. This separates API routes from SPA routes:

```python
    app.include_router(project_router, prefix="/api")
    app.include_router(jobs_router, prefix="/api")
    app.include_router(stream_router, prefix="/api")
    app.include_router(admin_router, prefix="/api")
    app.include_router(me_router, prefix="/api")

    from e2e_agent.service.routers.auth_router import auth_router
    app.include_router(auth_router, prefix="/api")
```

> **Important:** Adding `/api` prefix to existing routers is a breaking change for existing
> tests. All existing test URLs (e.g., `/projects`, `/jobs/...`) must be updated to
> `/api/projects`, `/api/jobs/...`. This is done via a find-and-replace pass across
> `tests/test_api_*.py` files. The health router stays at root (no prefix).

- [ ] **Step 6: Update routers __init__.py exports**

Add to `e2e_agent/service/routers/__init__.py`:

```python
from e2e_agent.service.routers.auth_router import auth_router
from e2e_agent.service.routers.schemas import (
    AuthResponse,
    AuthUserResponse,
    LoginRequest,
    RegisterRequest,
)
```

Add these to the `__all__` list.

- [ ] **Step 7: Run tests to verify they pass**

Run: `python -m pytest tests/test_api_auth_endpoints.py -v`
Expected: All 7 tests PASS

- [ ] **Step 8: Lint check**

Run: `ruff check e2e_agent/service/routers/auth_router.py && ruff format --check e2e_agent/service/routers/auth_router.py`
Expected: Clean

- [ ] **Step 9: Commit**

```bash
git add e2e_agent/service/routers/auth_router.py e2e_agent/service/routers/schemas.py \
  e2e_agent/service/routers/__init__.py e2e_agent/service/app.py \
  tests/test_api_auth_endpoints.py
git commit -m "feat(p3-m7): add auth register/login endpoints"
```

---

### Task 2: Project and job read endpoints (backend)

**Files:**
- Modify: `e2e_agent/service/routers/schemas.py`
- Modify: `e2e_agent/service/routers/projects.py`
- Modify: `e2e_agent/service/routers/__init__.py`
- Test: `tests/test_api_project_reads.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_api_project_reads.py
"""Tests for project/job list+detail read endpoints."""

from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.fixture
async def client(api_app):
    async with AsyncClient(
        transport=ASGITransport(app=api_app), base_url="http://test"
    ) as ac:
        yield ac


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


class TestProjectList:
    async def test_empty_list(self, client, api_user):
        user, token = api_user
        resp = await client.get("/api/projects", headers=_auth(token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["projects"] == []
        assert data["total"] == 0

    async def test_lists_own_projects(self, client, api_user):
        user, token = api_user
        await client.post(
            "/api/projects",
            json={
                "git_url": "https://github.com/test/repo",
                "pat": "ghp_test123456",
                "base_url": "http://localhost:3000",
            },
            headers=_auth(token),
        )
        resp = await client.get("/api/projects", headers=_auth(token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1
        assert data["projects"][0]["git_url"] == "https://github.com/test/repo"

    async def test_does_not_list_other_users_projects(self, client, api_user, api_admin):
        _, user_token = api_user
        _, admin_token = api_admin
        await client.post(
            "/api/projects",
            json={
                "git_url": "https://github.com/admin/repo",
                "pat": "ghp_admin123456",
                "base_url": "http://localhost:3000",
            },
            headers=_auth(admin_token),
        )
        resp = await client.get("/api/projects", headers=_auth(user_token))
        assert resp.json()["total"] == 0


class TestProjectDetail:
    async def test_get_own_project(self, client, api_user):
        _, token = api_user
        create = await client.post(
            "/api/projects",
            json={
                "git_url": "https://github.com/test/detail",
                "pat": "ghp_det123456",
                "base_url": "http://localhost:3000",
            },
            headers=_auth(token),
        )
        pid = create.json()["id"]
        resp = await client.get(f"/api/projects/{pid}", headers=_auth(token))
        assert resp.status_code == 200
        assert resp.json()["git_url"] == "https://github.com/test/detail"

    async def test_404_on_missing_project(self, client, api_user):
        _, token = api_user
        resp = await client.get(f"/api/projects/{uuid.uuid4()}", headers=_auth(token))
        assert resp.status_code == 404

    async def test_404_on_other_users_project(self, client, api_user, api_admin):
        _, admin_token = api_admin
        _, user_token = api_user
        create = await client.post(
            "/api/projects",
            json={
                "git_url": "https://github.com/admin/private",
                "pat": "ghp_priv123456",
                "base_url": "http://localhost:3000",
            },
            headers=_auth(admin_token),
        )
        pid = create.json()["id"]
        resp = await client.get(f"/api/projects/{pid}", headers=_auth(user_token))
        assert resp.status_code == 404


class TestProjectJobs:
    async def test_list_project_jobs(self, client, api_user):
        _, token = api_user
        create = await client.post(
            "/api/projects",
            json={
                "git_url": "https://github.com/test/jobs",
                "pat": "ghp_jobs123456",
                "base_url": "http://localhost:3000",
            },
            headers=_auth(token),
        )
        pid = create.json()["id"]
        resp = await client.get(f"/api/projects/{pid}/jobs", headers=_auth(token))
        assert resp.status_code == 200
        assert resp.json()["jobs"] == []
        assert resp.json()["total"] == 0

    async def test_404_on_missing_project_jobs(self, client, api_user):
        _, token = api_user
        resp = await client.get(
            f"/api/projects/{uuid.uuid4()}/jobs", headers=_auth(token)
        )
        assert resp.status_code == 404
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_api_project_reads.py -v`
Expected: FAIL — endpoints not defined

- [ ] **Step 3: Add list response schemas to schemas.py**

Add to `e2e_agent/service/routers/schemas.py`:

```python
class ProjectListResponse(BaseModel):
    projects: list[ProjectResponse]
    total: int


class JobListResponse(BaseModel):
    jobs: list[JobResponse]
    total: int
```

- [ ] **Step 4: Add read endpoints to projects.py**

Add to `e2e_agent/service/routers/projects.py`. Reuse `load_user_project` from `deps.py`
for ownership checks (consistent with existing `load_user_job` pattern):

```python
from e2e_agent.service.routers.deps import load_user_project
from e2e_agent.service.routers.schemas import (
    JobListResponse,
    ProjectListResponse,
)


@project_router.get("/projects")
async def list_projects(
    user: ActiveUserDep,
    db: DbDep,
) -> ProjectListResponse:
    result = await db.execute(
        select(Project)
        .where(Project.user_id == user.id)
        .order_by(Project.created_at.desc())
    )
    projects = result.scalars().all()
    return ProjectListResponse(
        projects=[project_response_from_model(p) for p in projects],
        total=len(projects),
    )


@project_router.get("/projects/{project_id}")
async def get_project(
    project_id: uuid.UUID,
    user: ActiveUserDep,
    db: DbDep,
) -> ProjectResponse:
    project = await load_user_project(project_id, user, db)
    return project_response_from_model(project)


@project_router.get("/projects/{project_id}/jobs")
async def list_project_jobs(
    project_id: uuid.UUID,
    user: ActiveUserDep,
    db: DbDep,
) -> JobListResponse:
    project = await load_user_project(project_id, user, db)
    result = await db.execute(
        select(Job)
        .where(Job.project_id == project.id)
        .order_by(Job.created_at.desc())
    )
    jobs = result.scalars().all()
    return JobListResponse(
        jobs=[job_response_from_model(j) for j in jobs],
        total=len(jobs),
    )
```

- [ ] **Step 5: Update routers __init__.py exports**

Add `ProjectListResponse` and `JobListResponse` to exports and `__all__`.

- [ ] **Step 6: Run tests to verify they pass**

Run: `python -m pytest tests/test_api_project_reads.py -v`
Expected: All 7 tests PASS

- [ ] **Step 7: Lint check**

Run: `ruff check e2e_agent/service/routers/projects.py e2e_agent/service/routers/schemas.py && ruff format --check e2e_agent/service/routers/`
Expected: Clean

- [ ] **Step 8: Commit**

```bash
git add e2e_agent/service/routers/projects.py e2e_agent/service/routers/schemas.py \
  e2e_agent/service/routers/__init__.py tests/test_api_project_reads.py
git commit -m "feat(p3-m7): add project/job list and detail read endpoints"
```

---

### Task 3: Frontend scaffold (Vite + React 19 + TypeScript + Tailwind)

**Files:**
- Create: `frontend/package.json`
- Create: `frontend/tsconfig.json`
- Create: `frontend/vite.config.ts`
- Create: `frontend/tailwind.config.ts`
- Create: `frontend/postcss.config.js`
- Create: `frontend/index.html`
- Create: `frontend/vitest.config.ts`
- Create: `frontend/src/main.tsx`
- Create: `frontend/src/App.tsx`
- Create: `frontend/src/vite-env.d.ts`
- Create: `frontend/src/test/setup.ts`
- Create: `frontend/src/index.css`

- [ ] **Step 1: Create package.json**

```json
{
  "name": "e2e-agent-ui",
  "private": true,
  "version": "0.1.0",
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "tsc -b && vite build",
    "preview": "vite preview",
    "test": "vitest run",
    "test:watch": "vitest"
  },
  "dependencies": {
    "react": "^19.0.0",
    "react-dom": "^19.0.0",
    "react-router": "^7.0.0",
    "@tanstack/react-query": "^5.60.0"
  },
  "devDependencies": {
    "@types/react": "^19.0.0",
    "@types/react-dom": "^19.0.0",
    "@vitejs/plugin-react": "^4.3.0",
    "typescript": "^5.6.0",
    "vite": "^6.0.0",
    "vitest": "^3.0.0",
    "@testing-library/react": "^16.1.0",
    "@testing-library/jest-dom": "^6.6.0",
    "@testing-library/user-event": "^14.5.0",
    "jsdom": "^25.0.0",
    "tailwindcss": "^3.4.0",
    "postcss": "^8.4.0",
    "autoprefixer": "^10.4.0"
  }
}
```

- [ ] **Step 2: Create tsconfig.json**

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "lib": ["ES2023", "DOM", "DOM.Iterable"],
    "module": "ESNext",
    "skipLibCheck": true,
    "moduleResolution": "bundler",
    "allowImportingTsExtensions": true,
    "isolatedModules": true,
    "moduleDetection": "force",
    "noEmit": true,
    "jsx": "react-jsx",
    "strict": true,
    "noUnusedLocals": true,
    "noUnusedParameters": true,
    "noFallthroughCasesInSwitch": true,
    "noUncheckedSideEffectImports": true
  },
  "include": ["src"]
}
```

- [ ] **Step 3: Create vite.config.ts**

```ts
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 3000,
    proxy: {
      "/api": "http://localhost:8000",
      "/health": "http://localhost:8000",
      "/ready": "http://localhost:8000",
    },
  },
});
```

- [ ] **Step 4: Create tailwind.config.ts**

```ts
import type { Config } from "tailwindcss";

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: { extend: {} },
  plugins: [],
} satisfies Config;
```

- [ ] **Step 5: Create postcss.config.js**

```js
export default {
  plugins: {
    tailwindcss: {},
    autoprefixer: {},
  },
};
```

- [ ] **Step 6: Create index.html**

```html
<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>e2e-agent</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.tsx"></script>
  </body>
</html>
```

- [ ] **Step 7: Create vitest.config.ts**

```ts
import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    globals: true,
  },
});
```

- [ ] **Step 8: Create src/test/setup.ts**

```ts
import "@testing-library/jest-dom/vitest";
```

- [ ] **Step 9: Create src/vite-env.d.ts**

```ts
/// <reference types="vite/client" />
```

- [ ] **Step 10: Create frontend/.gitignore**

```
node_modules/
dist/
*.local
```

- [ ] **Step 11: Create src/index.css**

```css
@tailwind base;
@tailwind components;
@tailwind utilities;
```

- [ ] **Step 12: Create src/main.tsx**

```tsx
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import "./index.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
```

- [ ] **Step 13: Create src/App.tsx**

```tsx
export default function App() {
  return <div className="min-h-screen bg-gray-50">e2e-agent</div>;
}
```

- [ ] **Step 14: Install dependencies and verify build**

Run:
```bash
cd frontend && npm install && npx tsc -b && npx vitest run 2>/dev/null; echo "exit: $?"
```
Expected: Install succeeds, tsc passes, vitest finds 0 tests (OK for now)

- [ ] **Step 15: Commit**

```bash
git add frontend/
git commit -m "feat(p3-m7): scaffold frontend with Vite + React 19 + Tailwind"
```

---

### Task 4: API types + fetch client

**Files:**
- Create: `frontend/src/api/types.ts`
- Create: `frontend/src/api/client.ts`
- Test: `frontend/src/__tests__/client.test.ts`

- [ ] **Step 1: Write the failing test**

```ts
// frontend/src/__tests__/client.test.ts
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";

describe("ApiClient", () => {
  let originalFetch: typeof globalThis.fetch;

  beforeEach(() => {
    originalFetch = globalThis.fetch;
  });

  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("sends Authorization header when token is set", async () => {
    const { ApiClient } = await import("../api/client");
    const client = new ApiClient();
    client.setToken("test-jwt-token");

    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: () => Promise.resolve({ projects: [], total: 0 }),
    });

    await client.getProjects();

    expect(globalThis.fetch).toHaveBeenCalledWith(
      "/api/projects",
      expect.objectContaining({
        headers: expect.objectContaining({
          Authorization: "Bearer test-jwt-token",
        }),
      }),
    );
  });

  it("omits Authorization header when no token", async () => {
    const { ApiClient } = await import("../api/client");
    const client = new ApiClient();

    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: () => Promise.resolve({ projects: [], total: 0 }),
    });

    await client.getProjects();

    expect(globalThis.fetch).toHaveBeenCalledWith(
      "/api/projects",
      expect.anything(),
    );
    const callHeaders = (globalThis.fetch as ReturnType<typeof vi.fn>).mock
      .calls[0][1].headers;
    expect(callHeaders.Authorization).toBeUndefined();
  });

  it("throws ApiError on non-ok response", async () => {
    const { ApiClient, ApiError } = await import("../api/client");
    const client = new ApiClient();

    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: false,
      status: 401,
      json: () => Promise.resolve({ detail: "invalid token" }),
    });

    await expect(client.getProjects()).rejects.toThrow(ApiError);
  });

  it("includes body for POST requests", async () => {
    const { ApiClient } = await import("../api/client");
    const client = new ApiClient();

    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: () => Promise.resolve({ token: "t", user: { id: "1", email: "a@b.com" } }),
    });

    await client.login("a@b.com", "password123");

    expect(globalThis.fetch).toHaveBeenCalledWith(
      "/api/auth/login",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ email: "a@b.com", password: "password123" }),
      }),
    );
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/__tests__/client.test.ts`
Expected: FAIL — `../api/client` does not exist

- [ ] **Step 3: Create API types**

```ts
// frontend/src/api/types.ts
export interface AuthUser {
  id: string;
  email: string;
}

export interface AuthResponse {
  token: string;
  user: AuthUser;
}

export interface Project {
  id: string;
  git_url: string;
  base_url: string;
  runner_mode: string;
  created_at: string;
}

export interface ProjectListResponse {
  projects: Project[];
  total: number;
}

export interface Job {
  id: string;
  project_id: string;
  mode: string;
  status: string;
  prompt: string | null;
  scope: string[] | Record<string, unknown> | null;
  force_rerun: boolean;
  sandbox_id: string | null;
  created_at: string;
  completed_at: string | null;
}

export interface JobListResponse {
  jobs: Job[];
  total: number;
}

export interface JobEvent {
  event_id: string;
  seq: number;
  type: string;
  parent_event_id: string | null;
  payload: Record<string, unknown> | null;
  created_at: string;
}

export interface EventListResponse {
  events: JobEvent[];
}

export interface QuotaUsage {
  concurrent_jobs: number;
  concurrent_limit: number;
  monthly_jobs: number;
  monthly_limit: number;
  daily_walltime_s: number;
  daily_walltime_limit_s: number;
  artifact_storage_bytes: number;
  artifact_storage_limit_bytes: number;
}
```

- [ ] **Step 4: Implement API client**

```ts
// frontend/src/api/client.ts
import type {
  AuthResponse,
  EventListResponse,
  Job,
  JobListResponse,
  Project,
  ProjectListResponse,
  QuotaUsage,
} from "./types";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export class ApiClient {
  private token: string | null = null;

  setToken(token: string | null) {
    this.token = token;
  }

  private async request<T>(path: string, options: RequestInit = {}): Promise<T> {
    const headers: Record<string, string> = {
      "Content-Type": "application/json",
      ...(options.headers as Record<string, string>),
    };
    if (this.token) {
      headers["Authorization"] = `Bearer ${this.token}`;
    }
    const res = await fetch(path, { ...options, headers });
    if (!res.ok) {
      const body = await res.json().catch(() => ({}));
      throw new ApiError(
        res.status,
        body.detail ?? body.error ?? "request failed",
      );
    }
    return res.json() as Promise<T>;
  }

  register(email: string, password: string): Promise<AuthResponse> {
    return this.request("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
  }

  login(email: string, password: string): Promise<AuthResponse> {
    return this.request("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
  }

  getProjects(): Promise<ProjectListResponse> {
    return this.request("/api/projects");
  }

  getProject(id: string): Promise<Project> {
    return this.request(`/api/projects/${id}`);
  }

  getProjectJobs(projectId: string): Promise<JobListResponse> {
    return this.request(`/api/projects/${projectId}/jobs`);
  }

  createProject(data: {
    git_url: string;
    pat: string;
    base_url: string;
    runner_mode?: string;
  }): Promise<Project> {
    return this.request("/api/projects", {
      method: "POST",
      body: JSON.stringify(data),
    });
  }

  createJob(
    projectId: string,
    data: { mode: string; prompt?: string; scope?: string[]; force_rerun?: boolean },
  ): Promise<Job> {
    return this.request(`/api/projects/${projectId}/jobs`, {
      method: "POST",
      body: JSON.stringify(data),
    });
  }

  getJob(jobId: string): Promise<Job> {
    return this.request(`/api/jobs/${jobId}`);
  }

  getJobEvents(jobId: string, since = 0): Promise<EventListResponse> {
    return this.request(`/api/jobs/${jobId}/events?since=${since}`);
  }

  cancelJob(jobId: string): Promise<{ status: string }> {
    return this.request(`/api/jobs/${jobId}/cancel`, { method: "POST" });
  }

  getQuotas(): Promise<QuotaUsage> {
    return this.request("/api/me/quotas");
  }
}

export const api = new ApiClient();
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `cd frontend && npx vitest run src/__tests__/client.test.ts`
Expected: All 4 tests PASS

- [ ] **Step 6: Commit**

```bash
git add frontend/src/api/ frontend/src/__tests__/client.test.ts
git commit -m "feat(p3-m7): add API types and fetch client"
```

---

### Task 5: Auth context + useAuth hook

**Files:**
- Create: `frontend/src/auth/AuthContext.tsx`
- Test: `frontend/src/__tests__/AuthContext.test.tsx`

- [ ] **Step 1: Write the failing test**

```tsx
// frontend/src/__tests__/AuthContext.test.tsx
import { renderHook, act } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import type { ReactNode } from "react";

describe("useAuth", () => {
  let originalFetch: typeof globalThis.fetch;

  beforeEach(() => {
    originalFetch = globalThis.fetch;
    localStorage.clear();
  });

  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("starts unauthenticated with no stored token", async () => {
    const { AuthProvider, useAuth } = await import("../auth/AuthContext");
    const wrapper = ({ children }: { children: ReactNode }) => (
      <AuthProvider>{children}</AuthProvider>
    );
    const { result } = renderHook(() => useAuth(), { wrapper });
    expect(result.current.user).toBeNull();
    expect(result.current.isAuthenticated).toBe(false);
  });

  it("login stores token and user", async () => {
    const { AuthProvider, useAuth } = await import("../auth/AuthContext");

    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: () =>
        Promise.resolve({
          token: "jwt-abc",
          user: { id: "u1", email: "test@test.com" },
        }),
    });

    const wrapper = ({ children }: { children: ReactNode }) => (
      <AuthProvider>{children}</AuthProvider>
    );
    const { result } = renderHook(() => useAuth(), { wrapper });

    await act(async () => {
      await result.current.login("test@test.com", "password123");
    });

    expect(result.current.user?.email).toBe("test@test.com");
    expect(result.current.isAuthenticated).toBe(true);
    expect(localStorage.getItem("e2e_agent_token")).toBe("jwt-abc");
  });

  it("logout clears token and user", async () => {
    const { AuthProvider, useAuth } = await import("../auth/AuthContext");
    localStorage.setItem("e2e_agent_token", "old-token");
    localStorage.setItem(
      "e2e_agent_user",
      JSON.stringify({ id: "u1", email: "old@test.com" }),
    );

    const wrapper = ({ children }: { children: ReactNode }) => (
      <AuthProvider>{children}</AuthProvider>
    );
    const { result } = renderHook(() => useAuth(), { wrapper });

    act(() => {
      result.current.logout();
    });

    expect(result.current.user).toBeNull();
    expect(result.current.isAuthenticated).toBe(false);
    expect(localStorage.getItem("e2e_agent_token")).toBeNull();
  });

  it("restores session from localStorage on mount", async () => {
    localStorage.setItem("e2e_agent_token", "stored-jwt");
    localStorage.setItem(
      "e2e_agent_user",
      JSON.stringify({ id: "u2", email: "stored@test.com" }),
    );

    const { AuthProvider, useAuth } = await import("../auth/AuthContext");
    const wrapper = ({ children }: { children: ReactNode }) => (
      <AuthProvider>{children}</AuthProvider>
    );
    const { result } = renderHook(() => useAuth(), { wrapper });

    expect(result.current.user?.email).toBe("stored@test.com");
    expect(result.current.isAuthenticated).toBe(true);
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/__tests__/AuthContext.test.tsx`
Expected: FAIL — `../auth/AuthContext` does not exist

- [ ] **Step 3: Implement AuthContext**

```tsx
// frontend/src/auth/AuthContext.tsx
import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { api } from "../api/client";
import type { AuthUser } from "../api/types";

const TOKEN_KEY = "e2e_agent_token";
const USER_KEY = "e2e_agent_user";

interface AuthState {
  user: AuthUser | null;
  isAuthenticated: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthState | null>(null);

function loadStored(): { user: AuthUser | null; token: string | null } {
  const token = localStorage.getItem(TOKEN_KEY);
  const raw = localStorage.getItem(USER_KEY);
  if (token && raw) {
    try {
      return { user: JSON.parse(raw) as AuthUser, token };
    } catch {
      return { user: null, token: null };
    }
  }
  return { user: null, token: null };
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const stored = loadStored();
  const [user, setUser] = useState<AuthUser | null>(stored.user);

  if (stored.token) {
    api.setToken(stored.token);
  }

  const login = useCallback(async (email: string, password: string) => {
    const resp = await api.login(email, password);
    api.setToken(resp.token);
    localStorage.setItem(TOKEN_KEY, resp.token);
    localStorage.setItem(USER_KEY, JSON.stringify(resp.user));
    setUser(resp.user);
  }, []);

  const register = useCallback(async (email: string, password: string) => {
    const resp = await api.register(email, password);
    api.setToken(resp.token);
    localStorage.setItem(TOKEN_KEY, resp.token);
    localStorage.setItem(USER_KEY, JSON.stringify(resp.user));
    setUser(resp.user);
  }, []);

  const logout = useCallback(() => {
    api.setToken(null);
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
    setUser(null);
  }, []);

  const value = useMemo(
    () => ({ user, isAuthenticated: user !== null, login, register, logout }),
    [user, login, register, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd frontend && npx vitest run src/__tests__/AuthContext.test.tsx`
Expected: All 4 tests PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/auth/ frontend/src/__tests__/AuthContext.test.tsx
git commit -m "feat(p3-m7): add auth context with login/register/logout"
```

---

### Task 6: Login and Register pages

**Files:**
- Create: `frontend/src/pages/LoginPage.tsx`
- Create: `frontend/src/pages/RegisterPage.tsx`
- Test: `frontend/src/__tests__/LoginPage.test.tsx`
- Test: `frontend/src/__tests__/RegisterPage.test.tsx`

- [ ] **Step 1: Write the failing tests**

```tsx
// frontend/src/__tests__/LoginPage.test.tsx
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, it, expect, vi } from "vitest";
import { BrowserRouter } from "react-router";

const mockLogin = vi.fn();
const mockNavigate = vi.fn();

vi.mock("../auth/AuthContext", () => ({
  useAuth: () => ({
    login: mockLogin,
    isAuthenticated: false,
    user: null,
    register: vi.fn(),
    logout: vi.fn(),
  }),
}));
vi.mock("react-router", async () => {
  const actual = await vi.importActual("react-router");
  return { ...actual, useNavigate: () => mockNavigate };
});

describe("LoginPage", () => {
  it("renders email and password fields", async () => {
    const { LoginPage } = await import("../pages/LoginPage");
    render(
      <BrowserRouter>
        <LoginPage />
      </BrowserRouter>,
    );
    expect(screen.getByLabelText(/email/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/password/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /log in/i })).toBeInTheDocument();
  });

  it("calls login on submit", async () => {
    mockLogin.mockResolvedValue(undefined);
    const { LoginPage } = await import("../pages/LoginPage");
    render(
      <BrowserRouter>
        <LoginPage />
      </BrowserRouter>,
    );

    const user = userEvent.setup();
    await user.type(screen.getByLabelText(/email/i), "test@test.com");
    await user.type(screen.getByLabelText(/password/i), "password123");
    await user.click(screen.getByRole("button", { name: /log in/i }));

    expect(mockLogin).toHaveBeenCalledWith("test@test.com", "password123");
  });

  it("shows error on failed login", async () => {
    mockLogin.mockRejectedValue(new Error("invalid credentials"));
    const { LoginPage } = await import("../pages/LoginPage");
    render(
      <BrowserRouter>
        <LoginPage />
      </BrowserRouter>,
    );

    const user = userEvent.setup();
    await user.type(screen.getByLabelText(/email/i), "bad@test.com");
    await user.type(screen.getByLabelText(/password/i), "wrong");
    await user.click(screen.getByRole("button", { name: /log in/i }));

    expect(await screen.findByRole("alert")).toBeInTheDocument();
  });

  it("has link to register page", async () => {
    const { LoginPage } = await import("../pages/LoginPage");
    render(
      <BrowserRouter>
        <LoginPage />
      </BrowserRouter>,
    );
    expect(screen.getByRole("link", { name: /sign up/i })).toHaveAttribute(
      "href",
      "/register",
    );
  });
});
```

```tsx
// frontend/src/__tests__/RegisterPage.test.tsx
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, it, expect, vi } from "vitest";
import { BrowserRouter } from "react-router";

const mockRegister = vi.fn();
const mockNavigate = vi.fn();

vi.mock("../auth/AuthContext", () => ({
  useAuth: () => ({
    register: mockRegister,
    isAuthenticated: false,
    user: null,
    login: vi.fn(),
    logout: vi.fn(),
  }),
}));
vi.mock("react-router", async () => {
  const actual = await vi.importActual("react-router");
  return { ...actual, useNavigate: () => mockNavigate };
});

describe("RegisterPage", () => {
  it("renders email, password, and confirm fields", async () => {
    const { RegisterPage } = await import("../pages/RegisterPage");
    render(
      <BrowserRouter>
        <RegisterPage />
      </BrowserRouter>,
    );
    expect(screen.getByLabelText(/email/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/^password$/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/confirm password/i)).toBeInTheDocument();
  });

  it("shows error when passwords do not match", async () => {
    const { RegisterPage } = await import("../pages/RegisterPage");
    render(
      <BrowserRouter>
        <RegisterPage />
      </BrowserRouter>,
    );

    const user = userEvent.setup();
    await user.type(screen.getByLabelText(/email/i), "new@test.com");
    await user.type(screen.getByLabelText(/^password$/i), "password123");
    await user.type(screen.getByLabelText(/confirm password/i), "mismatch");
    await user.click(screen.getByRole("button", { name: /sign up/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/match/i);
    expect(mockRegister).not.toHaveBeenCalled();
  });

  it("calls register with matching passwords", async () => {
    mockRegister.mockResolvedValue(undefined);
    const { RegisterPage } = await import("../pages/RegisterPage");
    render(
      <BrowserRouter>
        <RegisterPage />
      </BrowserRouter>,
    );

    const user = userEvent.setup();
    await user.type(screen.getByLabelText(/email/i), "new@test.com");
    await user.type(screen.getByLabelText(/^password$/i), "password123");
    await user.type(screen.getByLabelText(/confirm password/i), "password123");
    await user.click(screen.getByRole("button", { name: /sign up/i }));

    expect(mockRegister).toHaveBeenCalledWith("new@test.com", "password123");
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd frontend && npx vitest run src/__tests__/LoginPage.test.tsx src/__tests__/RegisterPage.test.tsx`
Expected: FAIL — page modules do not exist

- [ ] **Step 3: Implement LoginPage**

```tsx
// frontend/src/pages/LoginPage.tsx
import { type FormEvent, useState } from "react";
import { Link, useNavigate } from "react-router";
import { useAuth } from "../auth/AuthContext";

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await login(email, password);
      navigate("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-gray-50">
      <div className="w-full max-w-sm space-y-6 rounded-lg bg-white p-8 shadow">
        <h1 className="text-center text-2xl font-bold">Log in</h1>
        <form onSubmit={handleSubmit} className="space-y-4">
          {error && (
            <div role="alert" className="rounded bg-red-50 p-3 text-sm text-red-700">
              {error}
            </div>
          )}
          <div>
            <label htmlFor="email" className="block text-sm font-medium text-gray-700">
              Email
            </label>
            <input
              id="email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="mt-1 block w-full rounded border border-gray-300 px-3 py-2"
            />
          </div>
          <div>
            <label htmlFor="password" className="block text-sm font-medium text-gray-700">
              Password
            </label>
            <input
              id="password"
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="mt-1 block w-full rounded border border-gray-300 px-3 py-2"
            />
          </div>
          <button
            type="submit"
            disabled={loading}
            className="w-full rounded bg-blue-600 py-2 text-white hover:bg-blue-700 disabled:opacity-50"
          >
            {loading ? "Logging in..." : "Log in"}
          </button>
        </form>
        <p className="text-center text-sm text-gray-600">
          No account?{" "}
          <Link to="/register" className="text-blue-600 hover:underline">
            Sign up
          </Link>
        </p>
      </div>
    </div>
  );
}
```

- [ ] **Step 4: Implement RegisterPage**

```tsx
// frontend/src/pages/RegisterPage.tsx
import { type FormEvent, useState } from "react";
import { Link, useNavigate } from "react-router";
import { useAuth } from "../auth/AuthContext";

export function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (password !== confirm) {
      setError("Passwords do not match");
      return;
    }
    setLoading(true);
    try {
      await register(email, password);
      navigate("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registration failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-gray-50">
      <div className="w-full max-w-sm space-y-6 rounded-lg bg-white p-8 shadow">
        <h1 className="text-center text-2xl font-bold">Sign up</h1>
        <form onSubmit={handleSubmit} className="space-y-4">
          {error && (
            <div role="alert" className="rounded bg-red-50 p-3 text-sm text-red-700">
              {error}
            </div>
          )}
          <div>
            <label htmlFor="email" className="block text-sm font-medium text-gray-700">
              Email
            </label>
            <input
              id="email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="mt-1 block w-full rounded border border-gray-300 px-3 py-2"
            />
          </div>
          <div>
            <label htmlFor="password" className="block text-sm font-medium text-gray-700">
              Password
            </label>
            <input
              id="password"
              type="password"
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="mt-1 block w-full rounded border border-gray-300 px-3 py-2"
            />
          </div>
          <div>
            <label
              htmlFor="confirm-password"
              className="block text-sm font-medium text-gray-700"
            >
              Confirm password
            </label>
            <input
              id="confirm-password"
              type="password"
              required
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
              className="mt-1 block w-full rounded border border-gray-300 px-3 py-2"
            />
          </div>
          <button
            type="submit"
            disabled={loading}
            className="w-full rounded bg-blue-600 py-2 text-white hover:bg-blue-700 disabled:opacity-50"
          >
            {loading ? "Creating account..." : "Sign up"}
          </button>
        </form>
        <p className="text-center text-sm text-gray-600">
          Already have an account?{" "}
          <Link to="/login" className="text-blue-600 hover:underline">
            Log in
          </Link>
        </p>
      </div>
    </div>
  );
}
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `cd frontend && npx vitest run src/__tests__/LoginPage.test.tsx src/__tests__/RegisterPage.test.tsx`
Expected: All 7 tests PASS

- [ ] **Step 6: Commit**

```bash
git add frontend/src/pages/LoginPage.tsx frontend/src/pages/RegisterPage.tsx \
  frontend/src/__tests__/LoginPage.test.tsx frontend/src/__tests__/RegisterPage.test.tsx
git commit -m "feat(p3-m7): add login and register pages"
```

---

### Task 7: App layout + routing + ProtectedRoute

**Files:**
- Create: `frontend/src/components/Layout.tsx`
- Create: `frontend/src/components/ProtectedRoute.tsx`
- Modify: `frontend/src/App.tsx`

- [ ] **Step 1: Implement ProtectedRoute**

```tsx
// frontend/src/components/ProtectedRoute.tsx
import { Navigate } from "react-router";
import { useAuth } from "../auth/AuthContext";
import type { ReactNode } from "react";

export function ProtectedRoute({ children }: { children: ReactNode }) {
  const { isAuthenticated } = useAuth();
  if (!isAuthenticated) return <Navigate to="/login" replace />;
  return <>{children}</>;
}
```

- [ ] **Step 2: Implement Layout**

```tsx
// frontend/src/components/Layout.tsx
import { Link, Outlet, useNavigate } from "react-router";
import { useAuth } from "../auth/AuthContext";

export function Layout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  function handleLogout() {
    logout();
    navigate("/login");
  }

  return (
    <div className="min-h-screen bg-gray-50">
      <header className="border-b bg-white shadow-sm">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-4 py-3">
          <Link to="/" className="text-lg font-bold text-gray-900">
            e2e-agent
          </Link>
          <nav className="flex items-center gap-4">
            <Link to="/" className="text-sm text-gray-600 hover:text-gray-900">
              Projects
            </Link>
            <Link to="/settings" className="text-sm text-gray-600 hover:text-gray-900">
              Settings
            </Link>
            <span className="text-sm text-gray-400">{user?.email}</span>
            <button
              onClick={handleLogout}
              className="text-sm text-red-600 hover:text-red-800"
            >
              Log out
            </button>
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-4 py-6">
        <Outlet />
      </main>
    </div>
  );
}
```

- [ ] **Step 3: Wire up App.tsx with routing**

```tsx
// frontend/src/App.tsx
import { BrowserRouter, Route, Routes } from "react-router";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider } from "./auth/AuthContext";
import { Layout } from "./components/Layout";
import { ProtectedRoute } from "./components/ProtectedRoute";
import { LoginPage } from "./pages/LoginPage";
import { RegisterPage } from "./pages/RegisterPage";
import { ProjectListPage } from "./pages/ProjectListPage";
import { ProjectDetailPage } from "./pages/ProjectDetailPage";
import { JobSubmitPage } from "./pages/JobSubmitPage";
import { JobDetailPage } from "./pages/JobDetailPage";
import { SettingsPage } from "./pages/SettingsPage";

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: false } },
});

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />
            <Route
              element={
                <ProtectedRoute>
                  <Layout />
                </ProtectedRoute>
              }
            >
              <Route index element={<ProjectListPage />} />
              <Route path="projects/:projectId" element={<ProjectDetailPage />} />
              <Route
                path="projects/:projectId/submit"
                element={<JobSubmitPage />}
              />
              <Route path="jobs/:jobId" element={<JobDetailPage />} />
              <Route path="settings" element={<SettingsPage />} />
            </Route>
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}
```

- [ ] **Step 4: Create placeholder page components**

Create empty stub exports so App.tsx compiles. Each will be replaced in subsequent tasks.

```tsx
// frontend/src/pages/ProjectListPage.tsx
export function ProjectListPage() {
  return <div>Projects</div>;
}
```

```tsx
// frontend/src/pages/ProjectDetailPage.tsx
export function ProjectDetailPage() {
  return <div>Project detail</div>;
}
```

```tsx
// frontend/src/pages/JobSubmitPage.tsx
export function JobSubmitPage() {
  return <div>Submit job</div>;
}
```

```tsx
// frontend/src/pages/JobDetailPage.tsx
export function JobDetailPage() {
  return <div>Job detail</div>;
}
```

```tsx
// frontend/src/pages/SettingsPage.tsx
export function SettingsPage() {
  return <div>Settings</div>;
}
```

- [ ] **Step 5: Verify TypeScript compiles**

Run: `cd frontend && npx tsc -b`
Expected: No errors

- [ ] **Step 6: Commit**

```bash
git add frontend/src/components/ frontend/src/App.tsx \
  frontend/src/pages/ProjectListPage.tsx frontend/src/pages/ProjectDetailPage.tsx \
  frontend/src/pages/JobSubmitPage.tsx frontend/src/pages/JobDetailPage.tsx \
  frontend/src/pages/SettingsPage.tsx
git commit -m "feat(p3-m7): add layout, routing, and protected routes"
```

---

### Task 8: Project list page

**Files:**
- Modify: `frontend/src/pages/ProjectListPage.tsx`
- Test: `frontend/src/__tests__/ProjectListPage.test.tsx`

- [ ] **Step 1: Write the failing test**

```tsx
// frontend/src/__tests__/ProjectListPage.test.tsx
import { render, screen } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter } from "react-router";
import type { ReactNode } from "react";

vi.mock("../auth/AuthContext", () => ({
  useAuth: () => ({
    user: { id: "u1", email: "test@test.com" },
    isAuthenticated: true,
    login: vi.fn(),
    register: vi.fn(),
    logout: vi.fn(),
  }),
}));

function Wrapper({ children }: { children: ReactNode }) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return (
    <QueryClientProvider client={qc}>
      <BrowserRouter>{children}</BrowserRouter>
    </QueryClientProvider>
  );
}

describe("ProjectListPage", () => {
  it("shows loading state initially", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(
      () => new Promise(() => {}),
    );

    const { ProjectListPage } = await import("../pages/ProjectListPage");
    render(<ProjectListPage />, { wrapper: Wrapper });

    expect(screen.getByText(/loading/i)).toBeInTheDocument();
  });

  it("renders project cards when data loads", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue({
      ok: true,
      json: () =>
        Promise.resolve({
          projects: [
            {
              id: "p1",
              git_url: "https://github.com/test/repo",
              base_url: "http://localhost:3000",
              runner_mode: "managed",
              created_at: "2026-01-01T00:00:00",
            },
          ],
          total: 1,
        }),
    } as Response);

    const { ProjectListPage } = await import("../pages/ProjectListPage");
    render(<ProjectListPage />, { wrapper: Wrapper });

    expect(
      await screen.findByText("https://github.com/test/repo"),
    ).toBeInTheDocument();
  });

  it("shows empty state when no projects", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue({
      ok: true,
      json: () => Promise.resolve({ projects: [], total: 0 }),
    } as Response);

    const { ProjectListPage } = await import("../pages/ProjectListPage");
    render(<ProjectListPage />, { wrapper: Wrapper });

    expect(await screen.findByText(/no projects/i)).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/__tests__/ProjectListPage.test.tsx`
Expected: FAIL — ProjectListPage is a stub with no query logic

- [ ] **Step 3: Implement ProjectListPage**

```tsx
// frontend/src/pages/ProjectListPage.tsx
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { api } from "../api/client";

export function ProjectListPage() {
  const { data, isLoading, error } = useQuery({
    queryKey: ["projects"],
    queryFn: () => api.getProjects(),
  });

  if (isLoading) return <p className="text-gray-500">Loading projects...</p>;
  if (error)
    return <p className="text-red-600">Failed to load projects</p>;

  const projects = data?.projects ?? [];

  return (
    <div>
      <div className="mb-6 flex items-center justify-between">
        <h1 className="text-2xl font-bold">Projects</h1>
      </div>
      {projects.length === 0 ? (
        <p className="text-gray-500">
          No projects yet. Create one to get started.
        </p>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {projects.map((p) => (
            <Link
              key={p.id}
              to={`/projects/${p.id}`}
              className="block rounded-lg border bg-white p-4 shadow-sm hover:shadow-md"
            >
              <p className="truncate font-medium text-gray-900">{p.git_url}</p>
              <p className="mt-1 text-sm text-gray-500">{p.base_url}</p>
              <div className="mt-2 flex items-center gap-2">
                <span className="inline-block rounded bg-gray-100 px-2 py-0.5 text-xs text-gray-600">
                  {p.runner_mode}
                </span>
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd frontend && npx vitest run src/__tests__/ProjectListPage.test.tsx`
Expected: All 3 tests PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/pages/ProjectListPage.tsx \
  frontend/src/__tests__/ProjectListPage.test.tsx
git commit -m "feat(p3-m7): implement project list page with TanStack Query"
```

---

### Task 9: Project detail page

**Files:**
- Modify: `frontend/src/pages/ProjectDetailPage.tsx`
- Test: `frontend/src/__tests__/ProjectDetailPage.test.tsx`

- [ ] **Step 1: Write the failing test**

```tsx
// frontend/src/__tests__/ProjectDetailPage.test.tsx
import { render, screen } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes } from "react-router";
import type { ReactNode } from "react";

vi.mock("../auth/AuthContext", () => ({
  useAuth: () => ({
    user: { id: "u1", email: "test@test.com" },
    isAuthenticated: true,
    login: vi.fn(),
    register: vi.fn(),
    logout: vi.fn(),
  }),
}));

function Wrapper({ children }: { children: ReactNode }) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return (
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={["/projects/p1"]}>
        <Routes>
          <Route path="/projects/:projectId" element={children} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

const PROJECT = {
  id: "p1",
  git_url: "https://github.com/test/repo",
  base_url: "http://localhost:3000",
  runner_mode: "managed",
  created_at: "2026-01-01T00:00:00",
};

const JOBS = {
  jobs: [
    {
      id: "j1",
      project_id: "p1",
      mode: "run",
      status: "completed",
      prompt: "test login flow",
      scope: null,
      force_rerun: false,
      sandbox_id: null,
      created_at: "2026-01-02T00:00:00",
      completed_at: "2026-01-02T00:05:00",
    },
  ],
  total: 1,
};

describe("ProjectDetailPage", () => {
  it("shows project info and recent jobs", async () => {
    let callIndex = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation(() => {
      const responses = [PROJECT, JOBS];
      return Promise.resolve({
        ok: true,
        json: () => Promise.resolve(responses[callIndex++]),
      } as Response);
    });

    const { ProjectDetailPage } = await import("../pages/ProjectDetailPage");
    render(<ProjectDetailPage />, { wrapper: Wrapper });

    expect(
      await screen.findByText("https://github.com/test/repo"),
    ).toBeInTheDocument();
    expect(screen.getByText("completed")).toBeInTheDocument();
  });

  it("has a link to submit a new job", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue({
      ok: true,
      json: () => Promise.resolve(PROJECT),
    } as Response);
    vi.spyOn(globalThis, "fetch").mockResolvedValue({
      ok: true,
      json: () => Promise.resolve(JOBS),
    } as Response);

    const { ProjectDetailPage } = await import("../pages/ProjectDetailPage");
    render(<ProjectDetailPage />, { wrapper: Wrapper });

    expect(
      await screen.findByRole("link", { name: /new job/i }),
    ).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/__tests__/ProjectDetailPage.test.tsx`
Expected: FAIL — ProjectDetailPage is a stub

- [ ] **Step 3: Implement ProjectDetailPage**

```tsx
// frontend/src/pages/ProjectDetailPage.tsx
import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router";
import { api } from "../api/client";

const STATUS_COLORS: Record<string, string> = {
  completed: "bg-green-100 text-green-800",
  failed: "bg-red-100 text-red-800",
  running: "bg-blue-100 text-blue-800",
  queued: "bg-yellow-100 text-yellow-800",
  cancelled: "bg-gray-100 text-gray-800",
  awaiting_feedback: "bg-purple-100 text-purple-800",
};

export function ProjectDetailPage() {
  const { projectId } = useParams<{ projectId: string }>();

  const projectQ = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => api.getProject(projectId!),
    enabled: !!projectId,
  });

  const jobsQ = useQuery({
    queryKey: ["project-jobs", projectId],
    queryFn: () => api.getProjectJobs(projectId!),
    enabled: !!projectId,
  });

  if (projectQ.isLoading) return <p className="text-gray-500">Loading...</p>;
  if (projectQ.error) return <p className="text-red-600">Project not found</p>;

  const project = projectQ.data!;
  const jobs = jobsQ.data?.jobs ?? [];

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-2xl font-bold">{project.git_url}</h1>
          <p className="mt-1 text-sm text-gray-500">{project.base_url}</p>
        </div>
        <Link
          to={`/projects/${projectId}/submit`}
          className="rounded bg-blue-600 px-4 py-2 text-sm text-white hover:bg-blue-700"
        >
          New job
        </Link>
      </div>

      <section>
        <h2 className="mb-3 text-lg font-semibold">Configuration</h2>
        <dl className="grid grid-cols-2 gap-2 rounded border bg-white p-4">
          <dt className="text-sm font-medium text-gray-500">Runner mode</dt>
          <dd className="text-sm">{project.runner_mode}</dd>
          <dt className="text-sm font-medium text-gray-500">Created</dt>
          <dd className="text-sm">
            {new Date(project.created_at).toLocaleDateString()}
          </dd>
        </dl>
      </section>

      <section>
        <h2 className="mb-3 text-lg font-semibold">Recent jobs</h2>
        {jobsQ.isLoading && <p className="text-gray-500">Loading jobs...</p>}
        {jobs.length === 0 && !jobsQ.isLoading && (
          <p className="text-gray-500">No jobs yet.</p>
        )}
        <div className="space-y-2">
          {jobs.map((j) => (
            <Link
              key={j.id}
              to={`/jobs/${j.id}`}
              className="flex items-center justify-between rounded border bg-white p-3 hover:shadow-sm"
            >
              <div>
                <span className="text-sm font-medium">{j.mode}</span>
                {j.prompt && (
                  <span className="ml-2 text-sm text-gray-500">
                    {j.prompt.length > 60
                      ? j.prompt.slice(0, 60) + "..."
                      : j.prompt}
                  </span>
                )}
              </div>
              <div className="flex items-center gap-3">
                <span
                  className={`rounded px-2 py-0.5 text-xs font-medium ${STATUS_COLORS[j.status] ?? "bg-gray-100 text-gray-800"}`}
                >
                  {j.status}
                </span>
                <span className="text-xs text-gray-400">
                  {new Date(j.created_at).toLocaleString()}
                </span>
              </div>
            </Link>
          ))}
        </div>
      </section>
    </div>
  );
}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd frontend && npx vitest run src/__tests__/ProjectDetailPage.test.tsx`
Expected: All 2 tests PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/pages/ProjectDetailPage.tsx \
  frontend/src/__tests__/ProjectDetailPage.test.tsx
git commit -m "feat(p3-m7): implement project detail page with config and jobs"
```

---

### Task 10: Job submit form

**Files:**
- Modify: `frontend/src/pages/JobSubmitPage.tsx`
- Test: `frontend/src/__tests__/JobSubmitPage.test.tsx`

- [ ] **Step 1: Write the failing test**

```tsx
// frontend/src/__tests__/JobSubmitPage.test.tsx
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, it, expect, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes } from "react-router";
import type { ReactNode } from "react";

const mockNavigate = vi.fn();

vi.mock("../auth/AuthContext", () => ({
  useAuth: () => ({
    user: { id: "u1", email: "test@test.com" },
    isAuthenticated: true,
    login: vi.fn(),
    register: vi.fn(),
    logout: vi.fn(),
  }),
}));
vi.mock("react-router", async () => {
  const actual = await vi.importActual("react-router");
  return { ...actual, useNavigate: () => mockNavigate };
});

function Wrapper({ children }: { children: ReactNode }) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return (
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={["/projects/p1/submit"]}>
        <Routes>
          <Route path="/projects/:projectId/submit" element={children} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("JobSubmitPage", () => {
  it("renders mode selector and prompt textarea", async () => {
    const { JobSubmitPage } = await import("../pages/JobSubmitPage");
    render(<JobSubmitPage />, { wrapper: Wrapper });

    expect(screen.getByLabelText(/mode/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/prompt/i)).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /submit/i }),
    ).toBeInTheDocument();
  });

  it("submits job and navigates to job detail", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockResolvedValue({
      ok: true,
      json: () =>
        Promise.resolve({
          id: "j-new",
          project_id: "p1",
          mode: "run",
          status: "queued",
          prompt: "test the login flow",
          scope: null,
          force_rerun: false,
          sandbox_id: null,
          created_at: "2026-01-01T00:00:00",
          completed_at: null,
        }),
    } as Response);

    const { JobSubmitPage } = await import("../pages/JobSubmitPage");
    render(<JobSubmitPage />, { wrapper: Wrapper });

    await user.type(screen.getByLabelText(/prompt/i), "test the login flow");
    await user.click(screen.getByRole("button", { name: /submit/i }));

    expect(globalThis.fetch).toHaveBeenCalledWith(
      "/api/projects/p1/jobs",
      expect.objectContaining({ method: "POST" }),
    );
  });

  it("offers run, repair, and explore modes", async () => {
    const { JobSubmitPage } = await import("../pages/JobSubmitPage");
    render(<JobSubmitPage />, { wrapper: Wrapper });

    const select = screen.getByLabelText(/mode/i);
    expect(select).toBeInTheDocument();
    const options = select.querySelectorAll("option");
    const values = Array.from(options).map((o) => o.getAttribute("value"));
    expect(values).toContain("run");
    expect(values).toContain("repair");
    expect(values).toContain("explore");
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/__tests__/JobSubmitPage.test.tsx`
Expected: FAIL — JobSubmitPage is a stub

- [ ] **Step 3: Implement JobSubmitPage**

```tsx
// frontend/src/pages/JobSubmitPage.tsx
import { type FormEvent, useState } from "react";
import { useNavigate, useParams } from "react-router";
import { useMutation } from "@tanstack/react-query";
import { api } from "../api/client";

export function JobSubmitPage() {
  const { projectId } = useParams<{ projectId: string }>();
  const navigate = useNavigate();
  const [mode, setMode] = useState("run");
  const [prompt, setPrompt] = useState("");
  const [error, setError] = useState<string | null>(null);

  const [scope, setScope] = useState("");

  const mutation = useMutation({
    mutationFn: () =>
      api.createJob(projectId!, {
        mode,
        prompt: prompt || undefined,
        scope: scope ? scope.split(",").map((s) => s.trim()).filter(Boolean) : undefined,
      }),
    onSuccess: (job) => navigate(`/jobs/${job.id}`),
    onError: (err) =>
      setError(err instanceof Error ? err.message : "Submit failed"),
  });

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    mutation.mutate();
  }

  return (
    <div className="mx-auto max-w-lg">
      <h1 className="mb-6 text-2xl font-bold">Submit new job</h1>
      <form onSubmit={handleSubmit} className="space-y-4">
        {error && (
          <div role="alert" className="rounded bg-red-50 p-3 text-sm text-red-700">
            {error}
          </div>
        )}
        <div>
          <label htmlFor="mode" className="block text-sm font-medium text-gray-700">
            Mode
          </label>
          <select
            id="mode"
            value={mode}
            onChange={(e) => setMode(e.target.value)}
            className="mt-1 block w-full rounded border border-gray-300 px-3 py-2"
          >
            <option value="run">Run</option>
            <option value="repair">Repair</option>
            <option value="explore">Explore</option>
          </select>
        </div>
        <div>
          <label htmlFor="prompt" className="block text-sm font-medium text-gray-700">
            Prompt
          </label>
          <textarea
            id="prompt"
            rows={4}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="Describe the user flow to test..."
            className="mt-1 block w-full rounded border border-gray-300 px-3 py-2"
          />
        </div>
        <div>
          <label htmlFor="scope" className="block text-sm font-medium text-gray-700">
            Scope (optional route globs, comma-separated)
          </label>
          <input
            id="scope"
            type="text"
            value={scope}
            onChange={(e) => setScope(e.target.value)}
            placeholder="/login, /dashboard/*, /checkout/**"
            className="mt-1 block w-full rounded border border-gray-300 px-3 py-2"
          />
        </div>
        <button
          type="submit"
          disabled={mutation.isPending}
          className="w-full rounded bg-blue-600 py-2 text-white hover:bg-blue-700 disabled:opacity-50"
        >
          {mutation.isPending ? "Submitting..." : "Submit job"}
        </button>
      </form>
    </div>
  );
}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd frontend && npx vitest run src/__tests__/JobSubmitPage.test.tsx`
Expected: All 3 tests PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/pages/JobSubmitPage.tsx \
  frontend/src/__tests__/JobSubmitPage.test.tsx
git commit -m "feat(p3-m7): implement job submit form with mode selector and prompt"
```

---

### Task 11: Job detail page + text-only event timeline

**Files:**
- Modify: `frontend/src/pages/JobDetailPage.tsx`
- Test: `frontend/src/__tests__/JobDetailPage.test.tsx`

- [ ] **Step 1: Write the failing test**

```tsx
// frontend/src/__tests__/JobDetailPage.test.tsx
import { render, screen } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes } from "react-router";
import type { ReactNode } from "react";

vi.mock("../auth/AuthContext", () => ({
  useAuth: () => ({
    user: { id: "u1", email: "test@test.com" },
    isAuthenticated: true,
    login: vi.fn(),
    register: vi.fn(),
    logout: vi.fn(),
  }),
}));

function Wrapper({ children }: { children: ReactNode }) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return (
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={["/jobs/j1"]}>
        <Routes>
          <Route path="/jobs/:jobId" element={children} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

const JOB = {
  id: "j1",
  project_id: "p1",
  mode: "run",
  status: "completed",
  prompt: "test login flow",
  scope: null,
  force_rerun: false,
  sandbox_id: "sb-1",
  created_at: "2026-01-02T00:00:00",
  completed_at: "2026-01-02T00:05:00",
};

const EVENTS = {
  events: [
    {
      event_id: "e1",
      seq: 1,
      type: "JobStarted",
      parent_event_id: null,
      payload: { job_id: "j1" },
      created_at: "2026-01-02T00:00:00",
    },
    {
      event_id: "e2",
      seq: 2,
      type: "FlowDiscovered",
      parent_event_id: null,
      payload: { route: "/login", intent: "login flow" },
      created_at: "2026-01-02T00:00:05",
    },
    {
      event_id: "e3",
      seq: 3,
      type: "JobCompleted",
      parent_event_id: null,
      payload: { status: "completed" },
      created_at: "2026-01-02T00:05:00",
    },
  ],
};

describe("JobDetailPage", () => {
  it("shows job status and prompt", async () => {
    let callIndex = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation(() => {
      const responses = [JOB, EVENTS];
      return Promise.resolve({
        ok: true,
        json: () => Promise.resolve(responses[callIndex++]),
      } as Response);
    });

    const { JobDetailPage } = await import("../pages/JobDetailPage");
    render(<JobDetailPage />, { wrapper: Wrapper });

    expect(await screen.findByText("completed")).toBeInTheDocument();
    expect(screen.getByText("test login flow")).toBeInTheDocument();
  });

  it("renders event timeline entries", async () => {
    let callIndex = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation(() => {
      const responses = [JOB, EVENTS];
      return Promise.resolve({
        ok: true,
        json: () => Promise.resolve(responses[callIndex++]),
      } as Response);
    });

    const { JobDetailPage } = await import("../pages/JobDetailPage");
    render(<JobDetailPage />, { wrapper: Wrapper });

    expect(await screen.findByText("JobStarted")).toBeInTheDocument();
    expect(screen.getByText("FlowDiscovered")).toBeInTheDocument();
    expect(screen.getByText("JobCompleted")).toBeInTheDocument();
  });

  it("shows event sequence numbers", async () => {
    let callIndex = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation(() => {
      const responses = [JOB, EVENTS];
      return Promise.resolve({
        ok: true,
        json: () => Promise.resolve(responses[callIndex++]),
      } as Response);
    });

    const { JobDetailPage } = await import("../pages/JobDetailPage");
    render(<JobDetailPage />, { wrapper: Wrapper });

    expect(await screen.findByText("#1")).toBeInTheDocument();
    expect(screen.getByText("#2")).toBeInTheDocument();
    expect(screen.getByText("#3")).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/__tests__/JobDetailPage.test.tsx`
Expected: FAIL — JobDetailPage is a stub

- [ ] **Step 3: Implement JobDetailPage**

```tsx
// frontend/src/pages/JobDetailPage.tsx
import { useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useParams } from "react-router";
import { api } from "../api/client";
import type { JobEvent } from "../api/types";

const STATUS_COLORS: Record<string, string> = {
  completed: "bg-green-100 text-green-800",
  failed: "bg-red-100 text-red-800",
  running: "bg-blue-100 text-blue-800",
  queued: "bg-yellow-100 text-yellow-800",
  cancelled: "bg-gray-100 text-gray-800",
  awaiting_feedback: "bg-purple-100 text-purple-800",
};

function EventRow({ event }: { event: JobEvent }) {
  return (
    <li className="flex items-start gap-3 border-b py-2 last:border-b-0">
      <span className="mt-0.5 shrink-0 text-xs text-gray-400">#{event.seq}</span>
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <span className="font-mono text-sm font-medium">{event.type}</span>
          <span className="text-xs text-gray-400">
            {new Date(event.created_at).toLocaleTimeString()}
          </span>
        </div>
        {event.payload && Object.keys(event.payload).length > 0 && (
          <pre className="mt-1 overflow-x-auto rounded bg-gray-50 p-2 text-xs text-gray-600">
            {JSON.stringify(event.payload, null, 2)}
          </pre>
        )}
      </div>
    </li>
  );
}

export function JobDetailPage() {
  const { jobId } = useParams<{ jobId: string }>();
  const [events, setEvents] = useState<JobEvent[]>([]);
  const lastSeq = useRef(0);

  const jobQ = useQuery({
    queryKey: ["job", jobId],
    queryFn: () => api.getJob(jobId!),
    enabled: !!jobId,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "running" || status === "queued" ? 3000 : false;
    },
  });

  const isActive =
    jobQ.data?.status === "running" || jobQ.data?.status === "queued";

  useQuery({
    queryKey: ["job-events", jobId, lastSeq.current],
    queryFn: async () => {
      const resp = await api.getJobEvents(jobId!, lastSeq.current);
      if (resp.events.length > 0) {
        setEvents((prev) => [...prev, ...resp.events]);
        lastSeq.current = resp.events[resp.events.length - 1].seq;
      }
      return resp;
    },
    enabled: !!jobId,
    refetchInterval: isActive ? 3000 : false,
  });

  if (jobQ.isLoading) return <p className="text-gray-500">Loading...</p>;
  if (jobQ.error) return <p className="text-red-600">Job not found</p>;

  const job = jobQ.data!;

  return (
    <div className="space-y-6">
      <div>
        <div className="flex items-center gap-3">
          <h1 className="text-2xl font-bold">Job</h1>
          <span
            className={`rounded px-2 py-0.5 text-xs font-medium ${STATUS_COLORS[job.status] ?? "bg-gray-100"}`}
          >
            {job.status}
          </span>
          <span className="text-sm text-gray-500">{job.mode}</span>
        </div>
        {job.prompt && <p className="mt-2 text-gray-700">{job.prompt}</p>}
        <p className="mt-1 text-xs text-gray-400">
          Started {new Date(job.created_at).toLocaleString()}
          {job.completed_at &&
            ` • Completed ${new Date(job.completed_at).toLocaleString()}`}
        </p>
      </div>

      <section>
        <h2 className="mb-3 text-lg font-semibold">Event timeline</h2>
        {eventsQ.isLoading && (
          <p className="text-gray-500">Loading events...</p>
        )}
        {events.length === 0 && !eventsQ.isLoading && (
          <p className="text-gray-500">No events yet.</p>
        )}
        <ul className="rounded border bg-white divide-y">
          {events.map((ev) => (
            <EventRow key={ev.event_id} event={ev} />
          ))}
        </ul>
      </section>
    </div>
  );
}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd frontend && npx vitest run src/__tests__/JobDetailPage.test.tsx`
Expected: All 3 tests PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/pages/JobDetailPage.tsx \
  frontend/src/__tests__/JobDetailPage.test.tsx
git commit -m "feat(p3-m7): implement job detail page with text-only event timeline"
```

---

### Task 12: Settings page

**Files:**
- Modify: `frontend/src/pages/SettingsPage.tsx`
- Test: `frontend/src/__tests__/SettingsPage.test.tsx`

- [ ] **Step 1: Write the failing test**

```tsx
// frontend/src/__tests__/SettingsPage.test.tsx
import { render, screen } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter } from "react-router";
import type { ReactNode } from "react";

vi.mock("../auth/AuthContext", () => ({
  useAuth: () => ({
    user: { id: "u1", email: "test@test.com" },
    isAuthenticated: true,
    login: vi.fn(),
    register: vi.fn(),
    logout: vi.fn(),
  }),
}));

function Wrapper({ children }: { children: ReactNode }) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return (
    <QueryClientProvider client={qc}>
      <BrowserRouter>{children}</BrowserRouter>
    </QueryClientProvider>
  );
}

describe("SettingsPage", () => {
  it("displays user email", async () => {
    const { SettingsPage } = await import("../pages/SettingsPage");
    render(<SettingsPage />, { wrapper: Wrapper });

    expect(screen.getByText("test@test.com")).toBeInTheDocument();
  });

  it("shows quota usage when loaded", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue({
      ok: true,
      json: () =>
        Promise.resolve({
          concurrent_jobs: 1,
          concurrent_limit: 2,
          monthly_jobs: 10,
          monthly_limit: 50,
          daily_walltime_s: 3600,
          daily_walltime_limit_s: 14400,
          artifact_storage_bytes: 1073741824,
          artifact_storage_limit_bytes: 21474836480,
        }),
    } as Response);

    const { SettingsPage } = await import("../pages/SettingsPage");
    render(<SettingsPage />, { wrapper: Wrapper });

    expect(await screen.findByText(/10.*\/.*50/)).toBeInTheDocument();
  });

  it("has account section heading", async () => {
    const { SettingsPage } = await import("../pages/SettingsPage");
    render(<SettingsPage />, { wrapper: Wrapper });

    expect(
      screen.getByRole("heading", { name: /account/i }),
    ).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/__tests__/SettingsPage.test.tsx`
Expected: FAIL — SettingsPage is a stub

- [ ] **Step 3: Implement SettingsPage**

```tsx
// frontend/src/pages/SettingsPage.tsx
import { useQuery } from "@tanstack/react-query";
import { useAuth } from "../auth/AuthContext";
import { api } from "../api/client";

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1048576) return `${(bytes / 1024).toFixed(1)} KB`;
  if (bytes < 1073741824) return `${(bytes / 1048576).toFixed(1)} MB`;
  return `${(bytes / 1073741824).toFixed(1)} GB`;
}

function formatTime(seconds: number): string {
  const hours = Math.floor(seconds / 3600);
  const mins = Math.floor((seconds % 3600) / 60);
  return `${hours}h ${mins}m`;
}

export function SettingsPage() {
  const { user } = useAuth();

  const quotaQ = useQuery({
    queryKey: ["quotas"],
    queryFn: () => api.getQuotas(),
  });

  const quota = quotaQ.data;

  return (
    <div className="space-y-8">
      <section>
        <h2 className="mb-4 text-xl font-bold">Account</h2>
        <dl className="grid grid-cols-2 gap-2 rounded border bg-white p-4">
          <dt className="text-sm font-medium text-gray-500">Email</dt>
          <dd className="text-sm">{user?.email}</dd>
          <dt className="text-sm font-medium text-gray-500">User ID</dt>
          <dd className="font-mono text-sm text-gray-600">{user?.id}</dd>
        </dl>
      </section>

      <section>
        <h2 className="mb-4 text-xl font-bold">Usage &amp; Quotas</h2>
        {quotaQ.isLoading && <p className="text-gray-500">Loading quotas...</p>}
        {quotaQ.error && <p className="text-red-600">Failed to load quotas</p>}
        {quota && (
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="rounded border bg-white p-4">
              <p className="text-sm font-medium text-gray-500">Concurrent jobs</p>
              <p className="text-lg">
                {quota.concurrent_jobs} / {quota.concurrent_limit}
              </p>
            </div>
            <div className="rounded border bg-white p-4">
              <p className="text-sm font-medium text-gray-500">Monthly jobs</p>
              <p className="text-lg">
                {quota.monthly_jobs} / {quota.monthly_limit}
              </p>
            </div>
            <div className="rounded border bg-white p-4">
              <p className="text-sm font-medium text-gray-500">Daily walltime</p>
              <p className="text-lg">
                {formatTime(quota.daily_walltime_s)} /{" "}
                {formatTime(quota.daily_walltime_limit_s)}
              </p>
            </div>
            <div className="rounded border bg-white p-4">
              <p className="text-sm font-medium text-gray-500">Artifact storage</p>
              <p className="text-lg">
                {formatBytes(quota.artifact_storage_bytes)} /{" "}
                {formatBytes(quota.artifact_storage_limit_bytes)}
              </p>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd frontend && npx vitest run src/__tests__/SettingsPage.test.tsx`
Expected: All 3 tests PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/pages/SettingsPage.tsx \
  frontend/src/__tests__/SettingsPage.test.tsx
git commit -m "feat(p3-m7): implement settings page with account info and quota display"
```

---

### Task 13: Static file serving + build integration

**Files:**
- Modify: `e2e_agent/service/app.py`
- Test: `tests/test_ui_serving.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_ui_serving.py
"""Tests for static frontend serving from FastAPI."""

from __future__ import annotations

import os
import tempfile

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.fixture
async def app_with_static(api_app, tmp_path):
    """Create a fake frontend dist dir and configure the app to serve it."""
    dist = tmp_path / "dist"
    dist.mkdir()
    index = dist / "index.html"
    index.write_text("<!doctype html><html><body>e2e-agent UI</body></html>")
    assets = dist / "assets"
    assets.mkdir()
    js = assets / "main.js"
    js.write_text("console.log('ok');")

    api_app.state.config.frontend_dist_dir = str(dist)

    from e2e_agent.service.static import mount_frontend

    mount_frontend(api_app)
    return api_app


class TestStaticServing:
    async def test_root_serves_index_html(self, app_with_static):
        async with AsyncClient(
            transport=ASGITransport(app=app_with_static), base_url="http://test"
        ) as client:
            resp = await client.get("/")
            assert resp.status_code == 200
            assert "e2e-agent UI" in resp.text

    async def test_spa_fallback_for_client_routes(self, app_with_static):
        async with AsyncClient(
            transport=ASGITransport(app=app_with_static), base_url="http://test"
        ) as client:
            resp = await client.get("/projects/some-uuid")
            assert resp.status_code == 200
            assert "e2e-agent UI" in resp.text

    async def test_static_asset(self, app_with_static):
        async with AsyncClient(
            transport=ASGITransport(app=app_with_static), base_url="http://test"
        ) as client:
            resp = await client.get("/assets/main.js")
            assert resp.status_code == 200
            assert "console.log" in resp.text

    async def test_api_routes_still_work(self, app_with_static, api_user):
        _, token = api_user
        async with AsyncClient(
            transport=ASGITransport(app=app_with_static), base_url="http://test"
        ) as client:
            resp = await client.get(
                "/api/me/quotas", headers={"Authorization": f"Bearer {token}"}
            )
            assert resp.status_code == 200
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_ui_serving.py -v`
Expected: FAIL — `e2e_agent.service.static` does not exist

- [ ] **Step 3: Add frontend_dist_dir to ServiceConfig**

Add to `e2e_agent/service/config.py`:

```python
frontend_dist_dir: str | None = None
```

- [ ] **Step 4: Create static module**

The SPA needs a catch-all: any path that isn't `/api/*` or `/health`/`/ready` should
return `index.html` so React Router can handle client-side routing. Static assets
(JS/CSS) are served from `assets/` sub-directory.

```python
# e2e_agent/service/static.py
"""Optional static file serving for the frontend SPA."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, HTMLResponse
from starlette.staticfiles import StaticFiles


def mount_frontend(app: FastAPI) -> None:
    dist_dir = getattr(app.state.config, "frontend_dist_dir", None)
    if not dist_dir or not os.path.isdir(dist_dir):
        return

    dist = Path(dist_dir)
    index = dist / "index.html"

    app.mount("/assets", StaticFiles(directory=str(dist / "assets")), name="static-assets")

    if index.exists():
        index_html = index.read_text()

        @app.get("/{path:path}", include_in_schema=False)
        async def spa_fallback(path: str) -> HTMLResponse:
            file = dist / path
            if file.is_file() and not path.startswith("api/"):
                return FileResponse(str(file))
            return HTMLResponse(index_html)
```

- [ ] **Step 5: Wire into app.py**

Add at the end of `create_app()` in `e2e_agent/service/app.py`:

```python
from e2e_agent.service.static import mount_frontend
mount_frontend(app)
```

- [ ] **Step 6: Run tests to verify they pass**

Run: `python -m pytest tests/test_ui_serving.py -v`
Expected: All 3 tests PASS

- [ ] **Step 7: Run full test suite**

Run: `python -m pytest -q && cd frontend && npx vitest run`
Expected: All Python and frontend tests PASS

- [ ] **Step 8: Lint check**

Run: `ruff check e2e_agent/service/static.py e2e_agent/service/config.py && ruff format --check e2e_agent/service/static.py`
Expected: Clean

- [ ] **Step 9: Commit**

```bash
git add e2e_agent/service/static.py e2e_agent/service/config.py \
  e2e_agent/service/app.py tests/test_ui_serving.py
git commit -m "feat(p3-m7): add static file serving for frontend SPA"
```

---

## Post-implementation verification

After all tasks are done, run:

```bash
python -m pytest -q
cd frontend && npx vitest run && npx tsc -b
ruff check . && ruff format --check .
```

All tests should pass, TypeScript should compile, and linting should be clean.
