# Documentation

This folder contains project planning notes, architecture decisions, and
implementation notes for the Memory Wiki backend.

## Index

- [Product Requirements](./prd.md): scope, API requirements, architecture,
  storage model, tradeoffs, and build order.
- [Backend App Skeleton](./backend/app_skeleton.md): current FastAPI layout,
  database dependency wiring, health route, and layering conventions.
- [Backend Database Schema](./backend/database_schema.md): implemented database
  tables, constraints, and model ownership.
- [Transcript Ingestion](./backend/transcript_ingestion.md): current
  `POST /transcripts` behavior and idempotent persistence flow.
- [Job Status](./backend/job_status.md): polling endpoint for transcript
  memory-generation jobs.
- [Local Object Storage](./backend/local_object_storage.md): MinIO-based local
  S3-compatible storage and bucket initialization.
- [Celery Worker](./backend/celery_worker.md): Redis-backed Celery app setup and
  local worker command.
- [OpenRouter LLM](./backend/openrouter_llm.md): OpenRouter configuration and
  chat completion service behavior.
- [Memory Prompts](./backend/memory_prompts.md): prompt files and extractor
  input/output contract.

## Conventions

Backend implementation notes live under `docs/backend/`. Keep docs concise,
focused on decisions that help future implementation work, and update them when
backend structure or behavior changes.
