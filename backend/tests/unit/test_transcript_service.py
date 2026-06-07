from hashlib import sha256

import pytest

import backend.services.transcripts as transcript_service_module
from backend.db.models import Transcript
from backend.schemas.transcripts import TranscriptCreateRequest
from backend.services.transcripts import TranscriptService


class FakeSession:
    def __init__(self) -> None:
        self.committed = False

    def commit(self) -> None:
        self.committed = True


class FakeTranscriptRepository:
    def __init__(self) -> None:
        self.session = FakeSession()
        self.transcript: Transcript | None = None

    def find_existing(self, *, idempotency_key: str, content_hash: str):
        return None

    def add(self, transcript: Transcript) -> Transcript:
        self.transcript = transcript
        return transcript


@pytest.mark.anyio
async def test_transcript_service_hashes_content_in_thread(monkeypatch):
    calls = []

    async def fake_run_sync(function, *args):
        calls.append((function, args))
        return function(*args)

    monkeypatch.setattr(transcript_service_module.to_thread, "run_sync", fake_run_sync)
    repository = FakeTranscriptRepository()
    service = TranscriptService(repository)

    response, created = await service.ingest_transcript(
        TranscriptCreateRequest(transcript="User: Thread the SHA work.")
    )

    assert created is True
    assert response.transcript_id.startswith("tr_")
    assert repository.session.committed is True
    assert repository.transcript is not None
    assert repository.transcript.content_hash == sha256(
        "User: Thread the SHA work.".encode("utf-8")
    ).hexdigest()
    assert calls == [(service._hash_content, ("User: Thread the SHA work.",))]
