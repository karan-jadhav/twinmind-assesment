from hashlib import sha256
from typing import cast
from typing import Protocol
from uuid import uuid4

from anyio import to_thread

from backend.db.models import ProcessingJob, Transcript
from backend.repositories.processing_jobs import ProcessingJobRepository
from backend.repositories.transcripts import TranscriptRepository
from backend.schemas.transcripts import (
    TranscriptCreateRequest,
    TranscriptCreateResponse,
    TranscriptJobStatus,
    TranscriptJobStatusResponse,
)


class MemoryJobDispatcher(Protocol):
    def __call__(self, job_id: str) -> None: ...


class TranscriptService:
    def __init__(
        self,
        repository: TranscriptRepository,
        job_repository: ProcessingJobRepository,
        enqueue_memory_generation: MemoryJobDispatcher,
    ) -> None:
        self.repository = repository
        self.job_repository = job_repository
        self.enqueue_memory_generation = enqueue_memory_generation

    async def ingest_transcript(
        self,
        request: TranscriptCreateRequest,
    ) -> tuple[TranscriptCreateResponse, bool]:
        content_hash = await to_thread.run_sync(self._hash_content, request.transcript)
        idempotency_key = request.idempotency_key or content_hash

        existing = self.repository.find_existing(
            idempotency_key=idempotency_key,
            content_hash=content_hash,
        )
        if existing is not None:
            job = self.job_repository.find_latest_for_transcript(existing.id)
            if job is None or job.status == "failed":
                job = self._new_processing_job(existing.id)
                self.job_repository.add(job)
                self.repository.session.commit()
                self.enqueue_memory_generation(job.id)

            return (
                TranscriptCreateResponse(
                    transcript_id=existing.id,
                    job_id=job.id,
                    status=job.status,
                ),
                False,
            )

        transcript = Transcript(
            id=self._new_transcript_id(),
            content=request.transcript,
            metadata_json=request.metadata,
            idempotency_key=idempotency_key,
            content_hash=content_hash,
        )
        job = self._new_processing_job(transcript.id)
        self.repository.add(transcript)
        self.repository.session.flush()
        self.job_repository.add(job)
        self.repository.session.commit()
        self.enqueue_memory_generation(job.id)

        return (
            TranscriptCreateResponse(
                transcript_id=transcript.id,
                job_id=job.id,
                status=job.status,
            ),
            True,
        )

    def get_job_status(self, job_id: str) -> TranscriptJobStatusResponse | None:
        job = self.job_repository.get(job_id)
        if job is None:
            return None

        return TranscriptJobStatusResponse(
            job_id=job.id,
            transcript_id=job.transcript_id,
            status=cast(TranscriptJobStatus, job.status),
            attempts=job.attempts,
            max_attempts=job.max_attempts,
            error_message=job.error_message,
            created_at=job.created_at,
            started_at=job.started_at,
            completed_at=job.completed_at,
            updated_at=job.updated_at,
        )

    def _hash_content(self, content: str) -> str:
        return sha256(content.encode("utf-8")).hexdigest()

    def _new_transcript_id(self) -> str:
        return f"tr_{uuid4().hex[:26]}"

    def _new_processing_job(self, transcript_id: str) -> ProcessingJob:
        return ProcessingJob(
            id=self._new_job_id(),
            transcript_id=transcript_id,
            status="queued",
        )

    def _new_job_id(self) -> str:
        return f"job_{uuid4().hex[:26]}"
