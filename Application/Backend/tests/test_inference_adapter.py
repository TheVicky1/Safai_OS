import asyncio
import hashlib
from io import BytesIO
from pathlib import Path
from threading import Event
from unittest.mock import Mock

import numpy as np
import pytest
from PIL import Image
from pydantic import ValidationError

from Application.Backend.app.config import Settings
from Application.Backend.app.inference_adapter import E002InferenceAdapter
from Application.Backend.app.models import DetectionResponse
from src.detection.boxes import BoundingBox, Prediction


class FakeDetector:
    def __init__(self, _config: object) -> None:
        pass

    def predict(self, _image: np.ndarray) -> list[Prediction]:
        box = BoundingBox(0.1, 0.2, 0.4, 0.5)
        return [Prediction(box, 0, 0.9, "plastic_bottle")]


def test_checkpoint_hash_mismatch_fails_closed(tmp_path) -> None:
    weights = tmp_path / "best.pt"
    weights.write_bytes(b"wrong")
    adapter = E002InferenceAdapter(
        Settings(e002_weights_path=weights, e002_expected_sha256="0" * 64),
        detector_factory=FakeDetector,
    )
    with pytest.raises(RuntimeError, match="integrity"):
        adapter.verify_checkpoint()


def test_checkpoint_empty_expected_sha256_fails_closed(tmp_path) -> None:
    weights = tmp_path / "best.pt"
    weights.write_bytes(b"expected")
    adapter = E002InferenceAdapter(
        Settings(e002_weights_path=weights, e002_expected_sha256="   "),
        detector_factory=FakeDetector,
    )
    with pytest.raises(RuntimeError, match="not configured"):
        adapter.verify_checkpoint()


def test_prediction_maps_to_detection_response(tmp_path) -> None:
    weights = tmp_path / "best.pt"
    weights.write_bytes(b"expected")
    adapter = E002InferenceAdapter(
        Settings(
            e002_weights_path=weights,
            e002_expected_sha256=hashlib.sha256(b"expected").hexdigest(),
        ),
        detector_factory=FakeDetector,
    )
    response = adapter._predict(np.zeros((10, 10, 3), dtype=np.uint8))
    assert response.num_detections == 1
    assert response.detections[0].class_name == "plastic_bottle"
    assert response.detections[0].box.xmax == 0.4


@pytest.fixture
def image_payload() -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (10, 10)).save(buffer, format="PNG")
    return buffer.getvalue()


@pytest.fixture
def checkpoint_settings(tmp_path: Path) -> Settings:
    weights = tmp_path / "best.pt"
    checkpoint = b"fake checkpoint for adapter tests"
    weights.write_bytes(checkpoint)
    return Settings(
        e002_weights_path=weights,
        e002_expected_sha256=hashlib.sha256(checkpoint).hexdigest(),
    )


@pytest.mark.anyio
async def test_analysis_surfaces_inference_timeout(
    checkpoint_settings: Settings, image_payload: bytes
) -> None:
    release = Event()

    class SlowDetector(FakeDetector):
        def predict(self, image: np.ndarray) -> list[Prediction]:
            if not release.wait(timeout=2):
                raise AssertionError("test detector was not released")
            return super().predict(image)

    timeout_override = {"inference_timeout_seconds": 0.1}
    settings = checkpoint_settings.model_copy(update=timeout_override)
    adapter = E002InferenceAdapter(settings, detector_factory=SlowDetector)
    try:
        with pytest.raises(TimeoutError, match="E002 inference timed out"):
            await adapter.analyze_bytes(image_payload)
    finally:
        # Timing out the await does not stop the detector thread.
        release.set()


