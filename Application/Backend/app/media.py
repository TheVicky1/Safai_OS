"""Private Supabase Storage signed URL operations and image sanitization."""

import hashlib
from io import BytesIO
from typing import Protocol
from urllib.parse import unquote
from uuid import UUID

import httpx
from fastapi import HTTPException, status
from PIL import Image, UnidentifiedImageError

from .config import Settings
from .models import Actor


def sanitize_image_bytes(
    raw_bytes: bytes, max_bytes: int = 10 * 1024 * 1024
) -> tuple[bytes, str, str]:
    """Decode and re-encode a supported image without source metadata."""
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="image payload is empty")
    if len(raw_bytes) > max_bytes:
        raise HTTPException(status_code=413, detail="image payload exceeds size limit")
    try:
        with Image.open(BytesIO(raw_bytes)) as source:
            source.load()
            image_format = source.format
            image = source.convert("RGB")
    except (OSError, UnidentifiedImageError) as exc:
        raise HTTPException(status_code=400, detail="image payload is invalid") from exc
    formats = {
        "JPEG": ("JPEG", "image/jpeg"),
        "PNG": ("PNG", "image/png"),
        "WEBP": ("WEBP", "image/webp"),
    }
    if image_format not in formats:
        raise HTTPException(status_code=400, detail="unsupported image format")
    output_format, mime_type = formats[image_format]
    output = BytesIO()
    save_options = {"quality": 95, "optimize": True} if output_format == "JPEG" else {}
    image.save(output, format=output_format, **save_options)
    clean_bytes = output.getvalue()
    return clean_bytes, hashlib.sha256(clean_bytes).hexdigest(), mime_type


class MediaGateway(Protocol):
    async def signed_upload(
        self, actor: Actor, incident_id: UUID, media_kind: str, filename: str
    ) -> dict[str, str]: ...

    async def signed_url(
        self, actor: Actor, incident_id: UUID, bucket: str, object_path: str
    ) -> dict[str, str]: ...


class SupabaseMediaGateway:
    """Uses server-only credentials after command-layer authorization has succeeded."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.client = httpx.AsyncClient(timeout=10.0)

    async def signed_upload(
        self, actor: Actor, incident_id: UUID, media_kind: str, filename: str
    ) -> dict[str, str]:
        decoded_name = unquote(filename)
        if (
            not decoded_name
            or decoded_name in {".", ".."}
            or any(char in decoded_name for char in ("/", "\\", "%", "#", "?"))
            or any(char in filename for char in ("/", "\\", "%", "#", "?"))
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="invalid media filename",
            )
        bucket = "incident-media" if media_kind == "REPORT" else "cleanup-evidence"
        path = f"{actor.actor_id}/{incident_id}/{filename}"
        return await self._sign(bucket, path, upload=True)

    async def signed_url(
        self, actor: Actor, incident_id: UUID, bucket: str, object_path: str
    ) -> dict[str, str]:
        decoded_path = unquote(object_path)
        segments = decoded_path.split("/")
        if (
            len(segments) < 3
            or any(segment in {"", ".", ".."} for segment in segments)
            or any(char in decoded_path for char in ("\\", "%", "#", "?"))
            or segments[1] != str(incident_id)
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="invalid media object path",
            )
        try:
            UUID(segments[0])
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="invalid media object path",
            ) from exc

        return await self._sign(bucket, object_path, upload=False)

    async def _sign(self, bucket: str, path: str, upload: bool) -> dict[str, str]:
        key = self.settings.supabase_service_role_key.get_secret_value()
        if not self.settings.supabase_url or not key:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="storage is not configured",
            )
        headers = {
            "apikey": key,
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        }
        endpoint = "upload/sign" if upload else "sign"
        payload: dict[str, object] = {"expiresIn": self.settings.signed_url_ttl_seconds}
        if upload:
            response = await self.client.post(
                (
                    f"{self.settings.supabase_url.rstrip('/')}/storage/v1/object/"
                    f"{endpoint}/{bucket}/{path}"
                ),
                headers=headers,
                json={},
            )
        else:
            response = await self.client.post(
                (
                    f"{self.settings.supabase_url.rstrip('/')}/storage/v1/object/"
                    f"{endpoint}/{bucket}/{path}"
                ),
                headers=headers,
                json=payload,
            )
        if response.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY, detail="storage signing failed"
            )
        data = response.json()
        signed_url = data.get("signedURL") or data.get("signedUrl")
        if not signed_url:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="storage signing returned no URL",
            )
        return {"path": path, "signed_url": signed_url}


class InMemoryMediaGateway:
    """Offline deterministic signed URLs used only in tests."""

    async def signed_upload(
        self, actor: Actor, incident_id: UUID, media_kind: str, filename: str
    ) -> dict[str, str]:
        bucket = "incident-media" if media_kind == "REPORT" else "cleanup-evidence"
        path = f"{actor.actor_id}/{incident_id}/{filename}"
        return {
            "path": path,
            "signed_url": f"https://storage.test/upload/{bucket}/{path}",
        }

    async def signed_url(
        self, actor: Actor, incident_id: UUID, bucket: str, object_path: str
    ) -> dict[str, str]:
        return {
            "path": object_path,
            "signed_url": f"https://storage.test/read/{bucket}/{object_path}",
        }
