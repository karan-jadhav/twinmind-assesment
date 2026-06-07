from typing import cast

from sqlalchemy import CheckConstraint, ForeignKeyConstraint, Index, Table, UniqueConstraint

from backend.db.base import Base
from backend.db.models import MemoryFile, ProcessingJob


def test_processing_job_model_table_shape():
    table = cast(Table, ProcessingJob.__table__)

    assert table.name == "processing_jobs"
    assert table.metadata is Base.metadata
    assert set(table.columns.keys()) == {
        "id",
        "transcript_id",
        "status",
        "attempts",
        "max_attempts",
        "error_message",
        "created_at",
        "started_at",
        "completed_at",
        "updated_at",
    }


def test_processing_job_model_constraints():
    table = cast(Table, ProcessingJob.__table__)
    foreign_keys = {
        tuple(constraint.columns.keys()): constraint.name
        for constraint in table.constraints
        if isinstance(constraint, ForeignKeyConstraint)
    }
    check_constraints = {
        constraint.name
        for constraint in table.constraints
        if isinstance(constraint, CheckConstraint)
    }

    assert foreign_keys[("transcript_id",)] == "fk_processing_jobs_transcript_id_transcripts"
    assert "ck_processing_jobs_status" in check_constraints
    assert "ck_processing_jobs_attempts_non_negative" in check_constraints
    assert "ck_processing_jobs_max_attempts_positive" in check_constraints


def test_memory_file_model_table_shape():
    table = cast(Table, MemoryFile.__table__)

    assert table.name == "memory_files"
    assert table.metadata is Base.metadata
    assert set(table.columns.keys()) == {
        "id",
        "path",
        "object_key",
        "etag",
        "size_bytes",
        "schema_version",
        "content_text",
        "line_count",
        "source_transcript_ids",
        "created_at",
        "updated_at",
    }


def test_memory_file_model_constraints_and_indexes():
    table = cast(Table, MemoryFile.__table__)
    unique_constraints = {
        tuple(constraint.columns.keys()): constraint.name
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
    }
    check_constraints = {
        constraint.name
        for constraint in table.constraints
        if isinstance(constraint, CheckConstraint)
    }
    indexes = {index.name: index for index in table.indexes}
    content_index = cast(Index, indexes["ix_memory_files_content_text_trgm"])

    assert unique_constraints[("path",)] == "uq_memory_files_path"
    assert unique_constraints[("object_key",)] == "uq_memory_files_object_key"
    assert "ck_memory_files_size_bytes_non_negative" in check_constraints
    assert "ck_memory_files_line_count_non_negative" in check_constraints
    assert content_index.dialect_options["postgresql"]["using"] == "gin"
    assert content_index.dialect_options["postgresql"]["ops"] == {
        "content_text": "gin_trgm_ops"
    }
