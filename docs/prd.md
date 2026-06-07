# PRD: Memory Wiki

## 1. Objective

Build a backend service that:

1. Accepts conversation transcripts.
2. Stores raw transcripts in a database.
3. Uses an LLM to extract useful memories from each transcript.
4. Stores generated memories as files in an object-storage-backed file tree.
5. Exposes REST APIs equivalent to Unix `ls`, `cat`, and `grep`.

The implementation should prioritize clear backend design, memory file organization, reliable background processing, useful search behavior, deterministic tests, and a simple local setup.

## 2. Scope

### In Scope

* Transcript ingestion API.
* Transcript retrieval API.
* LLM-based memory extraction.
* Object-storage-backed memory file tree.
* REST equivalents of:

  * `ls`
  * `cat`
  * `grep`
* Background processing for memory generation.
* Idempotency for transcript ingestion.
* Retry handling for background jobs.
* Unit, integration, and end-to-end tests.
* Documentation covering setup, architecture, assumptions, and tradeoffs.

### Out of Scope

* Frontend UI.
* Authentication and authorization.
* Billing.
* Real-time streaming ingestion.
* External integrations such as calendar, email, or browser history.
* Production deployment.
* Vector search as the primary search mechanism.

## 3. Proposed Stack

```txt
FastAPI
PostgreSQL
Redis
RQ/Celery/Arq worker
MinIO as local S3-compatible object storage
OpenAI/Anthropic adapter
FakeLLM for tests and local deterministic runs
Docker Compose
Pytest
```

The service should run locally with:

```bash
docker compose up --build
```

## 4. High-Level Architecture

```txt
Client
  |
  v
FastAPI API
  |
  |-- stores raw transcript in PostgreSQL
  |-- creates processing job
  |-- enqueues job in Redis
  |
  v
Worker
  |
  |-- loads transcript
  |-- calls LLM or FakeLLM
  |-- validates extracted memories
  |-- loads existing memory files when needed
  |-- creates or updates Markdown memory files
  |-- writes files to MinIO/S3
  |-- updates metadata and grep index in PostgreSQL
```

## 5. Storage Principles

Object storage is the source of truth for generated memory files.

PostgreSQL stores:

1. Raw transcripts.
2. Processing job state.
3. Memory file metadata.
4. A derived search index for grep.

The search index should be rebuildable from object storage.

## 6. API Requirements

## 6.1 POST /transcripts

### Purpose

Ingest a conversation transcript and enqueue memory generation.

### Request

```json
{
  "transcript": "User: I prefer remote backend roles...\nAssistant: Got it.",
  "metadata": {
    "source": "manual"
  },
  "idempotency_key": "optional-client-key"
}
```

### Response

```json
{
  "transcript_id": "tr_01J...",
  "job_id": "job_01J...",
  "status": "queued"
}
```

### Behavior

* Validate that transcript is non-empty.
* Store transcript in PostgreSQL.
* Generate an idempotency hash if no idempotency key is provided.
* If an equivalent transcript already exists, return the existing transcript/job instead of creating duplicate memories.
* Enqueue a background job.
* Return immediately without waiting for LLM processing.

## 6.2 GET /transcripts/{id}

### Purpose

Retrieve a stored transcript.

### Response

```json
{
  "id": "tr_01J...",
  "transcript": "User: ...",
  "metadata": {},
  "processing_status": "completed",
  "created_at": "2026-06-06T10:00:00Z"
}
```

## 6.3 GET /memories/ls

### Purpose

List files and directories in the memory tree.

### Request

```txt
GET /memories/ls?path=/preferences
```

### Response

```json
{
  "path": "/preferences",
  "entries": [
    {
      "name": "work-style.md",
      "path": "/preferences/work-style.md",
      "type": "file",
      "size_bytes": 1200,
      "updated_at": "2026-06-06T10:05:00Z"
    }
  ]
}
```

## 6.4 GET /memories/cat

### Purpose

Read one memory file.

### Request

```txt
GET /memories/cat?path=/preferences/work-style.md
```

### Response

```json
{
  "path": "/preferences/work-style.md",
  "content_type": "text/markdown",
  "content": "---\nschema_version: 1\n...\n---\n# Work style\n..."
}
```

