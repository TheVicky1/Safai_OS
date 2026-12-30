"""Request correlation and privacy-safe structured request logging."""

import json
import logging
import re
import time
from datetime import datetime
from uuid import uuid4

from starlette.types import ASGIApp, Message, Receive, Scope, Send


LOGGER = logging.getLogger("safaios.request")
REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")


def _request_id_from_headers(headers: dict[bytes, bytes]) -> str:
    try:
        candidate = headers.get(b"x-request-id", b"").decode("ascii")
    except UnicodeDecodeError:
        return str(uuid4())
    if REQUEST_ID_PATTERN.fullmatch(candidate):
        return candidate
    return str(uuid4())


class RequestLoggingMiddleware:
    """Attach request IDs and log only non-sensitive request metadata."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = {key.lower(): value for key, value in scope["headers"]}
        request_id = _request_id_from_headers(headers)
        started, status_code = time.perf_counter(), 500

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
                message.setdefault("headers", []).append((b"x-request-id", request_id.encode()))
            await send(message)

        await self.app(scope, receive, send_with_request_id)
        LOGGER.info(json.dumps({"timestamp_ist": datetime.now().astimezone().isoformat(), "request_id": request_id, "method": scope["method"], "path": scope["path"], "status_code": status_code, "duration_ms": round((time.perf_counter() - started) * 1000, 3)}, separators=(",", ":")))
