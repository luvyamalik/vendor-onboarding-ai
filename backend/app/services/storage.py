"""Private Supabase Storage access.

Uses the Storage REST API with the service-role key. The bucket is never
treated as public. Signed URLs are short-lived. Secrets are not logged.
"""

from __future__ import annotations

from typing import Protocol
from urllib.parse import quote

import httpx

from app.config import get_settings
from app.ttl_cache import TtlCache

SIGNED_URL_TTL_SECONDS = 300
STORAGE_HEALTH_TTL_SECONDS = 20.0


class StorageError(Exception):
    """Raised when private storage cannot complete an operation."""


class StorageBackend(Protocol):
    def ping(self) -> bool: ...
    def upload(self, object_path: str, content: bytes, mime_type: str) -> None: ...
    def delete_prefix(self, prefix: str) -> None: ...
    def create_signed_url(self, object_path: str, expires_in: int = SIGNED_URL_TTL_SECONDS) -> str: ...
    def object_exists(self, object_path: str) -> bool: ...
    def download(self, object_path: str) -> bytes: ...


class MemoryStorage:
    """Isolated in-memory storage for automated tests."""

    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}
        self.fail_on_path_contains: str | None = None
        self.public = False

    def ping(self) -> bool:
        return True

    def upload(self, object_path: str, content: bytes, mime_type: str) -> None:
        if self.fail_on_path_contains and self.fail_on_path_contains in object_path:
            raise StorageError("Storage upload failed")
        self.objects[object_path] = (content, mime_type)

    def delete_prefix(self, prefix: str) -> None:
        for key in [item for item in self.objects if item.startswith(prefix)]:
            del self.objects[key]

    def create_signed_url(self, object_path: str, expires_in: int = SIGNED_URL_TTL_SECONDS) -> str:
        if object_path not in self.objects:
            raise StorageError("Stored object was not found")
        return f"https://storage.test.local/signed/{quote(object_path)}?expires_in={expires_in}"

    def object_exists(self, object_path: str) -> bool:
        return object_path in self.objects

    def download(self, object_path: str) -> bytes:
        if self.fail_on_path_contains and self.fail_on_path_contains in object_path:
            raise StorageError("Storage download failed")
        item = self.objects.get(object_path)
        if item is None:
            raise StorageError("Stored object was not found")
        return item[0]


