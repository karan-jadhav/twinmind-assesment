from hashlib import sha256

import pytest

import backend.services.transcripts as transcript_service_module
from backend.db.models import ProcessingJob, Transcript
from backend.schemas.transcripts import TranscriptCreateRequest
from backend.services.transcripts import TranscriptService


class FakeSession:
    def __init__(self) -> None:
        self.committed = False
        self.flushed = False

    def commit(self) -> None:
        self.committed = True

    def flush(self) -> None:
        self.flushed = True


class FakeTranscriptRepository:
    def __init__(self) -> None:
        self.session = FakeSession()
        self.transcript: Transcript | None = None

    def find_existing(self, *, idempotency_key: str, content_hash: str):
        return None

    def add(self, transcript: Transcript) -> Transcript:
        self.transcript = transcript
        return transcript


class FakeProcessingJobRepository:
    def __init__(self, session: FakeSession) -> None:
        self.session = session
        self.job: ProcessingJob | None = None

    def find_latest_for_transcript(self, transcript_id: str):
        return None

    def add(self, job: ProcessingJob) -> ProcessingJob:
        self.job = job
        return job


@pytest.mark.anyio
async def test_transcript_service_hashes_content_in_thread(monkeypatch):
    calls = []

    async def fake_run_sync(function, *args):
        calls.append((function, args))
        return function(*args)

    monkeypatch.setattr(transcript_service_module.to_thread, "run_sync", fake_run_sync)
    repository = FakeTranscriptRepository()
    job_repository = FakeProcessingJobRepository(repository.session)
    enqueued_job_ids: list[str] = []
    service = TranscriptService(repository, job_repository, enqueued_job_ids.append)

    response, created = await service.ingest_transcript(
        TranscriptCreateRequest(transcript="User: Thread the SHA work.")
    )

    assert created is True
    assert response.transcript_id.startswith("tr_")
    assert response.job_id.startswith("job_")
    assert response.status == "queued"
    assert repository.session.committed is True
    assert repository.session.flushed is True
    assert repository.transcript is not None
    assert job_repository.job is not None
    assert job_repository.job.transcript_id == response.transcript_id
    assert enqueued_job_ids == [response.job_id]
    assert repository.transcript.content_hash == sha256(
        "User: Thread the SHA work.".encode("utf-8")
    ).hexdigest()
    assert calls == [(service._hash_content, ("User: Thread the SHA work.",))]
