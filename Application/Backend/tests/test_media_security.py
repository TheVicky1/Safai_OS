from io import BytesIO


import pytest
import httpx
from fastapi import HTTPException
from PIL import Image
from pydantic import ValidationError
from unittest.mock import Mock, AsyncMock
from uuid import uuid4

from Application.Backend.app.media import sanitize_image_bytes, SupabaseMediaGateway
from Application.Backend.app.config import Settings
from Application.Backend.app.models import Actor


def _make_image_bytes(image_format: str) -> bytes:
    buffer = BytesIO()

    image = Image.new("RGB", (1, 1))
    image.save(buffer, format=image_format)

    return buffer.getvalue()


def test_sanitize_image_strips_metadata_and_hashes_deterministically() -> None:
    source = Image.new("RGB", (4, 4), color="red")
    raw = BytesIO()
    source.save(raw, format="JPEG", exif=b"Exif\x00\x00unsafe-device-data")
    clean, first_hash, mime_type = sanitize_image_bytes(raw.getvalue())
    repeated, second_hash, _ = sanitize_image_bytes(raw.getvalue())
    assert mime_type == "image/jpeg"
    assert first_hash == second_hash
    assert clean == repeated
    with Image.open(BytesIO(clean)) as image:
        assert not image.getexif()


@pytest.mark.parametrize("payload,status_code", [(b"", 400), (b"bad", 400)])
def test_sanitize_rejects_invalid_images(payload: bytes, status_code: int) -> None:
    with pytest.raises(HTTPException) as error:
        sanitize_image_bytes(payload)
    assert error.value.status_code == status_code


def test_sanitize_rejects_oversized_images() -> None:
    with pytest.raises(HTTPException) as error:
        sanitize_image_bytes(b"x" * 11, max_bytes=10)
    assert error.value.status_code == 413


@pytest.mark.parametrize("image_format", ["GIF", "TIFF", "BMP"])
def test_sanitize_rejects_unsupported_formats(image_format: str) -> None:
    raw_bytes = _make_image_bytes(image_format)
    with pytest.raises(HTTPException) as error:
        sanitize_image_bytes(raw_bytes)

    assert error.value.status_code == 400
    assert error.value.detail == "unsupported image format"


