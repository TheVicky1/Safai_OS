"""API and domain models with strict, finite numeric validation."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field

Role = Literal["CITIZEN", "DRIVER", "VIEWER", "ADMIN", "SUPERADMIN"]
LifecycleStatus = Literal[
    "DRAFT",
    "SUBMITTED",
    "ADMIN_REVIEW",
    "ASSIGNED",
    "CLEANUP_IN_PROGRESS",
    "AWAITING_CITIZEN_VERIFICATION",
    "AWAITING_ADMIN_REVIEW",
    "RESOLUTION_REQUIRED",
    "CLOSED",
]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Actor(StrictModel):
    actor_id: UUID
    roles: set[Role] = Field(default_factory=set)
    permissions: set[str] = Field(default_factory=set)
    display_name: str | None = Field(default=None, max_length=200)

    @property
    def user_id(self) -> UUID:
        return self.actor_id

    @property
    def primary_role(self) -> str | None:
        priority = ("SUPERADMIN", "ADMIN", "VIEWER", "DRIVER", "CITIZEN")
        return next((role for role in priority if role in self.roles), None)

    @property
    def is_admin(self) -> bool:
        return bool(self.roles & {"ADMIN", "SUPERADMIN"})

    @property
    def is_viewer_only(self) -> bool:
        return "VIEWER" in self.roles and not self.is_admin


class DraftCreate(StrictModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=5000)
    latitude: float | None = Field(default=None, ge=-90, le=90, allow_inf_nan=False)
    longitude: float | None = Field(default=None, ge=-180, le=180, allow_inf_nan=False)


class AssignmentCreate(StrictModel):
    driver_id: UUID


class EvidenceCreate(StrictModel):
    statement: str | None = Field(default=None, max_length=5000)
    media_ids: list[UUID] = Field(default_factory=list, max_length=10)


class VerificationCreate(StrictModel):
    decision: Literal["APPROVED", "DENIED"]
    reason: str | None = Field(default=None, max_length=5000)


class AdminVerificationCreate(VerificationCreate):
    pass


class SignedUploadRequest(StrictModel):
    incident_id: UUID
    media_kind: Literal["REPORT", "CLEANUP"]
    filename: str = Field(min_length=1, max_length=180, pattern=r"^[A-Za-z0-9._-]+$")


class SignedUrlRequest(StrictModel):
    incident_id: UUID
    bucket: Literal["incident-media", "cleanup-evidence"]
    object_path: str = Field(min_length=1, max_length=1024)


class DetectionBox(StrictModel):
    xmin: float = Field(ge=0.0, le=1.0, allow_inf_nan=False)
    ymin: float = Field(ge=0.0, le=1.0, allow_inf_nan=False)
    xmax: float = Field(ge=0.0, le=1.0, allow_inf_nan=False)
    ymax: float = Field(ge=0.0, le=1.0, allow_inf_nan=False)


class DetectionItem(StrictModel):
    class_id: int = Field(ge=0, le=4)
    class_name: str
    confidence: float = Field(ge=0.0, le=1.0, allow_inf_nan=False)
    box: DetectionBox


class DetectionResponse(StrictModel):
    status: Literal["success"] = "success"
    num_detections: int = Field(ge=0)
    inference_time_ms: float = Field(ge=0.0, allow_inf_nan=False)
    detections: list[DetectionItem] = Field(default_factory=list)


class IncidentRecord(StrictModel):
    id: UUID = Field(default_factory=uuid4)
    reporter_id: UUID
    title: str
    description: str
    latitude: float | None = Field(default=None, allow_inf_nan=False)
    longitude: float | None = Field(default=None, allow_inf_nan=False)
    lifecycle_status: LifecycleStatus = "DRAFT"
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    submitted_at: datetime | None = None
    citizen_verification_due_at: datetime | None = None
    closed_at: datetime | None = None
    analysis: DetectionResponse | None = None


class AssignmentRecord(StrictModel):
    id: UUID = Field(default_factory=uuid4)
    incident_id: UUID
    driver_id: UUID
    status: Literal[
        "ASSIGNED", "ACCEPTED", "EN_ROUTE", "IN_PROGRESS", "COMPLETED", "CANCELLED"
    ] = "ASSIGNED"
    assigned_by: UUID
    created_at: datetime = Field(default_factory=datetime.utcnow)
    completed_at: datetime | None = None


class EvidenceRecord(StrictModel):
    id: UUID = Field(default_factory=uuid4)
    incident_id: UUID
    assignment_id: UUID
    submitted_by: UUID
    statement: str | None = None
    media_ids: list[UUID] = Field(default_factory=list)
    status: Literal["SUBMITTED", "ACCEPTED", "REJECTED"] = "SUBMITTED"
    created_at: datetime = Field(default_factory=datetime.utcnow)


class VerificationRecord(StrictModel):
    id: UUID = Field(default_factory=uuid4)
    incident_id: UUID
    cleanup_evidence_id: UUID
    status: Literal["PENDING", "APPROVED", "DENIED", "EXPIRED"]
    actor_kind: Literal["CITIZEN", "ADMIN", "SYSTEM"]
    decided_by: UUID | None = None
    reason: str | None = None
    decided_at: datetime | None = None


class AuditRecord(StrictModel):
    id: UUID = Field(default_factory=uuid4)
    actor_id: UUID | None
    actor_role: Role | None = None
    action: str
    entity_type: str
    entity_id: UUID | None = None
    request_id: str | None = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    details: dict[str, Any] = Field(default_factory=dict)


class TimelineEvent(StrictModel):
    id: UUID = Field(default_factory=uuid4)
    incident_id: UUID
    action: str
    actor_id: UUID | None = None
    actor_role: Role | None = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    details: dict[str, Any] = Field(default_factory=dict)


class DuplicateAssessmentRecord(StrictModel):
    id: UUID = Field(default_factory=uuid4)
    incident_id: UUID
    candidate_incident_id: UUID
    status: Literal["NOT_RUN", "POTENTIAL_MATCH", "CLEARED", "CONFIRMED_DUPLICATE"]
    assessment_version: str = "geo-v1"
    assessment_evidence: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=datetime.utcnow)


class OperationalMetricsSummary(StrictModel):
    total_incidents: int = Field(default=0, ge=0)
    draft: int = Field(default=0, ge=0)
    submitted: int = Field(default=0, ge=0)
    admin_review: int = Field(default=0, ge=0)
    assigned: int = Field(default=0, ge=0)
    cleanup_in_progress: int = Field(default=0, ge=0)
    awaiting_citizen_verification: int = Field(default=0, ge=0)
    awaiting_admin_review: int = Field(default=0, ge=0)
    resolution_required: int = Field(default=0, ge=0)
    closed: int = Field(default=0, ge=0)


NotificationStatus = Literal["PENDING", "SENT", "FAILED", "READ"]


class NotificationRecord(StrictModel):
    id: UUID = Field(default_factory=uuid4)
    recipient_id: UUID
    incident_id: UUID | None = None
    event_type: str = Field(min_length=3, max_length=100)
    payload: dict[str, Any] = Field(default_factory=dict)
    status: NotificationStatus = "PENDING"
    read_at: datetime | None = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    sent_at: datetime | None = None
