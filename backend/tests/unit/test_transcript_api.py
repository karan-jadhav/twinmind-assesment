from collections.abc import Generator

import httpx
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.db.base import Base
from backend.db.models import Transcript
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
    assert payload["status"] == "stored"
    assert payload["transcript_id"].startswith("tr_")

    with session_factory() as session:
        transcript = session.scalar(select(Transcript))

    assert transcript is not None
    assert transcript.id == payload["transcript_id"]
    assert transcript.content == "User: I prefer backend roles."
    assert transcript.metadata_json == {"source": "manual"}
    assert transcript.idempotency_key == "manual-1"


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

    assert transcript_count == 1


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
    assert response.json()["status"] == "stored"
