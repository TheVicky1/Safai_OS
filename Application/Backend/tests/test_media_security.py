from io import BytesIO

import pytest
from fastapi import HTTPException
from PIL import Image

from Application.Backend.app.media import sanitize_image_bytes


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