## 6.5 GET /memories/grep

### Purpose

Search memory files.

### Request

```txt
GET /memories/grep?q=remote&path=/&case_sensitive=false&regex=false&context=2
```

### Response

```json
{
  "query": "remote",
  "matches": [
    {
      "path": "/preferences/work-style.md",
      "line": 14,
      "snippet": "Prefers remote backend engineering roles with timezone overlap.",
      "context_before": ["## Stable facts"],
      "context_after": ["- Open to async collaboration if overlap exists."],
      "source_transcript_ids": ["tr_01J..."]
    }
  ]
}
```

## 6.6 GET /jobs/{id}

### Purpose

Inspect background processing status.

### Response

```json
{
  "id": "job_01J...",
  "transcript_id": "tr_01J...",
  "status": "completed",
  "attempts": 1,
  "error": null,
  "created_at": "2026-06-06T10:00:00Z",
  "completed_at": "2026-06-06T10:00:08Z"
}
```

## 7. Memory File Tree

Use a simple, predictable tree.

```txt
/
├── profile/
│   ├── identity.md
│   └── communication-style.md
├── preferences/
│   ├── work-style.md
│   ├── tools.md
│   └── food.md
├── people/
│   └── {person-slug}.md
├── projects/
│   └── {project-slug}.md
├── commitments/
│   └── 2026-06.md
├── events/
│   └── 2026/06/{event-slug}.md
└── _system/
    ├── manifest.json
    └── schema.json
```

Object storage key format:

```txt
memories/{path}
```

Example:

```txt
memories/preferences/work-style.md
```

## 8. Memory File Format

Use Markdown with YAML front matter.

Example:

```md
---
schema_version: 1
memory_id: mem_01J...
title: Work style preferences
category: preferences
tags:
  - backend
  - remote
  - timezone
confidence: 0.87
created_at: 2026-06-06T10:00:00Z
updated_at: 2026-06-06T10:05:00Z
source_transcript_ids:
  - tr_01J...
prompt_version: memory-extractor-v1
---

# Work style preferences

## Stable facts

- Prefers backend engineering work involving APIs, data systems, infrastructure, and performance.
- Is open to remote roles with timezone overlap.

## Useful retrieval terms

backend, remote, timezone overlap, API design, infrastructure, performance
```

Format rationale:

1. Human-readable through `cat`.
2. Easy to search through `grep`.
3. Easy for LLMs to read and merge.
4. Supports structured metadata through front matter.
5. Fits a Unix-style memory wiki better than binary or analytics-oriented formats.

## 9. Memory Types

The extractor should classify memories into:

```txt
fact
preference
goal
project
relationship
commitment
event
correction
uncertain
```

These types are used for path routing and update behavior.

## 10. LLM Extraction Flow

### Step 1: Extract Memory Candidates

Input:

* Raw transcript.
* Current timestamp.
* User ID.
* Prompt version.

Output strict JSON:

```json
{
  "memories": [
    {
      "type": "preference",
      "title": "Remote work preference",
      "summary": "The user prefers remote backend roles and is open to timezone overlap.",
      "evidence": "User mentioned being open to different working hours for overlap.",
      "confidence": 0.88,
      "stability": "stable",
      "suggested_path": "/preferences/work-style.md",
      "tags": ["remote", "backend", "timezone"],
      "merge_intent": "update"
    }
  ]
}
```

Validation rules:

* Output must be valid JSON.
* `type` must be one of the allowed memory types.
* `confidence` must be between 0 and 1.
* `suggested_path` must be a safe normalized path.
* Empty or low-value memories should be ignored.

## 11. Memory Update Flow

For each extracted memory:

1. Resolve the target memory path.
2. Check whether the memory file already exists.
3. If not found, create a new Markdown file.
4. If found, load existing Markdown file.
5. Merge new memory into existing file.
6. Write updated file to object storage.
7. Update metadata and grep index.

Supported update modes:

```txt
create      New file.
append      Add related new information.
update      Refine existing information.
supersede   Mark old information as outdated.
skip        Ignore low-value or duplicate memory.
```

Important rule:

Do not blindly overwrite existing memory. If new information contradicts old information, preserve the old fact with a note that it may be superseded.

