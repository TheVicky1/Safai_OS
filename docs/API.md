# SafaiOS - Edge Detection API Specification

This document details the REST API endpoints, payload schemas, error formats, and performance expectations for the SafaiOS computer vision edge inference service.

---

## 1. Overview and Base URL

The SafaiOS inference service provides high-performance, low-latency object detection on edge devices (NVIDIA Jetson, edge gateways) and central GPU clusters.

- **Default Base URL**: `http://localhost:8000`
- **Protocol**: HTTP/1.1 and HTTP/2
- **Data Formats**: `multipart/form-data` for image ingestion; `application/json` for responses.

---

## 2. API Endpoints

### 2.1 Single Image Detection (`POST /v1/detect`)

Executes YOLO11s waste detection on a single uploaded image.

#### Request
- **Method**: `POST`
- **Content-Type**: `multipart/form-data`
- **Parameters**:
  - `file` (Required): Binary image file (`image/jpeg`, `image/png`, `image/webp`). Max file size: 10 MB.
  - `confidence_threshold` (Optional, float): Minimum detection score (default: `0.25`, range: `[0.01, 1.0]`).
  - `iou_threshold` (Optional, float): NMS intersection-over-union threshold (default: `0.60`, range: `[0.01, 1.0]`).

#### Example Curl Command
```bash
curl -X POST "http://localhost:8000/v1/detect" \
  -F "file=@sample_waste.jpg" \
  -F "confidence_threshold=0.25"
```

#### Response (200 OK)
```json
{
  "status": "success",
  "num_detections": 2,
  "inference_time_ms": 11.4,
  "device": "cuda:0",
  "model_version": "safaios_yolo11s_v10k_img768",
  "detections": [
    {
      "class_id": 0,
      "class_name": "plastic_bottle",
      "confidence": 0.9412,
      "box": {
        "xmin": 0.1245,
        "ymin": 0.3412,
        "xmax": 0.2854,
        "ymax": 0.6521
      }
    },
    {
      "class_id": 1,
      "class_name": "plastic_wrapper_bag",
      "confidence": 0.8735,
      "box": {
        "xmin": 0.4512,
        "ymin": 0.5120,
        "xmax": 0.7812,
        "ymax": 0.8941
      }
    }
  ]
}
```

---

### 2.2 Batch Frame Detection (`POST /v1/detect/batch`)

Executes batched inference across multiple synchronized camera frames from municipal inspection vehicles.

#### Request
- **Method**: `POST`
- **Content-Type**: `multipart/form-data`
- **Parameters**:
  - `files` (Required): Multiple image files (up to 16 frames per request).

#### Response (200 OK)
```json
{
  "status": "success",
  "batch_size": 2,
  "total_detections": 4,
  "batch_inference_time_ms": 18.2,
  "results": [
    {
      "frame_index": 0,
      "num_detections": 2,
      "detections": [...]
    },
    {
      "frame_index": 1,
      "num_detections": 2,
      "detections": [...]
    }
  ]
}
```

---

### 2.3 Health Check (`GET /v1/health`)

Returns device compute status, loaded model checkpoint, and memory allocation.

#### Response (200 OK)
```json
{
  "status": "healthy",
  "service": "safaios-vision-engine",
  "version": "1.0.0",
  "device": {
    "type": "cuda",
    "name": "NVIDIA Jetson Orin Nano",
    "vram_allocated_mb": 412.5,
    "vram_total_mb": 7680.0
  },
  "model_loaded": true,
  "weights_checkpoint": "safaios_yolo11s_v10k_img768.pt"
}
```

---

## 3. Standard Error Responses

| HTTP Code | Reason | Example Response Body |
| :---: | :--- | :--- |
| **400** | Bad Request / Unsupported File Format | `{"status": "error", "message": "Unsupported media format. Expected JPEG, PNG, or WebP."}` |
| **413** | Payload Too Large | `{"status": "error", "message": "Uploaded file exceeds maximum limit of 10 MB."}` |
| **422** | Unprocessable Entity / Validation Error | `{"status": "error", "message": "confidence_threshold must be between 0.01 and 1.0."}` |
| **503** | Service Unavailable / Model Initializing | `{"status": "error", "message": "Vision engine is warming up. Retry in a few seconds."}` |

---

## 4. Latency and Performance Benchmarks

