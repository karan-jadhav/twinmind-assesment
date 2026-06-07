from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from backend.db.session import get_db_session
from backend.repositories.health import HealthRepository
from backend.repositories.processing_jobs import ProcessingJobRepository
from backend.repositories.transcripts import TranscriptRepository
from backend.services.health import HealthService
from backend.services.object_storage import ObjectStorageService
from backend.services.transcripts import TranscriptService
from backend.worker.tasks import generate_memories


DatabaseSession = Annotated[Session, Depends(get_db_session)]


def get_health_service(session: DatabaseSession) -> HealthService:
    return HealthService(HealthRepository(session))


HealthServiceDep = Annotated[HealthService, Depends(get_health_service)]


def enqueue_memory_generation_job(job_id: str) -> None:
    generate_memories.delay(job_id)


def get_transcript_service(session: DatabaseSession) -> TranscriptService:
    return TranscriptService(
        TranscriptRepository(session),
        ProcessingJobRepository(session),
        enqueue_memory_generation_job,
    )


TranscriptServiceDep = Annotated[TranscriptService, Depends(get_transcript_service)]


def get_object_storage_service() -> ObjectStorageService:
    return ObjectStorageService()


ObjectStorageServiceDep = Annotated[
    ObjectStorageService,
    Depends(get_object_storage_service),
]