## 12. Prompt Files

Store prompts in the repo:

```txt
prompts/
├── memory_extractor_v1.md
└── memory_merger_v1.md
```

Every generated memory file should include:

```txt
prompt_version: memory-extractor-v1
```

## 13. Database Tables

## 13.1 transcripts

```txt
id
content
metadata_json
idempotency_key
content_hash
created_at
updated_at
```

## 13.2 processing_jobs

```txt
id
transcript_id
status
attempts
max_attempts
error_message
created_at
started_at
completed_at
updated_at
```

Allowed statuses:

```txt
queued
processing
completed
failed
```

## 13.3 memory_files

```txt
id
path
object_key
etag
size_bytes
schema_version
created_at
updated_at
```

## 13.4 memory_file_index

Derived table for grep. This table stores one row per memory file, not one row
per line. The full Markdown file content is stored in `content_text`; line
numbers and context snippets are computed in application code when serving grep
requests.

```txt
id
path
object_key
etag
content_text
line_count
source_transcript_ids
updated_at
```

Optional PostgreSQL full-text field:

```txt
search_vector
```

## 14. Grep Design

Grep should search generated memory files and return useful snippets.

Implementation:

1. Store one full-text row in `memory_file_index` after each object write.
2. Search this derived index for normal grep.
3. For regex mode, filter candidate files and apply regex in application code.
4. Split matching file content into lines in application code.
5. Return line numbers and context lines.
6. Keep object storage as the source of truth.

Support query parameters:

```txt
q
path
case_sensitive
regex
context
limit
```

Example behavior:

```txt
grep "remote" /
  -> searches all indexed memory files

grep "backend" /preferences
  -> searches only files under /preferences
```

## 15. Background Job Behavior

Worker flow:

```txt
1. Pick queued job.
2. Mark job as processing.
3. Load transcript.
4. Run memory extractor.
5. Validate LLM output.
6. Generate or update memory files.
7. Write memory files to object storage.
8. Update database metadata.
9. Update grep index.
10. Mark job completed.
```

Failure behavior:

```txt
- Retry transient LLM errors.
- Retry transient object storage errors.
- Mark invalid LLM output as failed after max attempts.
- Store sanitized error message.
```

Idempotency:

```txt
idempotency_hash = sha256(transcript_content + prompt_version)
```

If the same transcript is submitted again, return the existing transcript/job instead of regenerating duplicate memories.

## 16. Error Response Format

Use one consistent error shape.

```json
{
  "error": {
    "code": "memory_file_not_found",
    "message": "No memory file exists at /preferences/work-style.md",
    "request_id": "req_01J..."
  }
}
```

Common error codes:

```txt
invalid_request
transcript_not_found
job_not_found
memory_path_not_found
memory_file_not_found
memory_path_is_directory
llm_output_invalid
object_store_error
internal_error
```

## 17. Testing Plan

## 17.1 Unit Tests

Cover:

```txt
transcript validation
path normalization
object key generation
Markdown front matter parsing
LLM output schema validation
idempotency hash generation
grep line matching
grep context extraction
error response formatting
```

## 17.2 Integration Tests

Cover:

```txt
POST /transcripts stores transcript
POST /transcripts creates job
worker writes memory file to object storage
GET /transcripts/{id} retrieves transcript
GET /memories/ls lists memory files
GET /memories/cat reads memory file
GET /memories/grep returns matching snippets
duplicate transcript does not create duplicate memories
```

## 17.3 End-to-End Test

Use FakeLLM for deterministic behavior.

Input transcript:

```txt
User: I prefer remote backend engineering roles, but I can overlap with US hours for the right opportunity.
```

Expected result:

```txt
POST /transcripts returns transcript_id and job_id.
Worker creates /preferences/work-style.md.
ls /preferences returns work-style.md.
cat /preferences/work-style.md contains remote backend preference.
grep "US hours" returns /preferences/work-style.md.
```

## 18. Fake LLM Requirement

Include a fake LLM implementation for tests and local runs.

Example:

```txt
USE_FAKE_LLM=true
```

FakeLLM should return deterministic memory JSON for known fixture transcripts.

This avoids requiring API keys for tests and makes CI stable.