| Hardware Target | Execution Engine | Batch Size | Average Latency | Target FPS |
| :--- | :--- | :---: | :---: | :---: |
| **NVIDIA Jetson Orin Nano (8GB)** | TensorRT FP16 (768px) | 1 | **12 - 16 ms** | 60+ FPS |
| **NVIDIA RTX 4060 / T4** | PyTorch / CUDA FP16 | 4 | **6 - 9 ms** | 100+ FPS |
| **Intel Core i7-13700H** | OpenVINO / CPU FP32 | 1 | **45 - 65 ms** | 15 - 20 FPS |

---

## 5. Request Limits, Timeouts & Retry Policy

Mobile and web clients integrating `/v1/detect`, the batch endpoint, or the backend draft-analysis routes should budget for the operational limits below. Recommended client-side settings:

| Parameter | Recommended Limit | Notes |
| :--- | :--- | :--- |
| Max Image Upload Size | `10 MB` per image | Compress high-res mobile photos before upload; larger payloads are rejected with `413` |
| Supported MIME Types | `image/jpeg`, `image/png`, `image/webp` | Unsupported binary payloads are rejected with `400` (undecodable) or `415` (wrong content type) |
| Inference Timeout | `5000 ms` (`5s`) | Client HTTP timeout for single-image `/v1/detect`; the backend server-side budget is larger (see below) |
| Retry Strategy | Exponential backoff (`1s`, `2s`, `4s`) | Respect the `Retry-After` header on `429` or `503` before backing off |

### 5.1 Server-Enforced Limits

These are the values the backend actually enforces at runtime. Defaults live in `Application/Backend/app/config.py` and can be overridden with environment variables (the field name upper-cased, for example `INFERENCE_TIMEOUT_SECONDS`).

| Server Limit | Default Value | Enforced In | On Violation |
| :--- | :--- | :--- | :--- |
| Image upload size | `10 MB` (`10 * 1024 * 1024` bytes) | `sanitize_image_bytes` in `Application/Backend/app/media.py` | `413` - `image payload exceeds size limit` |
| Image content type | `image/jpeg`, `image/png`, `image/webp` | `Application/Backend/app/main.py` (analysis route) and `app/media.py` (decoder allowlist) | `415` for other content types; `400` for empty or undecodable payloads |
| Inference timeout | `20 s` per request (cap `120 s`) | `asyncio.wait_for` in `Application/Backend/app/inference_adapter.py`, setting `inference_timeout_seconds` | `TimeoutError` surfaces as `500` |
| Inference concurrency | `1` concurrent prediction (cap `8`) | `asyncio.Semaphore` in `Application/Backend/app/inference_adapter.py` | Requests queue instead of failing |

Because the server-side inference budget defaults to `20 s`, a client that must never block the UI for that long should prefer the `5000 ms` client timeout above, cancel the request, and retry once later rather than waiting the full server budget.

### 5.2 Rate Limiting and `Retry-After`

The backend applies a per-process sliding-window limiter (`Application/Backend/app/rate_limit.py`) keyed by actor token (or client IP when unauthenticated) plus request class:

| Request Class | Routes | Default Budget | Window |
| :--- | :--- | :---: | :---: |
| Read | `GET` endpoints | `120` requests | `60 s` |
| Mutation | non-`GET` endpoints except analysis | `30` requests | `60 s` |
| Analysis | `/incidents/drafts/analyze` | `8` requests | `60 s` |

When a budget is exhausted the client receives `429 Too Many Requests` with two machine-readable hints:

- `Retry-After: <seconds>` response header - an integer number of seconds (always at least `1`) until the oldest tracked request leaves the sliding window.
- Body: `{"detail": "rate limit exceeded", "error": {"code": "429", "message": "rate limit exceeded"}}`

### 5.3 Client Retry Guidance

1. **`429`**: read `Retry-After` and do not send another request until that many seconds have elapsed. If the header is missing or you retry a different endpoint, use exponential backoff (`1s`, `2s`, `4s`) and cap retries at 3 attempts.
2. **`503`**: the dependency is unavailable (for example storage or the repository is not configured, or the engine is warming up). Back off exponentially and retry; do not retry in a tight loop.
3. **`502`**: storage signing failed upstream. Treat as transient and back off.
4. **`413` / `415` / `400`**: client errors. Do not retry; compress or re-encode the image (JPEG, PNG, or WebP, at most `10 MB`) and resend.
5. **`500` after a long pause**: the inference budget may have been exceeded. Retry once with backoff; if it persists, report the `X-Request-ID` response header (set by `Application/Backend/app/logging_middleware.py` on every response) to the maintainers.

Mutation routes also accept an `Idempotency-Key` header, so a retried `POST` after a network failure does not double-apply the same citizen action.
