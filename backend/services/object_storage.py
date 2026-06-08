from dataclasses import dataclass
from typing import Any, Protocol, cast

import boto3
from anyio import to_thread
from botocore.config import Config

from backend.config import Settings, get_settings


class S3Client(Protocol):
    def put_object(self, **kwargs: Any) -> dict[str, Any]: ...
    def delete_object(self, **kwargs: Any) -> dict[str, Any]: ...


@dataclass(frozen=True)
class StoredObject:
    bucket: str
    key: str
    uri: str
    etag: str | None = None
    version_id: str | None = None


class ObjectStorageService:
    def __init__(
        self,
        *,
        settings: Settings | None = None,
        s3_client: S3Client | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._client = s3_client

    @property
    def client(self) -> S3Client:
        if self._client is None:
            self._client = self._create_client()
        return self._client

    async def upload_bytes(
        self,
        *,
        key: str,
        body: bytes,
        content_type: str | None = None,
        metadata: dict[str, str] | None = None,
    ) -> StoredObject:
        response = await to_thread.run_sync(
            self._put_object,
            key,
            body,
            content_type,
            metadata,
        )
        return StoredObject(
            bucket=self.settings.s3_bucket,
            key=key,
            uri=f"s3://{self.settings.s3_bucket}/{key}",
            etag=self._clean_etag(response.get("ETag")),
            version_id=response.get("VersionId"),
        )

    def _put_object(
        self,
        key: str,
        body: bytes,
        content_type: str | None,
        metadata: dict[str, str] | None,
    ) -> dict[str, Any]:
        put_object_kwargs: dict[str, Any] = {
            "Bucket": self.settings.s3_bucket,
            "Key": key,
            "Body": body,
        }
        if content_type is not None:
            put_object_kwargs["ContentType"] = content_type
        if metadata is not None:
            put_object_kwargs["Metadata"] = metadata

        return self.client.put_object(**put_object_kwargs)

    async def delete_object(self, *, key: str) -> None:
        await to_thread.run_sync(self._delete_object, key)

    def _delete_object(self, key: str) -> dict[str, Any]:
        return self.client.delete_object(
            Bucket=self.settings.s3_bucket,
            Key=key,
        )

    def _create_client(self) -> S3Client:
        config = Config(
            s3={
                "addressing_style": (
                    "path" if self.settings.s3_force_path_style else "virtual"
                )
            }
        )
        return cast(
            S3Client,
            boto3.client(
                "s3",
                region_name=self.settings.aws_default_region,
                aws_access_key_id=self.settings.aws_access_key_id,
                aws_secret_access_key=self.settings.aws_secret_access_key,
                endpoint_url=self.settings.s3_endpoint_url,
                config=config,
            ),
        )

    def _clean_etag(self, etag: str | None) -> str | None:
        if etag is None:
            return None
        return etag.strip('"')
