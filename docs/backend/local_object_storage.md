# Local Object Storage

The local stack uses MinIO for S3-compatible object storage. MinIO replaces
LocalStack because this project only needs S3 behavior, not broader AWS service
emulation.

## Services

`docker-compose.yml` defines:

- `minio`: S3-compatible object storage API and browser console.
- `minio-init`: one-shot bucket creation using the MinIO client image.

The default bucket is `twinmind-memory`.

## Local Endpoints

```txt
S3 API: http://localhost:9000
Console: http://localhost:9001
```

Default local credentials:

```txt
AWS_ACCESS_KEY_ID=minioadmin
AWS_SECRET_ACCESS_KEY=minioadmin
```

The app should use path-style S3 access:

```txt
S3_ENDPOINT_URL=http://localhost:9000
S3_FORCE_PATH_STYLE=true
```

## Bucket Initialization

The `minio-init` service waits until the MinIO API accepts credentials and then
creates the configured bucket if it does not already exist.

## Backend Service

`backend.services.object_storage.ObjectStorageService` wraps boto3 S3 uploads.
It uses the S3 settings from `backend.config.Settings` and exposes async
`upload_bytes()` for route and worker code.

```python
stored_object = await object_storage.upload_bytes(
    key="transcripts/tr_123.txt",
    body=b"transcript text",
    content_type="text/plain",
    metadata={"transcript_id": "tr_123"},
)
```

The method runs boto3's blocking `put_object` call in a worker thread and
returns bucket, key, `s3://...` URI, ETag, and version ID when available.
