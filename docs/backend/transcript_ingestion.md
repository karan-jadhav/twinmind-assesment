# Transcript Ingestion

`POST /transcripts` stores a raw transcript in PostgreSQL through the existing
async route, service, repository, and DB session dependency layers.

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
idempotency key or content hash, and only creates a new row when no duplicate
exists.

The endpoint currently returns `status: "stored"`. Background job creation is
not included yet because the `processing_jobs` table and worker path have not
been implemented.

## Response

New transcript:

```json
{
  "transcript_id": "tr_...",
  "status": "stored"
}
```

Duplicate transcript:

```json
{
  "transcript_id": "tr_...",
  "status": "stored"
}
```

Duplicates return HTTP `200`; newly stored transcripts return HTTP `201`.
