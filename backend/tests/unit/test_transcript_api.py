from collections.abc import Generator

import httpx
import pytest
from fastapi import Depends
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.api.dependencies import get_transcript_service
from backend.db.base import Base
from backend.db.models import ProcessingJob, Transcript
from backend.db.session import get_db_session
from backend.main import create_app
from backend.repositories.processing_jobs import ProcessingJobRepository
from backend.repositories.transcripts import TranscriptRepository
from backend.services.transcripts import TranscriptService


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
    enqueued_job_ids: list[str] = []

    def override_db_session() -> Generator[Session]:
        with session_factory() as session:
            yield session

    def override_transcript_service(
        session: Session = Depends(get_db_session),
    ) -> TranscriptService:
        return TranscriptService(
            TranscriptRepository(session),
            ProcessingJobRepository(session),
            enqueued_job_ids.append,
        )

    app.dependency_overrides[get_db_session] = override_db_session
    app.dependency_overrides[get_transcript_service] = override_transcript_service
    app.state.enqueued_job_ids = enqueued_job_ids
    return app


@pytest.mark.anyio
async def test_post_transcripts_stores_transcript(app, session_factory):
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.post(
            "/transcripts",
            json={
                "transcript": "User: I prefer backend roles.",
                "metadata": {"source": "manual"},
                "idempotency_key": "manual-1",
            },
        )

    assert response.status_code == 201
    payload = response.json()
    assert payload["status"] == "queued"
    assert payload["transcript_id"].startswith("tr_")
    assert payload["job_id"].startswith("job_")
    assert app.state.enqueued_job_ids == [payload["job_id"]]

    with session_factory() as session:
        transcript = session.scalar(select(Transcript))
        job = session.scalar(select(ProcessingJob))

    assert transcript is not None
    assert transcript.id == payload["transcript_id"]
    assert transcript.content == "User: I prefer backend roles."
    assert transcript.metadata_json == {"source": "manual"}
    assert transcript.idempotency_key == "manual-1"
    assert job is not None
    assert job.id == payload["job_id"]
    assert job.transcript_id == payload["transcript_id"]
    assert job.status == "queued"


@pytest.mark.anyio
async def test_post_transcripts_reuses_duplicate_transcript(app, session_factory):
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        first_response = await client.post(
            "/transcripts",
            json={
                "transcript": "User: Keep duplicate submissions idempotent.",
            },
        )
        second_response = await client.post(
            "/transcripts",
            json={
                "transcript": "User: Keep duplicate submissions idempotent.",
            },
        )

    assert first_response.status_code == 201
    assert second_response.status_code == 200
    assert second_response.json() == first_response.json()

    with session_factory() as session:
        transcript_count = len(session.scalars(select(Transcript)).all())
        job_count = len(session.scalars(select(ProcessingJob)).all())

    assert transcript_count == 1
    assert job_count == 1
    assert app.state.enqueued_job_ids == [first_response.json()["job_id"]]


@pytest.mark.anyio
async def test_post_transcripts_retries_duplicate_when_latest_job_failed(
    app,
    session_factory,
):
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        first_response = await client.post(
            "/transcripts",
            json={
                "transcript": "User: Retry failed memory generation.",
            },
        )

    first_payload = first_response.json()
    with session_factory() as session:
        failed_job = session.get(ProcessingJob, first_payload["job_id"])
        assert failed_job is not None
        failed_job.status = "failed"
        session.commit()

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        second_response = await client.post(
            "/transcripts",
            json={
                "transcript": "User: Retry failed memory generation.",
            },
        )

    assert first_response.status_code == 201
    assert second_response.status_code == 200
    second_payload = second_response.json()
    assert second_payload["transcript_id"] == first_payload["transcript_id"]
    assert second_payload["job_id"] != first_payload["job_id"]
    assert second_payload["status"] == "queued"

    with session_factory() as session:
        transcript_count = len(session.scalars(select(Transcript)).all())
        jobs = session.scalars(select(ProcessingJob)).all()

    assert transcript_count == 1
    assert len(jobs) == 2
    assert app.state.enqueued_job_ids == [
        first_payload["job_id"],
        second_payload["job_id"],
    ]


@pytest.mark.anyio
async def test_post_transcripts_rejects_blank_transcript(app):
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.post(
            "/transcripts",
            json={
                "transcript": "   ",
            },
        )

    assert response.status_code == 422


@pytest.mark.anyio
async def test_api_post_transcripts_route_is_mounted(app):
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.post(
            "/api/transcripts",
            json={
                "transcript": "User: API prefixed route works.",
            },
        )

    assert response.status_code == 201
    assert response.json()["status"] == "queued"