@pytest.mark.parametrize("ttl", [30, 300, 3600])
@pytest.mark.anyio
async def test_signed_url_respects_configured_ttl(
    ttl: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = Settings(
        signed_url_ttl_seconds=ttl,
        supabase_url="https://storage.test",
        supabase_service_role_key="test-key",
    )
    gateway = SupabaseMediaGateway(settings)

    response = httpx.Response(
        status_code=200,
        json={"signedURL": "https://storage.test/signed"}
    )

    mock_post = AsyncMock(return_value=response)
    monkeypatch.setattr(gateway.client, "post", mock_post)

    actor_id = uuid4()
    incident_id = uuid4()
    object_path = f"{actor_id}/{incident_id}/test.png"

    try:
        result = await gateway.signed_url(
            actor=Mock(spec=Actor, actor_id=actor_id),
            incident_id=incident_id,
            bucket="incident-media",
            object_path=object_path,
        )

        mock_post.assert_awaited_once()

        assert mock_post.await_args.kwargs["json"] == {
            "expiresIn": ttl,
        }

        assert result == {
            "path": object_path,
            "signed_url": "https://storage.test/signed",
        }
    finally:
        await gateway.client.aclose()


@pytest.mark.parametrize("ttl", [29, 3601])
def test_rejects_out_of_range_ttl(ttl: int) -> None:
    with pytest.raises(ValidationError) as error:
        Settings(
            signed_url_ttl_seconds=ttl,
            supabase_url="https://storage.test",
            supabase_service_role_key="test-key",
        )

    assert any(
        item["loc"] == ("signed_url_ttl_seconds",)
        for item in error.value.errors()
    )


@pytest.mark.parametrize("content_type", ["application/x-msdownload", "image/svg+xml"])
@pytest.mark.anyio
async def test_analyze_draft_rejects_unsupported_types(client, content_type) -> None:
    response = await client.post(
        url="/incidents/drafts/analyze",
        headers={"Authorization": "Bearer citizen"},
        data={"incident_id": str(uuid4())},
        files={"file": ("sample.png", _make_image_bytes("PNG"), content_type)}
    )

    assert response.status_code == 415
    assert response.json()["detail"] == "only JPEG, PNG, and WebP images are accepted"


@pytest.mark.anyio
@pytest.mark.parametrize(
    "invalid_segment",
    [
        "..",
        "%2e%2e",
        "\\",
        "\\secret",
        "%5c",
        "%252e%252e",
        "#",
        "?",
        "%23",
        "%3F",
    ],
)
async def test_signed_url_rejects_invalid_object_path(
    invalid_segment: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    actor = Mock(spec=Actor)
    actor.actor_id = uuid4()
    incident_id = uuid4()

    object_path = f"{actor.actor_id}/{incident_id}/{invalid_segment}/photo.png"

    gateway = SupabaseMediaGateway(
        Settings(
            supabase_url="https://storage.test",
            supabase_service_role_key="test-key"
        )
    )

    mock_post = AsyncMock(
        return_value=httpx.Response(
            status_code=200,
            json={"signedURL": "https://storage.test/signed"}
        )
    )
    monkeypatch.setattr(gateway.client, "post", mock_post)

    try:
        with pytest.raises(HTTPException) as error:
            await gateway.signed_url(
                actor=actor,
                incident_id=incident_id,
                bucket="incident-media",
                object_path=object_path,
            )

        assert error.value.status_code == 400
        mock_post.assert_not_called()

    finally:
        await gateway.client.aclose()


@pytest.mark.anyio
async def test_signed_url_rejects_key_for_another_incident(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    incident_id = uuid4()
    object_path = f"{uuid4()}/{uuid4()}/photo.png"

    gateway = SupabaseMediaGateway(
        Settings(
            supabase_url="https://storage.test",
            supabase_service_role_key="test-key",
        )
    )
    mock_post = AsyncMock(
        return_value=httpx.Response(
            status_code=200,
            json={"signedURL": "https://storage.test/signed"},
        )
    )
    monkeypatch.setattr(gateway.client, "post", mock_post)

    try:
        with pytest.raises(HTTPException) as error:
            await gateway.signed_url(
                actor=Mock(spec=Actor),
                incident_id=incident_id,
                bucket="incident-media",
                object_path=object_path,
            )

        assert error.value.status_code == 400
        mock_post.assert_not_called()
    finally:
        await gateway.client.aclose()


@pytest.mark.anyio
@pytest.mark.parametrize(
    "bad_filename",
    ["", ".", "..", "../secret.png", "dir/file.png", "a\\b.png", "a%2eb.png", "a?x=1"],
)
async def test_signed_upload_rejects_invalid_filename(
    bad_filename: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    actor = Mock(spec=Actor)
    actor.actor_id = uuid4()
    gateway = SupabaseMediaGateway(
        Settings(
            supabase_url="https://storage.test",
            supabase_service_role_key="test-key",
        )
    )
    mock_post = AsyncMock()
    monkeypatch.setattr(gateway.client, "post", mock_post)

    try:
        with pytest.raises(HTTPException) as error:
            await gateway.signed_upload(
                actor=actor,
                incident_id=uuid4(),
                media_kind="REPORT",
                filename=bad_filename,
            )
        assert error.value.status_code == 400
        mock_post.assert_not_called()
    finally:
        await gateway.client.aclose()


@pytest.mark.anyio
async def test_signed_url_rejects_non_uuid_actor_segment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    incident_id = uuid4()
    gateway = SupabaseMediaGateway(
        Settings(
            supabase_url="https://storage.test",
            supabase_service_role_key="test-key",
        )
    )
    mock_post = AsyncMock()
    monkeypatch.setattr(gateway.client, "post", mock_post)

    try:
        with pytest.raises(HTTPException) as error:
            await gateway.signed_url(
                actor=Mock(spec=Actor),
                incident_id=incident_id,
                bucket="incident-media",
                object_path=f"not-a-uuid/{incident_id}/photo.png",
            )
        assert error.value.status_code == 400
        mock_post.assert_not_called()
    finally:
        await gateway.client.aclose()
