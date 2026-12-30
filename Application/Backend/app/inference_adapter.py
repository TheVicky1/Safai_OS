"""Single-worker adapter for the frozen E002 detector."""

import asyncio
import hashlib
from io import BytesIO
import time
from collections.abc import Callable
from typing import Protocol

import numpy as np
from PIL import Image

from src.api.schemas import (
    DetectionBoxSchema,
    DetectionItemSchema,
    DetectionResponseSchema,
)
from src.inference.base import DetectorConfig
from src.inference.engine import YOLOInferenceEngine

from .config import Settings
from .models import DetectionBox, DetectionItem, DetectionResponse


class Detector(Protocol):
    def predict(self, image: np.ndarray) -> list[object]: ...


class E002InferenceAdapter:
    """Loads exactly one E002 model per process and serializes GPU inference."""

    def __init__(
        self,
        settings: Settings,
        detector_factory: Callable[[DetectorConfig], Detector] = YOLOInferenceEngine,
    ) -> None:
        self._settings = settings
        self._detector_factory = detector_factory
        self._detector: Detector | None = None
        self._guard = asyncio.Semaphore(settings.inference_max_concurrency)
        self._hash_verified = False

    @property
    def loaded(self) -> bool:
        return self._detector is not None

    def verify_checkpoint(self) -> None:
        expected = self._settings.e002_expected_sha256.strip()
        if not expected:
            raise RuntimeError("E002 expected SHA-256 checksum is not configured")
        path = self._settings.e002_weights_path
        if not path.is_file():
            raise RuntimeError("E002 checkpoint is unavailable")
        with path.open("rb") as fh:
            if hasattr(hashlib, "file_digest"):
                digest = hashlib.file_digest(fh, "sha256").hexdigest()
            else:
                hasher = hashlib.sha256()
                for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                    hasher.update(chunk)
                digest = hasher.hexdigest()
        if digest.lower() != expected.lower():
            raise RuntimeError("E002 checkpoint integrity verification failed")
        self._hash_verified = True

    def _load_detector(self) -> Detector:
        if not self._hash_verified:
            self.verify_checkpoint()
        if self._detector is None:
            config = DetectorConfig(
                weights_path=str(self._settings.e002_weights_path),
                imgsz=self._settings.e002_imgsz,
                conf_threshold=self._settings.e002_confidence,
                iou_threshold=self._settings.e002_iou,
                device=self._settings.e002_device,
                half_precision=self._settings.e002_half,
            )
            self._detector = self._detector_factory(config)
        return self._detector

    async def analyze_bytes(self, payload: bytes) -> DetectionResponse:
        """Decode a validated image and map it to the frozen prediction contract."""
        try:
            image = Image.open(BytesIO(payload)).convert("RGB")
        except Exception as exc:  # Pillow exposes multiple decoder exception classes.
            raise ValueError("image must be a valid JPEG or PNG") from exc
        array = np.asarray(image)
        async with self._guard:
            try:
                return await asyncio.wait_for(
                    asyncio.to_thread(self._predict, array),
                    timeout=self._settings.inference_timeout_seconds,
                )
            except TimeoutError as exc:
                raise TimeoutError("E002 inference timed out") from exc

    def _predict(self, image: np.ndarray) -> DetectionResponse:
        detector = self._load_detector()
        started = time.perf_counter()
        predictions = detector.predict(image)
        elapsed = (time.perf_counter() - started) * 1000
        detections: list[DetectionItem] = []
        for prediction in predictions:
            box = prediction.box
            detections.append(
                DetectionItem(
                    class_id=int(prediction.class_id),
                    class_name=str(prediction.class_name),
                    confidence=float(prediction.confidence),
                    box=DetectionBox(
                        xmin=float(box.xmin),
                        ymin=float(box.ymin),
                        xmax=float(box.xmax),
                        ymax=float(box.ymax),
                    ),
                )
            )
        response = DetectionResponse(
            num_detections=len(detections),
            inference_time_ms=elapsed,
            detections=detections,
        )
        self._validate_against_frozen_schema(response)
        return response

    @staticmethod
    def _validate_against_frozen_schema(response: DetectionResponse) -> None:
        """Keep the backend mapping compatible with the existing response contract."""
        DetectionResponseSchema(
            status=response.status,
            num_detections=response.num_detections,
            inference_time_ms=response.inference_time_ms,
            detections=[
                DetectionItemSchema(
                    class_id=detection.class_id,
                    class_name=detection.class_name,
                    confidence=detection.confidence,
                    box=DetectionBoxSchema(
                        xmin=detection.box.xmin,
                        ymin=detection.box.ymin,
                        xmax=detection.box.xmax,
                        ymax=detection.box.ymax,
                    ),
                )
                for detection in response.detections
            ],
        )