@pytest.mark.anyio
async def test_analysis_preserves_the_five_class_taxonomy(
    checkpoint_settings: Settings, image_payload: bytes
) -> None:
    taxonomy = [
        (0, "plastic_bottle"),
        (1, "plastic_wrapper_bag"),
        (2, "paper_cardboard"),
        (3, "glass_bottle_container"),
        (4, "metal_can"),
    ]
    box = BoundingBox(0.1, 0.2, 0.4, 0.5)
    predictions = [Prediction(box, idx, 0.9, name) for idx, name in taxonomy]

    detector = Mock(spec=FakeDetector)
    detector.predict.return_value = predictions
    adapter = E002InferenceAdapter(
        checkpoint_settings,
        detector_factory=Mock(return_value=detector),
    )

    response = await adapter.analyze_bytes(image_payload)

    assert response.num_detections == len(taxonomy)
    assert [
        (item.class_id, item.class_name) for item in response.detections
    ] == taxonomy
    assert all(item.confidence == 0.9 for item in response.detections)
    expected_box = {"xmin": 0.1, "ymin": 0.2, "xmax": 0.4, "ymax": 0.5}
    boxes = [item.box.model_dump() for item in response.detections]
    assert boxes == [expected_box] * len(taxonomy)


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("idx", "error_type"), [(-1, "greater_than_equal"), (5, "less_than_equal")]
)
async def test_analysis_rejects_invalid_class_ids(
    checkpoint_settings: Settings,
    image_payload: bytes,
    idx: int,
    error_type: str,
) -> None:
    detector = Mock(spec=FakeDetector)
    detector.predict.return_value = [
        Prediction(BoundingBox(0.1, 0.2, 0.4, 0.5), idx, 0.9, "unknown")
    ]
    adapter = E002InferenceAdapter(
        checkpoint_settings,
        detector_factory=Mock(return_value=detector),
    )

    with pytest.raises(ValidationError) as exc:
        await adapter.analyze_bytes(image_payload)

    (error,) = exc.value.errors()
    assert error["loc"] == ("class_id",)
    assert error["type"] == error_type


@pytest.mark.anyio
async def test_analysis_rejects_missing_checkpoint(
    tmp_path: Path, image_payload: bytes
) -> None:
    factory = Mock()
    adapter = E002InferenceAdapter(
        Settings(e002_weights_path=tmp_path / "missing.pt"),
        detector_factory=factory,
    )

    with pytest.raises(RuntimeError, match="E002 checkpoint is unavailable"):
        await adapter.analyze_bytes(image_payload)

    factory.assert_not_called()


@pytest.mark.anyio
async def test_analysis_serializes_two_requests_at_concurrency_one(
    checkpoint_settings: Settings,
    image_payload: bytes,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    loop = asyncio.get_running_loop()
    first_predicting = asyncio.Event()
    second_started = asyncio.Event()
    release = Event()
    dispatch = Mock(side_effect=asyncio.to_thread)
    monkeypatch.setattr(asyncio, "to_thread", dispatch)

    class BlockingDetector(FakeDetector):
        def predict(self, image: np.ndarray) -> list[Prediction]:
            loop.call_soon_threadsafe(first_predicting.set)
            if not release.wait(timeout=5):
                raise AssertionError("test detector was not released")
            return super().predict(image)

    settings = checkpoint_settings.model_copy(
        update={"inference_max_concurrency": 1, "inference_timeout_seconds": 5}
    )
    adapter = E002InferenceAdapter(settings, detector_factory=BlockingDetector)

    async def analyze_second() -> DetectionResponse:
        second_started.set()
        return await adapter.analyze_bytes(image_payload)

    tasks = [asyncio.create_task(adapter.analyze_bytes(image_payload))]
    try:
        await asyncio.wait_for(first_predicting.wait(), timeout=2)
        tasks.append(asyncio.create_task(analyze_second()))
        await asyncio.wait_for(second_started.wait(), timeout=2)
        # The second task hits its first await before this one resumes.
        # It must wait for a permit rather than submit work to the thread pool.
        assert dispatch.call_count == 1
    finally:
        release.set()
        await asyncio.wait_for(
            asyncio.gather(*tasks, return_exceptions=True), timeout=5
        )

    assert dispatch.call_count == 2
    assert [task.result().num_detections for task in tasks] == [1, 1]
