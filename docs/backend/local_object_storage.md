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

