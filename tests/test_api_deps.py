# tests/test_api_deps.py
"""Tests for API ownership dependencies and test fixtures."""

from __future__ import annotations

import uuid

import pytest

from e2e_agent.service.models import Job, Project
from tests.conftest import auth_headers


class TestApiFixtures:
    async def test_api_app_has_engine(self, api_app):
        assert api_app.state.engine is not None

    async def test_api_client_can_reach_health(self, api_client):
        resp = await api_client.get("/health")
        assert resp.status_code == 200

    async def test_api_user_has_token(self, api_user):
        user, token = api_user
        assert user.email == "test@example.com"
        assert isinstance(token, str)

    async def test_auth_headers_has_bearer(self):
        headers = auth_headers("tok123")
        assert headers["Authorization"] == "Bearer tok123"


class TestLoadUserProject:
    async def test_returns_owned_project(self, api_app, api_user):
        from e2e_agent.service.routers.deps import load_user_project

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://github.com/u/r",
                base_url="https://app.test",
            )
            session.add(project)
            await session.commit()
            await session.refresh(project)
            result = await load_user_project(project.id, user, session)
            assert result.id == project.id

    async def test_raises_404_for_missing_project(self, api_app, api_user):
        from fastapi import HTTPException

        from e2e_agent.service.routers.deps import load_user_project

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            with pytest.raises(HTTPException) as exc_info:
                await load_user_project(uuid.uuid4(), user, session)
            assert exc_info.value.status_code == 404

    async def test_raises_404_for_other_users_project(self, api_app, api_user):
        from fastapi import HTTPException

        from e2e_agent.service.routers.deps import load_user_project

        user, _ = api_user
        other_user_id = uuid.uuid4()
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=other_user_id,
                git_url="https://github.com/other/r",
                base_url="https://other.test",
            )
            session.add(project)
            await session.commit()
            await session.refresh(project)
            with pytest.raises(HTTPException) as exc_info:
                await load_user_project(project.id, user, session)
            assert exc_info.value.status_code == 404


class TestLoadUserJob:
    async def test_returns_owned_job(self, api_app, api_user):
        from e2e_agent.service.routers.deps import load_user_job

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://github.com/u/r",
                base_url="https://app.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run")
            session.add(job)
            await session.commit()
            await session.refresh(job)
            result_job, result_project = await load_user_job(job.id, user, session)
            assert result_job.id == job.id
            assert result_project.id == project.id

    async def test_raises_404_for_missing_job(self, api_app, api_user):
        from fastapi import HTTPException

        from e2e_agent.service.routers.deps import load_user_job

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            with pytest.raises(HTTPException) as exc_info:
                await load_user_job(uuid.uuid4(), user, session)
            assert exc_info.value.status_code == 404

    async def test_raises_404_for_other_users_job(self, api_app, api_user):
        from fastapi import HTTPException

        from e2e_agent.service.routers.deps import load_user_job

        user, _ = api_user
        other_user_id = uuid.uuid4()
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=other_user_id,
                git_url="https://github.com/x/y",
                base_url="https://x.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run")
            session.add(job)
            await session.commit()
            await session.refresh(job)
            with pytest.raises(HTTPException) as exc_info:
                await load_user_job(job.id, user, session)
            assert exc_info.value.status_code == 404
