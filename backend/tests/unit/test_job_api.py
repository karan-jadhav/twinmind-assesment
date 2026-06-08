from collections.abc import Generator
from datetime import UTC, datetime

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.db.base import Base
from backend.db.models import ProcessingJob, Transcript
from backend.db.session import get_db_session
from backend.main import create_app


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def session_factory():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)


@pytest.fixture
def app(session_factory):
    app = create_app()

    def override_db_session() -> Generator[Session]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_db_session
    return app


def create_job(
    session_factory,
    *,
    status: str = "processing",
    error_message: str | None = None,
) -> None:
    with session_factory() as session:
        transcript = Transcript(
            id="tr_test",
            content="User: Check job status.",
            metadata_json={},
            idempotency_key="key",
            content_hash="hash",
        )
        job = ProcessingJob(
            id="job_test",
            transcript_id=transcript.id,
            status=status,
            attempts=1,
            max_attempts=3,
            error_message=error_message,
            started_at=datetime(2026, 6, 8, 5, 0, tzinfo=UTC),
        )
        session.add_all([transcript, job])
        session.commit()


@pytest.mark.anyio
async def test_get_job_status_returns_processing_job(app, session_factory):
    create_job(session_factory)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/transcripts/jobs/job_test")

    assert response.status_code == 200
    payload = response.json()
    assert payload["job_id"] == "job_test"
    assert payload["transcript_id"] == "tr_test"
    assert payload["status"] == "processing"
    assert payload["attempts"] == 1
    assert payload["max_attempts"] == 3
    assert payload["error_message"] is None
    assert payload["created_at"] is not None
    assert payload["started_at"] is not None
    assert payload["completed_at"] is None
    assert payload["updated_at"] is not None


@pytest.mark.anyio
async def test_get_job_status_returns_not_found_for_unknown_job(app):
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/transcripts/jobs/job_missing")

    assert response.status_code == 404
    assert response.json() == {"detail": "Job not found"}


@pytest.mark.anyio
async def test_api_get_job_status_route_is_mounted(app, session_factory):
    create_job(
        session_factory,
        status="failed",
        error_message="OpenRouter timeout",
    )

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/api/transcripts/jobs/job_test")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "failed"
    assert payload["error_message"] == "OpenRouter timeout"
