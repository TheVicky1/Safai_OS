import cv2
import numpy as np
import pytest

from src.utils.image_quality import assess_image_quality


def _checkerboard(size: int = 128, square: int = 8) -> np.ndarray:
    rows, cols = np.indices((size, size))
    gray = (((rows // square) + (cols // square)) % 2 * 255).astype(np.uint8)
    return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)


def _solid(value: int) -> np.ndarray:
    return np.full((64, 64, 3), value, dtype=np.uint8)


def test_sharp_checkerboard_passes_all_checks():
    result = assess_image_quality(_checkerboard())

    assert result.blur_score > 100.0
    assert result.mean_brightness == pytest.approx(127.5)
    assert not result.is_blurry
    assert not result.is_too_dark
    assert not result.is_overexposed
    assert result.warnings == []


def test_gaussian_blur_is_flagged_as_blurry():
    sharp = _checkerboard()
    blurred = cv2.GaussianBlur(sharp, (31, 31), 0)

    result = assess_image_quality(blurred)

    assert result.blur_score < assess_image_quality(sharp).blur_score
    assert result.is_blurry
    assert not result.is_too_dark
    assert not result.is_overexposed
    assert len(result.warnings) == 1
    assert "blurry" in result.warnings[0]


def test_dark_frame_is_flagged_as_too_dark():
    result = assess_image_quality(_solid(10))

    assert result.mean_brightness == pytest.approx(10.0)
    assert result.is_too_dark
    assert not result.is_overexposed
    assert any("too dark" in warning for warning in result.warnings)


def test_bright_frame_is_flagged_as_overexposed():
    result = assess_image_quality(_solid(245))

    assert result.mean_brightness == pytest.approx(245.0)
    assert result.is_overexposed
    assert not result.is_too_dark
    assert any("overexposed" in warning for warning in result.warnings)


def test_thresholds_are_configurable():
    result = assess_image_quality(
        _solid(100), blur_threshold=0.0, dark_threshold=101.0, bright_threshold=99.0
    )

    assert not result.is_blurry
    assert result.is_too_dark
    assert result.is_overexposed


def test_brightness_equal_to_a_threshold_is_not_flagged():
    result = assess_image_quality(
        _solid(100), dark_threshold=100.0, bright_threshold=100.0
    )

    assert not result.is_too_dark
    assert not result.is_overexposed


@pytest.mark.parametrize(
    "invalid",
    [
        None,
        [[[0, 0, 0]]],
        np.array([], dtype=np.uint8),
        np.zeros((0, 10, 3), dtype=np.uint8),
        np.zeros((10, 10), dtype=np.uint8),
        np.zeros((10, 10, 4), dtype=np.uint8),
        np.zeros((10, 10, 3), dtype=np.float32),
    ],
    ids=[
        "none",
        "list",
        "empty",
        "zero-height",
        "grayscale",
        "four-channel",
        "float",
    ],
)
def test_invalid_input_raises_value_error(invalid):
    with pytest.raises(ValueError, match="image_bgr"):
        assess_image_quality(invalid)
