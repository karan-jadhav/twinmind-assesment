from typing import cast

from sqlalchemy import Table, UniqueConstraint

from backend.db.base import Base
from backend.db.models import Transcript


def test_transcript_model_table_shape():
    table = cast(Table, Transcript.__table__)

    assert table.name == "transcripts"
    assert table.metadata is Base.metadata
    assert set(table.columns.keys()) == {
        "id",
        "content",
        "metadata_json",
        "idempotency_key",
        "content_hash",
        "created_at",
        "updated_at",
    }


def test_transcript_model_unique_constraints():
    table = cast(Table, Transcript.__table__)
    constraints = {
        tuple(constraint.columns.keys()): constraint.name
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
    }

    assert constraints[("idempotency_key",)] == "uq_transcripts_idempotency_key"
    assert constraints[("content_hash",)] == "uq_transcripts_content_hash"