## 19. Evaluation Fixtures

Add a small eval folder:

```txt
evals/
├── cases/
│   ├── job_search_preference.json
│   ├── contradiction_update.json
│   ├── small_talk_no_memory.json
│   └── project_memory.json
└── run_evals.py
```

Each eval case should define:

```txt
input transcript
expected memory paths
expected keywords
expected memory types
keywords that should not appear
```

Simple metrics:

```txt
path_match
keyword_recall
type_match
no_memory_precision
grep_found
```

## 20. Local Commands

Required:

```bash
docker compose up --build
```

Recommended:

```bash
make test
make lint
make format
make eval
make rebuild-index
```

`make rebuild-index` should rebuild the grep index from object storage.

## 21. Repository Structure

```txt
memory-wiki/
├── app/
│   ├── api/
│   │   ├── routes_transcripts.py
│   │   ├── routes_memories.py
│   │   └── routes_jobs.py
│   ├── core/
│   │   ├── config.py
│   │   ├── errors.py
│   │   └── logging.py
│   ├── db/
│   │   ├── models.py
│   │   ├── session.py
│   │   └── migrations/
│   ├── llm/
│   │   ├── base.py
│   │   ├── fake.py
│   │   ├── openai_client.py
│   │   └── schemas.py
│   ├── memory/
│   │   ├── paths.py
│   │   ├── markdown.py
│   │   ├── merge.py
│   │   ├── grep.py
│   │   └── indexer.py
│   ├── storage/
│   │   ├── object_store.py
│   │   └── s3_store.py
│   ├── workers/
│   │   └── memory_worker.py
│   └── main.py
├── prompts/
│   ├── memory_extractor_v1.md
│   └── memory_merger_v1.md
├── evals/
│   ├── cases/
│   └── run_evals.py
├── tests/
│   ├── unit/
│   ├── integration/
│   └── e2e/
├── docker-compose.yml
├── Dockerfile
├── Makefile
├── README.md
└── docs/
    └── PRD.md
```

## 22. README Must Cover

The README should include:

```txt
how to run locally
API examples
architecture explanation
memory tree design
memory file format
LLM prompt strategy
update/merge strategy
grep/index strategy
idempotency and retry behavior
testing strategy
tradeoffs considered
future improvements
```

## 23. Tradeoffs to Explain

### Markdown vs JSON

Markdown with YAML front matter is selected because it is human-readable, grep-friendly, and easy for LLMs to merge.

### Markdown vs Parquet

Parquet is good for analytics but poor for this assignment because `cat` and `grep` should work naturally over human-readable memory files.

### Object Storage Scan vs Derived Index

Scanning object storage for every grep is simple but inefficient. A derived PostgreSQL index makes grep faster while keeping object storage as the source of truth.

### Sync vs Async LLM Processing

Transcript ingestion returns quickly and memory generation runs in a worker. This supports retries and avoids blocking API requests on LLM calls.

### Append vs Merge

Append-only memory files can become noisy. Blind overwrite can lose context. Merge is selected so new transcripts can update, append, or supersede existing memories.

## 24. Build Order

Implement in this order:

```txt
1. Docker Compose setup
2. FastAPI app skeleton
3. PostgreSQL models
4. POST /transcripts
5. GET /transcripts/{id}
6. Redis queue and worker
7. FakeLLM
8. Object storage abstraction with MinIO
9. Markdown memory writer
10. Memory metadata table
11. GET /memories/ls
12. GET /memories/cat
13. Grep index table
14. GET /memories/grep
15. Real LLM adapter
16. Prompt files
17. Unit tests
18. Integration tests
19. E2E test
20. README polish
```

## 25. Completion Criteria

The implementation is complete when:

```txt
docker compose up --build works
POST /transcripts stores transcript and queues job
worker generates memory files
memory files are stored in MinIO/S3-style object storage
ls shows memory tree
cat reads memory files
grep searches memory files and returns useful snippets
duplicate transcript does not create duplicate output
tests cover the main flow
README clearly explains architecture and tradeoffs
```

## 26. Future Improvements

```txt
semantic vector search
better eval scoring
object versioning for rollback
memory compaction
richer conflict review flow
prompt A/B testing
```
