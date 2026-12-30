import json
import logging
import uuid
from typing import Any

import pytest

from Application.Backend.app.logging_middleware import RequestLoggingMiddleware


class RecordingApp:
    """Minimal ASGI app that replies with a fixed status and records scopes."""

    def __init__(
        self, status_code: int = 200, *, exc: Exception | None = None
    ) -> None:
        self.status_code = status_code
        self.exc = exc
        self.seen_scopes: list[dict[str, Any]] = []

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        self.seen_scopes.append(scope)
        if scope["type"] != "http":
            return
        if self.exc is not None:
            raise self.exc
        await send(
            {
                "type": "http.response.start",
                "status": self.status_code,
                "headers": [(b"content-type", b"application/json")],
            }
        )
        await send({"type": "http.response.body", "body": b"{}"})


def make_scope(
    method: str = "GET",
    path: str = "/health",
    headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    return {
        "type": "http",
        "asgi": {"version": "3.0"},
        "method": method,
        "path": path,
        "headers": [
            (key.lower().encode(), value.encode())
            for key, value in (headers or {}).items()
        ],
    }


async def invoke(app: Any, scope: dict[str, Any]) -> list[dict[str, Any]]:
    sent: list[dict[str, Any]] = []

    async def receive() -> dict[str, Any]:
        return {"type": "http.request", "body": b""}

    async def send(message: dict[str, Any]) -> None:
        sent.append(message)

    await app(scope, receive, send)
    return sent


def response_header(sent: list[dict[str, Any]], name: bytes) -> bytes:
    start = next(m for m in sent if m["type"] == "http.response.start")
    value = next(v for k, v in start["headers"] if k == name)
    return value


def structured_records(caplog: pytest.LogCaptureFixture) -> list[dict[str, Any]]:
    return [
        json.loads(record.getMessage())
        for record in caplog.records
        if record.name == "safaios.request"
    ]


def make_raw_scope(request_id: bytes) -> dict[str, Any]:
    return {
        "type": "http",
        "asgi": {"version": "3.0"},
        "method": "GET",
        "path": "/health",
        "headers": [(b"x-request-id", request_id)],
    }


def assert_generated_uuid(value: str) -> None:
    assert value
    assert str(uuid.UUID(value)) == value


@pytest.mark.anyio
@pytest.mark.parametrize(
    "request_id",
    ["req-123", "mixed-case-id", "trace:span_1.2-3", "a" * 128],
)
async def test_valid_request_ids_are_preserved(
    request_id: str,
) -> None:
    app = RequestLoggingMiddleware(RecordingApp(status_code=200))
    sent = await invoke(app, make_raw_scope(request_id.encode()))
    assert response_header(sent, b"x-request-id") == request_id.encode()


@pytest.mark.anyio
async def test_incoming_request_id_is_preserved_on_response_and_log_record(
    caplog: pytest.LogCaptureFixture,
) -> None:
    app = RequestLoggingMiddleware(RecordingApp(status_code=200))
    with caplog.at_level(logging.INFO, logger="safaios.request"):
        sent = await invoke(
            app,
            make_scope(
                method="POST",
                path="/reports",
                headers={"X-Request-ID": "req-123", "Authorization": "Bearer tok"},
            ),
        )
    assert response_header(sent, b"x-request-id") == b"req-123"
    records = structured_records(caplog)
    assert len(records) == 1
    assert records[0]["request_id"] == "req-123"
    assert records[0]["method"] == "POST"
    assert records[0]["path"] == "/reports"
    assert records[0]["status_code"] == 200


@pytest.mark.anyio
async def test_request_id_lookup_survives_mixed_case_headers(
    caplog: pytest.LogCaptureFixture,
) -> None:
    app = RequestLoggingMiddleware(RecordingApp())
    with caplog.at_level(logging.INFO, logger="safaios.request"):
        sent = await invoke(
            app, make_scope(headers={"x-ReQuEsT-iD": "mixed-case-id"})
        )
    assert response_header(sent, b"x-request-id") == b"mixed-case-id"
    assert structured_records(caplog)[0]["request_id"] == "mixed-case-id"


@pytest.mark.anyio
async def test_missing_request_id_generates_a_fresh_fallback(
    caplog: pytest.LogCaptureFixture,
) -> None:
    app = RequestLoggingMiddleware(RecordingApp())
    with caplog.at_level(logging.INFO, logger="safaios.request"):
        sent = await invoke(app, make_scope(method="GET", path="/metrics"))
    generated = response_header(sent, b"x-request-id").decode()
    assert generated
    uuid.UUID(generated)
    records = structured_records(caplog)
    assert len(records) == 1
    assert records[0]["request_id"] == generated


@pytest.mark.anyio
@pytest.mark.parametrize("status_code", [200, 201, 403, 500])
async def test_log_record_reports_telemetry_without_sensitive_headers(
    caplog: pytest.LogCaptureFixture, status_code: int
) -> None:
    app = RequestLoggingMiddleware(RecordingApp(status_code=status_code))
    with caplog.at_level(logging.INFO, logger="safaios.request"):
        await invoke(
            app,
            make_scope(
                method="PUT",
                path="/incidents/9",
                headers={
                    "Authorization": "Bearer super-secret-token",
                    "Cookie": "session=secret-session",
                },
            ),
        )
    records = structured_records(caplog)
    assert len(records) == 1
    record = records[0]
    assert set(record) == {
        "timestamp_ist",
        "request_id",
        "method",
        "path",
        "status_code",
        "duration_ms",
    }
    assert record["status_code"] == status_code
    assert record["method"] == "PUT"
    assert record["path"] == "/incidents/9"
    assert isinstance(record["duration_ms"], float)
    assert record["duration_ms"] >= 0
    assert "super-secret-token" not in json.dumps(record)
    assert "secret-session" not in json.dumps(record)
    assert "Authorization" not in json.dumps(record)


@pytest.mark.anyio
async def test_exceptions_propagate_without_logging_a_record(
    caplog: pytest.LogCaptureFixture,
) -> None:
    app = RequestLoggingMiddleware(RecordingApp(exc=RuntimeError("boom")))
    with caplog.at_level(logging.INFO, logger="safaios.request"):
        with pytest.raises(RuntimeError, match="boom"):
            await invoke(app, make_scope(method="GET", path="/health"))
    assert structured_records(caplog) == []


@pytest.mark.anyio
@pytest.mark.parametrize(
    "raw_request_id",
    [
        b"\xff\xfe",
        b"bad\xffid",
        b"req-123\r\nX-Injected: yes",
        b"line\nbreak",
        b"a" * 129,
    ],
    ids=["invalid-utf8", "invalid-utf8-suffix", "crlf", "newline", "oversized"],
)
async def test_invalid_request_ids_fall_back_to_generated_uuid(
    caplog: pytest.LogCaptureFixture, raw_request_id: bytes
) -> None:
    app = RequestLoggingMiddleware(RecordingApp(status_code=200))
    with caplog.at_level(logging.INFO, logger="safaios.request"):
        sent = await invoke(app, make_raw_scope(raw_request_id))
    header_bytes = response_header(sent, b"x-request-id")
    x_headers = [
        value for key, value in sent[0]["headers"] if key.lower() == b"x-request-id"
    ]
    assert x_headers == [header_bytes]
    generated = header_bytes.decode()
    assert_generated_uuid(generated)
    assert raw_request_id not in header_bytes
    records = structured_records(caplog)
    assert len(records) == 1
    assert records[0]["request_id"] == generated


@pytest.mark.anyio
async def test_non_http_scopes_pass_through_unchanged() -> None:
    inner = RecordingApp()
    app = RequestLoggingMiddleware(inner)
    scope = {"type": "lifespan"}
    sent = await invoke(app, scope)
    assert sent == []
    assert inner.seen_scopes == [scope]
