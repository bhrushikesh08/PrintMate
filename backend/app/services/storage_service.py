import os
from abc import ABC, abstractmethod
from pathlib import Path

import httpx
from fastapi import HTTPException, status

from app.core.config import get_settings


class StorageBackend(ABC):
    @abstractmethod
    def put_bytes(self, storage_key: str, data: bytes, content_type: str = "application/pdf") -> None:
        raise NotImplementedError

    @abstractmethod
    def get_bytes(self, storage_key: str) -> bytes:
        raise NotImplementedError

    @abstractmethod
    def delete(self, storage_key: str) -> None:
        raise NotImplementedError


class LocalStorageBackend(StorageBackend):
    def __init__(self, base_dir: str) -> None:
        self.base_path = Path(base_dir).resolve()
        self.base_path.mkdir(parents=True, exist_ok=True)

    def _resolve_safe_path(self, storage_key: str) -> Path:
        clean_key = storage_key.lstrip("/").replace("\\", "/")
        candidate = (self.base_path / clean_key).resolve()
        if not str(candidate).startswith(str(self.base_path)):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid storage key.",
            )
        return candidate

    def put_bytes(self, storage_key: str, data: bytes, content_type: str = "application/pdf") -> None:
        target = self._resolve_safe_path(storage_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = target.with_suffix(".tmp")
        with open(tmp_path, "wb") as f:
            f.write(data)
        os.replace(tmp_path, target)

    def get_bytes(self, storage_key: str) -> bytes:
        target = self._resolve_safe_path(storage_key)
        if not target.exists():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document file not found in private storage.",
            )
        return target.read_bytes()

    def delete(self, storage_key: str) -> None:
        target = self._resolve_safe_path(storage_key)
        if target.exists():
            target.unlink()


class SupabaseStorageBackend(StorageBackend):
    def __init__(self, supabase_url: str, service_role_key: str, bucket: str) -> None:
        if not supabase_url or not service_role_key:
            raise RuntimeError(
                "SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set when STORAGE_BACKEND=supabase."
            )
        self.base_url = supabase_url.rstrip("/")
        self.service_role_key = service_role_key
        self.bucket = bucket

    def _headers(self, content_type: str | None = None) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self.service_role_key}",
            "apikey": self.service_role_key,
        }
        if content_type:
            headers["Content-Type"] = content_type
        return headers

    def put_bytes(self, storage_key: str, data: bytes, content_type: str = "application/pdf") -> None:
        clean_key = storage_key.lstrip("/")
        url = f"{self.base_url}/storage/v1/object/{self.bucket}/{clean_key}"
        headers = self._headers(content_type)
        headers["x-upsert"] = "true"
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(url, headers=headers, content=data)
        if resp.status_code not in (200, 201):
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to store document in private object storage.",
            )

    def get_bytes(self, storage_key: str) -> bytes:
        clean_key = storage_key.lstrip("/")
        url = f"{self.base_url}/storage/v1/object/authenticated/{self.bucket}/{clean_key}"
        with httpx.Client(timeout=30.0) as client:
            resp = client.get(url, headers=self._headers())
        if resp.status_code == 404:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found in object storage.",
            )
        if resp.status_code != 200:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to retrieve document from private object storage.",
            )
        return resp.content

    def delete(self, storage_key: str) -> None:
        clean_key = storage_key.lstrip("/")
        url = f"{self.base_url}/storage/v1/object/{self.bucket}"
        with httpx.Client(timeout=15.0) as client:
            client.request("DELETE", url, headers=self._headers("application/json"), json={"prefixes": [clean_key]})


def get_storage_backend() -> StorageBackend:
    settings = get_settings()
    if settings.STORAGE_BACKEND.lower() == "supabase":
        return SupabaseStorageBackend(
            supabase_url=settings.SUPABASE_URL,
            service_role_key=settings.SUPABASE_SERVICE_ROLE_KEY,
            bucket=settings.SUPABASE_STORAGE_BUCKET,
        )
    return LocalStorageBackend(settings.LOCAL_STORAGE_PATH)
