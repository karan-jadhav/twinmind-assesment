from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from backend.db.models import Transcript


class TranscriptRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def find_existing(
        self,
        *,
        idempotency_key: str,
        content_hash: str,
    ) -> Transcript | None:
        statement = select(Transcript).where(
            or_(
                Transcript.idempotency_key == idempotency_key,
                Transcript.content_hash == content_hash,
            )
        )
        return self.session.scalar(statement)

    def add(self, transcript: Transcript) -> Transcript:
        self.session.add(transcript)
        return transcript

    def get(self, transcript_id: str) -> Transcript | None:
        return self.session.get(Transcript, transcript_id)
