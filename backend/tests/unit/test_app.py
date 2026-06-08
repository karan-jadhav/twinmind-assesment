from inspect import iscoroutinefunction

import httpx
import pytest

from backend.api.routes_health import health_check
from backend.api.routes_transcripts import create_transcript, get_transcript_job_status
from backend.db.session import get_db_session, normalize_database_url
from backend.main import create_app


class FakeSession:
    def execute(self, statement):
        return None


def override_db_session():
    yield FakeSession()


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_create_app_serves_health_route():
    app = create_app()
    app.dependency_overrides[get_db_session] = override_db_session

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "checks": {
            "database": "ok",
        },
    }


@pytest.mark.anyio
async def test_api_health_route_is_mounted():
    app = create_app()
    app.dependency_overrides[get_db_session] = override_db_session

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_normalize_database_url_uses_psycopg_driver():
    assert (
        normalize_database_url("postgresql://user:pass@localhost:5432/app")
        == "postgresql+psycopg://user:pass@localhost:5432/app"
    )


def test_normalize_database_url_preserves_explicit_driver():
    assert (
        normalize_database_url("postgresql+psycopg://user:pass@localhost:5432/app")
        == "postgresql+psycopg://user:pass@localhost:5432/app"
    )


def test_route_handlers_are_async():
    assert iscoroutinefunction(health_check)
    assert iscoroutinefunction(create_transcript)
    assert iscoroutinefunction(get_transcript_job_status)
