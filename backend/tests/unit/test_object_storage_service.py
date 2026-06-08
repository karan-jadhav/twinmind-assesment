import pytest
from botocore.config import Config

from backend.config import Settings
import backend.services.object_storage as object_storage_module
from backend.services.object_storage import ObjectStorageService


def test_object_storage_service_builds_s3_client(monkeypatch):
    captured_kwargs = {}

    def fake_client(service_name, **kwargs):
        captured_kwargs["service_name"] = service_name
        captured_kwargs.update(kwargs)
        return object()

    monkeypatch.setattr(object_storage_module.boto3, "client", fake_client)

    service = ObjectStorageService(
        settings=Settings(
            aws_default_region="us-west-2",
            aws_access_key_id="access-key",
            aws_secret_access_key="secret-key",
            s3_endpoint_url="http://localhost:9000",
            s3_force_path_style=True,
        )
    )

    client = service.client

    assert client is not None
    assert captured_kwargs["service_name"] == "s3"
    assert captured_kwargs["region_name"] == "us-west-2"
    assert captured_kwargs["aws_access_key_id"] == "access-key"
    assert captured_kwargs["aws_secret_access_key"] == "secret-key"
    assert captured_kwargs["endpoint_url"] == "http://localhost:9000"
    assert isinstance(captured_kwargs["config"], Config)


@pytest.mark.anyio
async def test_upload_bytes_stores_object_with_metadata():
    class FakeS3Client:
        def __init__(self):
            self.put_object_kwargs = None

        def put_object(self, **kwargs):
            self.put_object_kwargs = kwargs
            return {"ETag": '"abc123"', "VersionId": "version-1"}

        def delete_object(self, **kwargs):
            return {}

    client = FakeS3Client()
    service = ObjectStorageService(
        settings=Settings(s3_bucket="twinmind-memory"),
        s3_client=client,
    )

    stored_object = await service.upload_bytes(
        key="transcripts/tr_123.txt",
        body=b"hello world",
        content_type="text/plain",
        metadata={"transcript_id": "tr_123"},
    )

    assert client.put_object_kwargs == {
        "Bucket": "twinmind-memory",
        "Key": "transcripts/tr_123.txt",
        "Body": b"hello world",
        "ContentType": "text/plain",
        "Metadata": {"transcript_id": "tr_123"},
    }
    assert stored_object.bucket == "twinmind-memory"
    assert stored_object.key == "transcripts/tr_123.txt"
    assert stored_object.uri == "s3://twinmind-memory/transcripts/tr_123.txt"
    assert stored_object.etag == "abc123"
    assert stored_object.version_id == "version-1"


@pytest.mark.anyio
async def test_upload_bytes_omits_optional_put_object_fields():
    class FakeS3Client:
        def __init__(self):
            self.put_object_kwargs = None

        def put_object(self, **kwargs):
            self.put_object_kwargs = kwargs
            return {}

        def delete_object(self, **kwargs):
            return {}

    client = FakeS3Client()
    service = ObjectStorageService(
        settings=Settings(s3_bucket="twinmind-memory"),
        s3_client=client,
    )

    stored_object = await service.upload_bytes(
        key="raw/file.txt",
        body=b"hello",
    )

    assert client.put_object_kwargs == {
        "Bucket": "twinmind-memory",
        "Key": "raw/file.txt",
        "Body": b"hello",
    }
    assert stored_object.etag is None
    assert stored_object.version_id is None


@pytest.mark.anyio
async def test_delete_object_deletes_s3_key():
    class FakeS3Client:
        def __init__(self):
            self.delete_object_kwargs = None

        def put_object(self, **kwargs):
            return {}

        def delete_object(self, **kwargs):
            self.delete_object_kwargs = kwargs
            return {}

    client = FakeS3Client()
    service = ObjectStorageService(
        settings=Settings(s3_bucket="twinmind-memory"),
        s3_client=client,
    )

    await service.delete_object(key="memories/preferences/food/banana.md")

    assert client.delete_object_kwargs == {
        "Bucket": "twinmind-memory",
        "Key": "memories/preferences/food/banana.md",
    }
