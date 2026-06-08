# Job Status

`GET /transcripts/jobs/{job_id}` returns the current processing state for a
transcript memory-generation job. `GET /api/transcripts/jobs/{job_id}` exposes
the same route under the API prefix.

## Response

```json
{
  "job_id": "job_...",
  "transcript_id": "tr_...",
  "status": "processing",
  "attempts": 1,
  "max_attempts": 3,
  "error_message": null,
  "created_at": "2026-06-08T05:00:00Z",
  "started_at": "2026-06-08T05:00:01Z",
  "completed_at": null,
  "updated_at": "2026-06-08T05:00:01Z"
}
```

`status` is one of:

```txt
queued
processing
completed
failed
```

Unknown job IDs return HTTP `404`.

## Client Flow

1. Submit a transcript with `POST /transcripts`.
2. Read `job_id` from the response.
3. Poll `GET /transcripts/jobs/{job_id}` until the status is `completed` or
   `failed`.
