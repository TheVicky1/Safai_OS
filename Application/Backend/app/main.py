"""FastAPI entry point for trusted SafaiOS backend commands."""

import asyncio
import logging
from datetime import datetime, timezone
import time
from contextlib import asynccontextmanager
from typing import Annotated
from uuid import UUID

import anyio
from fastapi import (
    Depends,
    FastAPI,
    File,
    Form,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from src.schemas.health import ComponentStatus, HealthResponse, ReadinessResponse

from .auth import (
    AuthGateway,
    SupabaseAuthGateway,
    current_actor,
    require_admin,
    require_mutation_actor,
)
from .commands import CommandService
from .config import Settings, validate_startup_config
from .inference_adapter import CheckpointVerificationError, E002InferenceAdapter
from .logging_middleware import RequestLoggingMiddleware
from .media import MediaGateway, SupabaseMediaGateway, sanitize_image_bytes
from .models import (
    Actor,
    AdminVerificationCreate,
    AssignmentCreate,
    DraftCreate,
    DuplicateAssessmentRecord,
    EvidenceCreate,
    EvidenceRecord,
    LifecycleStatus,
    NotificationRecord,
    OperationalMetricsSummary,
    SignedUploadRequest,
    SignedUrlRequest,
    TimelineEvent,
    VerificationCreate,
)
from .repository import (
    Repository,
    SupabaseRepository,
    UnavailableRepository,
)
from .rate_limit import RateLimiter
from .workers.verification_expiry import VerificationExpiryWorker

logger = logging.getLogger(__name__)

SECURITY_HEADERS: tuple[tuple[str, str], ...] = (
    ("X-Content-Type-Options", "nosniff"),
    ("X-Frame-Options", "DENY"),
    ("Referrer-Policy", "no-referrer"),
)


BODY_READ_TIMEOUT_SECONDS = 60


class RequestBodyLimitMiddleware:
    """Check the actual body before any endpoint can perform side effects."""

    def __init__(self, app: ASGIApp, limit: int) -> None:
        self.app = app
        self.limit = limit

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def reject(
            code: int = 413, detail: str = "Request body too large"
        ) -> None:
            response = JSONResponse(
                status_code=code,
                content={
                    "detail": detail,
                    "error": {"code": str(code), "message": detail},
                },
            )
            await response(scope, receive, send)

        for name, value in scope["headers"]:
            if name.lower() == b"content-length" and value.isdigit():
                digits = value.lstrip(b"0") or b"0"
                if len(digits) > len(str(self.limit)) or int(digits) > self.limit:
                    await reject()
                    return

        # Bound the buffer even for streamed or understated Content-Length.
        body: bytearray | None = bytearray()
        oversized = False
        with anyio.move_on_after(BODY_READ_TIMEOUT_SECONDS) as deadline:
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                chunk = message.get("body", b"")
                oversized = len(body) + len(chunk) > self.limit
                if oversized:
                    break
                body.extend(chunk)
                if not message.get("more_body", False):
                    break
        if deadline.cancel_called:
            await reject(408, "Request body read timed out")
            return
        if oversized:
            await reject()
            return

        async def replay() -> Message:
            nonlocal body
            if body is None:
                return await receive()
            data = bytes(body)
            body = None
            return {"type": "http.request", "body": data, "more_body": False}

        await self.app(scope, replay, send)


class SecurityHeadersMiddleware:
    """Attach standard defensive HTTP security headers to all responses."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_security_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in SECURITY_HEADERS:
                    headers.setdefault(name, value)
            await send(message)

        await self.app(scope, receive, send_with_security_headers)


def create_app(
    settings: Settings | None = None,
    repository: Repository | None = None,
    auth_gateway: AuthGateway | None = None,
    inference_adapter: E002InferenceAdapter | None = None,
    media_gateway: MediaGateway | None = None,
) -> FastAPI:
    """Create an injectable app for production wiring and offline integration tests."""
    runtime = validate_startup_config(settings)
    started = time.monotonic()
    if repository is not None:
        store = repository
    elif runtime.supabase_url and runtime.supabase_service_role_key.get_secret_value():
        store = SupabaseRepository(runtime)
    else:
        store = UnavailableRepository()
    auth = auth_gateway or SupabaseAuthGateway(runtime)
    inference = inference_adapter or E002InferenceAdapter(runtime)
    media = media_gateway or SupabaseMediaGateway(runtime)
    commands = CommandService(store, runtime)
    expiry_worker = VerificationExpiryWorker(store)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if app.state.inference is inference:
            try:
                inference.verify_checkpoint()
            except (OSError, CheckpointVerificationError):
                logger.warning("E002 checkpoint verification failed at startup")
        worker_task: asyncio.Task[None] | None = None
        if runtime.verification_expiry_worker_enabled:
            worker_task = asyncio.create_task(
                _run_expiry_worker(
                    expiry_worker, runtime.verification_expiry_interval_seconds
                )
            )
        yield
        if worker_task is not None:
            worker_task.cancel()
            try:
                await worker_task
            except asyncio.CancelledError:
                pass
        close = getattr(auth, "close", None)
        if close is not None:
            await close()

    app = FastAPI(
        title="SafaiOS Backend", version=runtime.app_version, lifespan=lifespan
    )
    app.state.settings = runtime
    app.state.repository = store
    app.state.auth_gateway = auth
    app.state.inference = inference
    app.state.media_gateway = media
    app.state.commands = commands
    app.state.expiry_worker = expiry_worker
    app.state.started = started
    app.add_middleware(RequestBodyLimitMiddleware, limit=runtime.max_request_body_bytes)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=runtime.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
    )
    app.add_middleware(
        RateLimiter,
        read_limit=runtime.rate_limit_read_requests,
        mutation_limit=runtime.rate_limit_mutation_requests,
        analysis_limit=runtime.rate_limit_analysis_requests,
        window_seconds=runtime.rate_limit_window_seconds,
    )
    app.add_middleware(RequestLoggingMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, exc: HTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "detail": str(exc.detail),
                "error": {"code": str(exc.status_code), "message": str(exc.detail)},
            },
        )

    @app.exception_handler(Exception)
    async def unexpected_error(_: Request, __: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=500,
            content={
                "detail": "internal server error",
                "error": {"code": "internal_error", "message": "internal server error"},
            },
            headers=dict(SECURITY_HEADERS),
        )

    def service(request: Request) -> CommandService:
        return request.app.state.commands

    def storage(request: Request) -> MediaGateway:
        return request.app.state.media_gateway

    @app.get("/health", response_model=HealthResponse)
    async def health(request: Request) -> HealthResponse:
        configured = bool(request.app.state.settings.supabase_url)
        return HealthResponse(
            status="healthy" if configured else "degraded",
            version=request.app.state.settings.app_version,
            uptime_seconds=time.monotonic() - request.app.state.started,
            timestamp=datetime.now(timezone.utc),
            model_loaded=request.app.state.inference.loaded,
            database=ComponentStatus(
                status="healthy" if configured else "degraded",
                latency_ms=0.0,
                message="configured" if configured else "not configured",
            ),
        )

    @app.get(
        "/health/ready",
        response_model=ReadinessResponse,
        responses={
            503: {"model": ReadinessResponse, "description": "Service not ready"}
        },
    )
    async def health_ready(request: Request, response: Response) -> ReadinessResponse:
        inference_ready = request.app.state.inference.is_ready
        settings = request.app.state.settings
        storage_configured = bool(
            settings.supabase_url
            and settings.supabase_service_role_key.get_secret_value().strip()
        )

        is_ready = inference_ready and storage_configured
        if not is_ready:
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

        return ReadinessResponse(
            status="ready" if is_ready else "degraded",
            inference_ready=inference_ready,
            storage_configured=storage_configured,
        )

    @app.get("/auth/me")
    async def auth_me(actor: Annotated[Actor, Depends(current_actor)]):
        return {
            "user_id": str(actor.user_id),
            "role": actor.primary_role,
            "display_name": actor.display_name,
        }

    @app.post("/incidents/drafts")
    async def create_draft(
        payload: DraftCreate,
        actor: Annotated[Actor, Depends(require_mutation_actor)],
        command: Annotated[CommandService, Depends(service)],
        idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    ):
        return command.create_draft(actor, **payload.model_dump(), key=idempotency_key)

    @app.post("/incidents/drafts/analyze")
    @app.post("/incidents/drafts/{incident_id}/analyze", include_in_schema=False)
    async def analyze_draft(
        incident_id: UUID | None = None,
        actor: Annotated[Actor, Depends(require_mutation_actor)] = None,
        command: Annotated[CommandService, Depends(service)] = None,
        file: UploadFile = File(...),
        form_incident_id: Annotated[UUID | None, Form(alias="incident_id")] = None,
        idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    ):
        target_incident_id = incident_id or form_incident_id
        if target_incident_id is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="incident_id is required",
            )
        if file.content_type not in {"image/jpeg", "image/png", "image/webp"}:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail="only JPEG, PNG, and WebP images are accepted",
            )
        clean_bytes, _, _ = sanitize_image_bytes(await file.read())
        analysis = await app.state.inference.analyze_bytes(clean_bytes)
        return command.attach_analysis(
            actor, target_incident_id, analysis, idempotency_key
        )

    @app.post("/incidents/{incident_id}/submit")
    async def submit_incident(
        incident_id: UUID,
        actor: Annotated[Actor, Depends(require_mutation_actor)],
        command: Annotated[CommandService, Depends(service)],
        idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    ):
        return command.submit(actor, incident_id, idempotency_key)

    @app.get("/incidents")
    async def list_incidents(
        actor: Annotated[Actor, Depends(current_actor)],
        command: Annotated[CommandService, Depends(service)],
        lifecycle_status: LifecycleStatus | None = None,
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
    ):
        return command.visible_incidents(
            actor,
            lifecycle_status=lifecycle_status,
            limit=limit,
            offset=offset,
        )

    @app.get("/incidents/{incident_id}")
    async def get_incident(
        incident_id: UUID,
        actor: Annotated[Actor, Depends(current_actor)],
        command: Annotated[CommandService, Depends(service)],
    ):
        incident = next(
            (
                item
                for item in command.visible_incidents(actor)
                if item.id == incident_id
            ),
            None,
        )
        if incident is None:
            raise HTTPException(status_code=404, detail="incident not found")

        return incident

    @app.get(
        "/incidents/{incident_id}/duplicates",
        response_model=list[DuplicateAssessmentRecord],
    )
    def incident_duplicates(
        incident_id: UUID,
        actor: Annotated[Actor, Depends(current_actor)],
        command: Annotated[CommandService, Depends(service)],
    ):
        return command.get_incident_duplicates(actor, incident_id)

    @app.get("/incidents/{incident_id}/timeline", response_model=list[TimelineEvent])
    async def incident_timeline(
        incident_id: UUID,
        actor: Annotated[Actor, Depends(current_actor)],
        command: Annotated[CommandService, Depends(service)],
    ):
        return command.get_incident_timeline(actor, incident_id)

    @app.post("/incidents/{incident_id}/assign")
    async def assign(
        incident_id: UUID,
        payload: AssignmentCreate,
        actor: Annotated[Actor, Depends(require_admin)],
        command: Annotated[CommandService, Depends(service)],
        idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    ):
        return command.assign(actor, incident_id, payload.driver_id, idempotency_key)

    @app.post("/incidents/{incident_id}/assignment/accept")
    async def accept_assignment(
        incident_id: UUID,
        actor: Annotated[Actor, Depends(require_mutation_actor)],
        command: Annotated[CommandService, Depends(service)],
        idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    ):
        return command.accept_assignment(actor, incident_id, idempotency_key)

    @app.post("/incidents/{incident_id}/assignment/start")
    async def start_assignment(
        incident_id: UUID,
        actor: Annotated[Actor, Depends(require_mutation_actor)],
        command: Annotated[CommandService, Depends(service)],
        idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    ):
        return command.start_assignment(actor, incident_id, idempotency_key)

    @app.get("/incidents/{incident_id}/evidence", response_model=list[EvidenceRecord])
    async def incident_evidence(
        incident_id: UUID,
        actor: Annotated[Actor, Depends(current_actor)],
        command: Annotated[CommandService, Depends(service)],
    ):
        return command.get_incident_evidence(actor, incident_id)

    @app.post("/incidents/{incident_id}/evidence")
    async def evidence(
        incident_id: UUID,
        payload: EvidenceCreate,
        actor: Annotated[Actor, Depends(require_mutation_actor)],
        command: Annotated[CommandService, Depends(service)],
        idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    ):
        return command.submit_evidence(
            actor, incident_id, payload.statement, payload.media_ids, idempotency_key
        )

    @app.post("/incidents/{incident_id}/verify")
    async def verify(
        incident_id: UUID,
        payload: VerificationCreate,
        actor: Annotated[Actor, Depends(require_mutation_actor)],
        command: Annotated[CommandService, Depends(service)],
        idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    ):
        return command.verify(
            actor,
            incident_id,
            payload.decision == "APPROVED",
            payload.reason,
            idempotency_key,
        )

    @app.post("/incidents/{incident_id}/admin-verify")
    async def admin_verify(
        incident_id: UUID,
        payload: AdminVerificationCreate,
        actor: Annotated[Actor, Depends(require_admin)],
        command: Annotated[CommandService, Depends(service)],
        idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    ):
        return command.admin_verify(
            actor,
            incident_id,
            payload.decision == "APPROVED",
            payload.reason,
            idempotency_key,
        )

    @app.get("/ledger/me")
    async def ledger(
        actor: Annotated[Actor, Depends(current_actor)],
        command: Annotated[CommandService, Depends(service)],
    ):
        return {"transactions": command.ledger(actor)}

    @app.get("/notifications/me", response_model=list[NotificationRecord])
    async def list_my_notifications(
        actor: Annotated[Actor, Depends(current_actor)],
        command: Annotated[CommandService, Depends(service)],
    ) -> list[NotificationRecord]:
        return command.list_notifications(actor)

    @app.post(
        "/notifications/{notification_id}/read", response_model=NotificationRecord
    )
    async def mark_my_notification_read(
        notification_id: UUID,
        actor: Annotated[Actor, Depends(require_mutation_actor)],
        command: Annotated[CommandService, Depends(service)],
    ) -> NotificationRecord:
        return command.mark_notification_read(actor, notification_id)

    @app.get("/audit-logs")
    async def audit_logs(
        actor: Annotated[Actor, Depends(current_actor)],
        command: Annotated[CommandService, Depends(service)],
    ):
        return command.audits(actor)

    @app.get("/metrics/summary", response_model=OperationalMetricsSummary)
    async def metrics_summary(
        actor: Annotated[Actor, Depends(current_actor)],
        command: Annotated[CommandService, Depends(service)],
    ) -> OperationalMetricsSummary:
        return command.get_operational_summary(actor)

    @app.post("/media/signed-upload")
    async def signed_upload(
        payload: SignedUploadRequest,
        actor: Annotated[Actor, Depends(require_mutation_actor)],
        command: Annotated[CommandService, Depends(service)],
        gateway: Annotated[MediaGateway, Depends(storage)],
    ):
        incident = next(
            (
                item
                for item in command.visible_incidents(actor)
                if item.id == payload.incident_id
            ),
            None,
        )
        if incident is None:
            raise HTTPException(status_code=404, detail="incident not found")
        if payload.media_kind == "REPORT" and incident.reporter_id != actor.actor_id:
            raise HTTPException(
                status_code=403, detail="only the reporter can upload report media"
            )
        if payload.media_kind == "CLEANUP" and not any(
            item.driver_id == actor.actor_id
            for item in command.repository.list_assignments(payload.incident_id)
        ):
            raise HTTPException(
                status_code=403,
                detail="only an assigned driver can upload cleanup media",
            )
        return await gateway.signed_upload(
            actor, payload.incident_id, payload.media_kind, payload.filename
        )

    @app.get("/media/signed-url")
    async def signed_url(
        payload: Annotated[SignedUrlRequest, Depends()],
        actor: Annotated[Actor, Depends(current_actor)],
        command: Annotated[CommandService, Depends(service)],
        gateway: Annotated[MediaGateway, Depends(storage)],
    ):
        if not any(
            item.id == payload.incident_id for item in command.visible_incidents(actor)
        ):
            raise HTTPException(status_code=404, detail="incident not found")
        return await gateway.signed_url(
            actor, payload.incident_id, payload.bucket, payload.object_path
        )

    return app


async def _run_expiry_worker(
    worker: VerificationExpiryWorker, interval_seconds: float
) -> None:
    """Run the expiry worker periodically when explicitly enabled."""
    while True:
        worker.run_once()
        await asyncio.sleep(interval_seconds)


app = create_app()
