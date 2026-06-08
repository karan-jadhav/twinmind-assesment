# Transcript Ingestion

`POST /transcripts` stores a raw transcript in PostgreSQL, creates a queued
memory-processing job, dispatches the Celery worker, and returns immediately.

## Request

```json
{
  "transcript": "User: I prefer backend roles.",
  "metadata": {
    "source": "manual"
  },
  "idempotency_key": "optional-client-key"
}
```

`transcript` is required and must not be blank. `metadata` defaults to an empty
object. If no `idempotency_key` is provided, the service uses the transcript
content hash as the idempotency key.

## Persistence

The service computes a SHA-256 `content_hash` in a worker thread so hashing does
not block the event loop. It then checks for an existing transcript with the same
idempotency key or content hash.

For a new transcript, the service creates both:

```txt
transcripts
processing_jobs(status="queued")
```

After the database commit succeeds, it dispatches
`backend.worker.generate_memories` with the generated job ID.

For a duplicate transcript, the service returns the latest existing job for that
transcript instead of creating a duplicate transcript or duplicate job.

## Response

New transcript:

```json
{
  "transcript_id": "tr_...",
  "job_id": "job_...",
  "status": "queued"
}
```

Duplicate transcript:

```json
{
  "transcript_id": "tr_...",
  "job_id": "job_...",
  "status": "queued"
}
```

Duplicates return HTTP `200`; newly stored transcripts return HTTP `201`.

Use `job_id` to poll the processing job:

```bash
curl http://127.0.0.1:8000/transcripts/jobs/job_...
```

The job status endpoint returns `queued`, `processing`, `completed`, or
`failed`.

## Playground

With the API and worker running, submit a sample transcript:

```bash
uv run python scripts/submit_transcript.py
```

Custom transcript:

```bash
uv run python scripts/submit_transcript.py \
  --transcript "User: I prefer Python backend work." \
  --idempotency-key playground-1
```

Read a transcript from a file:

```bash
uv run python scripts/submit_transcript.py --transcript-file transcript.txt
```

The script polls `GET /transcripts/jobs/{job_id}` until the memory-generation
job reaches `completed` or `failed`. Use `--no-wait` to submit without polling.
