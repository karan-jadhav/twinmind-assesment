from hashlib import sha256
from uuid import uuid4

from anyio import to_thread

from backend.db.models import Transcript
from backend.repositories.transcripts import TranscriptRepository
from backend.schemas.transcripts import TranscriptCreateRequest, TranscriptCreateResponse


class TranscriptService:
    def __init__(self, repository: TranscriptRepository) -> None:
        self.repository = repository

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
            return (
                TranscriptCreateResponse(
                    transcript_id=existing.id,
                    status="stored",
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
        self.repository.add(transcript)
        self.repository.session.commit()

        return (
            TranscriptCreateResponse(
                transcript_id=transcript.id,
                status="stored",
            ),
            True,
        )

    def _hash_content(self, content: str) -> str:
        return sha256(content.encode("utf-8")).hexdigest()

    def _new_transcript_id(self) -> str:
        return f"tr_{uuid4().hex[:26]}"