class SupabaseStorage:
    def __init__(self) -> None:
        settings = get_settings()
        self.base_url = settings.supabase_url.strip().rstrip("/")
        self.service_role_key = settings.supabase_service_role_key.strip()
        self.bucket = settings.supabase_storage_bucket.strip() or "vendor-docs"
        if not self.base_url or not self.service_role_key:
            raise StorageError("Storage is not configured")

    def _headers(self, content_type: str | None = None) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self.service_role_key}",
            "apikey": self.service_role_key,
        }
        if content_type:
            headers["Content-Type"] = content_type
        return headers

    def ping(self) -> bool:
        try:
            response = httpx.get(
                f"{self.base_url}/storage/v1/bucket/{self.bucket}",
                headers=self._headers(),
                timeout=8.0,
            )
        except httpx.HTTPError:
            return False
        if response.status_code != 200:
            return False
        payload = response.json()
        return payload.get("public") is False

    def upload(self, object_path: str, content: bytes, mime_type: str) -> None:
        try:
            response = httpx.post(
                f"{self.base_url}/storage/v1/object/{self.bucket}/{object_path}",
                headers={**self._headers(mime_type), "x-upsert": "false"},
                content=content,
                timeout=30.0,
            )
        except httpx.HTTPError as exc:
            raise StorageError("Storage upload failed") from exc
        if response.status_code not in {200, 201}:
            raise StorageError("Storage upload failed")

    def delete_prefix(self, prefix: str) -> None:
        try:
            listed = httpx.post(
                f"{self.base_url}/storage/v1/object/list/{self.bucket}",
                headers=self._headers("application/json"),
                json={"prefix": prefix, "limit": 100},
                timeout=15.0,
            )
            if listed.status_code != 200:
                raise StorageError("Storage cleanup failed")
            names = []
            for item in listed.json():
                name = item.get("name")
                if name:
                    names.append(f"{prefix.rstrip('/')}/{name}" if not str(name).startswith(prefix) else name)
            # Nested files are stored as full object paths under the prefix.
            object_paths = [f"{prefix.rstrip('/')}/{item.get('name')}" for item in listed.json() if item.get("name")]
            if not object_paths:
                # Some listings already return full paths; fall back to prefix match via search.
                object_paths = names
            if object_paths:
                removed = httpx.request(
                    "DELETE",
                    f"{self.base_url}/storage/v1/object/{self.bucket}",
                    headers=self._headers("application/json"),
                    json={"prefixes": object_paths},
                    timeout=15.0,
                )
                if removed.status_code not in {200, 201}:
                    raise StorageError("Storage cleanup failed")
        except httpx.HTTPError as exc:
            raise StorageError("Storage cleanup failed") from exc

    def create_signed_url(self, object_path: str, expires_in: int = SIGNED_URL_TTL_SECONDS) -> str:
        try:
            response = httpx.post(
                f"{self.base_url}/storage/v1/object/sign/{self.bucket}/{object_path}",
                headers=self._headers("application/json"),
                json={"expiresIn": expires_in},
                timeout=15.0,
            )
        except httpx.HTTPError as exc:
            raise StorageError("Signed URL could not be created") from exc
        if response.status_code != 200:
            raise StorageError("Signed URL could not be created")
        signed = response.json().get("signedURL") or response.json().get("signedUrl")
        if not signed:
            raise StorageError("Signed URL could not be created")
        if signed.startswith("http"):
            return signed
        if signed.startswith("/"):
            return f"{self.base_url}/storage/v1{signed}"
        return f"{self.base_url}/storage/v1/{signed}"

    def object_exists(self, object_path: str) -> bool:
        try:
            response = httpx.get(
                f"{self.base_url}/storage/v1/object/info/{self.bucket}/{object_path}",
                headers=self._headers(),
                timeout=8.0,
            )
        except httpx.HTTPError:
            return False
        return response.status_code == 200

    def download(self, object_path: str) -> bytes:
        try:
            response = httpx.get(
                f"{self.base_url}/storage/v1/object/{self.bucket}/{object_path}",
                headers=self._headers(),
                timeout=30.0,
            )
        except httpx.HTTPError as exc:
            raise StorageError("Storage download failed") from exc
        if response.status_code != 200 or not response.content:
            raise StorageError("Storage download failed")
        return response.content


_STORAGE_OVERRIDE: StorageBackend | None = None
_STORAGE_HEALTH_CACHE: TtlCache[str] = TtlCache()


def set_storage_override(backend: StorageBackend | None) -> None:
    global _STORAGE_OVERRIDE
    _STORAGE_OVERRIDE = backend
    _STORAGE_HEALTH_CACHE.clear()


def clear_storage_health_cache() -> None:
    _STORAGE_HEALTH_CACHE.clear()


def get_storage() -> StorageBackend:
    if _STORAGE_OVERRIDE is not None:
        return _STORAGE_OVERRIDE
    return SupabaseStorage()


def _ping_storage_uncached() -> str:
    settings = get_settings()
    if not settings.supabase_url.strip() or not settings.supabase_service_role_key.strip():
        return "not_configured"
    try:
        return "ok" if SupabaseStorage().ping() else "error"
    except StorageError:
        return "error"


def ping_storage() -> str:
    if _STORAGE_OVERRIDE is not None:
        return "ok" if _STORAGE_OVERRIDE.ping() else "error"
    cached = _STORAGE_HEALTH_CACHE.get()
    if cached is not None:
        return cached
    result = _ping_storage_uncached()
    _STORAGE_HEALTH_CACHE.set(result, STORAGE_HEALTH_TTL_SECONDS)
    return result


def object_path_from_storage_path(storage_path: str) -> str:
    prefix = "vendor-docs/"
    if storage_path.startswith(prefix):
        return storage_path[len(prefix) :]
    return storage_path
