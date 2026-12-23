from datetime import datetime, timezone
from typing import Protocol
from uuid import uuid4

import httpx


class StorageError(Exception):
    """Raised when uploading or deleting an image fails."""


class ImageStorage(Protocol):
    def upload(self, *, data: bytes, content_type: str, extension: str) -> str: ...

    def delete(self, object_path: str) -> None: ...


class SupabaseStorage:
    """Minimal Supabase Storage REST client using the apikey header."""

    def __init__(
        self,
        *,
        supabase_url: str,
        service_key: str,
        bucket: str = "reports",
        timeout_seconds: float = 15.0,
    ) -> None:
        self._base_url = supabase_url.rstrip("/")
        self._service_key = service_key
        self._bucket = bucket
        self._timeout_seconds = timeout_seconds

    def _validate_config(self) -> None:
        if not self._base_url or not self._service_key:
            raise StorageError("Supabase Storage is not configured.")

    def _auth_headers(self) -> dict[str, str]:
        # sb_secret_ keys are not JWTs, so send them only in the apikey header.
        return {"apikey": self._service_key}

    def upload(self, *, data: bytes, content_type: str, extension: str) -> str:
        self._validate_config()
        now = datetime.now(timezone.utc)
        object_key = f"{now:%Y/%m}/{uuid4().hex}.{extension}"
        url = f"{self._base_url}/storage/v1/object/{self._bucket}/{object_key}"
        headers = {
            **self._auth_headers(),
            "Content-Type": content_type,
            "x-upsert": "false",
        }
        try:
            with httpx.Client(timeout=self._timeout_seconds) as client:
                response = client.post(url, content=data, headers=headers)
        except httpx.HTTPError as exc:
            raise StorageError("Could not reach Supabase Storage.") from exc

        if response.status_code >= 400:
            raise StorageError(
                f"Supabase Storage upload failed with status {response.status_code}."
            )
        return f"{self._bucket}/{object_key}"

    def delete(self, object_path: str) -> None:
        self._validate_config()
        prefix = f"{self._bucket}/"
        object_key = (
            object_path[len(prefix) :]
            if object_path.startswith(prefix)
            else object_path
        )
        url = f"{self._base_url}/storage/v1/object/{self._bucket}"
        try:
            with httpx.Client(timeout=self._timeout_seconds) as client:
                response = client.request(
                    "DELETE",
                    url,
                    headers=self._auth_headers(),
                    json={"prefixes": [object_key]},
                )
        except httpx.HTTPError as exc:
            raise StorageError("Could not reach Supabase Storage for delete.") from exc

        if response.status_code >= 400:
            raise StorageError(
                f"Supabase Storage delete failed with status {response.status_code}."
            )
