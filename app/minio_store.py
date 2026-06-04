import io
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

from config import settings


class MinIOStore:
    def __init__(self):
        self._client = boto3.client(
            "s3",
            endpoint_url=f"http://{settings.minio_endpoint}",
            aws_access_key_id=settings.minio_access_key,
            aws_secret_access_key=settings.minio_secret_key,
        )
        self._bucket = settings.minio_bucket

    def upload_document(self, local_path: str, object_name: str) -> None:
        """Upload a local file to MinIO."""
        self._client.upload_file(local_path, self._bucket, object_name)

    def upload_bytes(self, data: bytes, object_name: str, content_type: str = "application/octet-stream") -> None:
        """Upload raw bytes to MinIO (used for synthetic text documents)."""
        self._client.put_object(
            Bucket=self._bucket,
            Key=object_name,
            Body=io.BytesIO(data),
            ContentLength=len(data),
            ContentType=content_type,
        )

    def download_document(self, object_name: str) -> bytes:
        """Download an object and return its contents as bytes."""
        response = self._client.get_object(Bucket=self._bucket, Key=object_name)
        return response["Body"].read()

    def list_objects(self, prefix: str = "raw/") -> list[str]:
        """Return all object keys under the given prefix."""
        paginator = self._client.get_paginator("list_objects_v2")
        keys = []
        for page in paginator.paginate(Bucket=self._bucket, Prefix=prefix):
            for obj in page.get("Contents", []):
                keys.append(obj["Key"])
        return keys

    def object_exists(self, object_name: str) -> bool:
        """Return True if the object exists in MinIO."""
        try:
            self._client.head_object(Bucket=self._bucket, Key=object_name)
            return True
        except ClientError:
            return False

    def delete_object(self, object_name: str) -> None:
        """Delete an object from MinIO."""
        self._client.delete_object(Bucket=self._bucket, Key=object_name)
