"""Repository interfaces and a deterministic in-memory implementation for tests."""

from collections import Counter, defaultdict
from datetime import datetime
from typing import Protocol
from uuid import UUID, uuid4

import httpx
from fastapi import HTTPException, status

from .config import Settings
from .models import (
    AssignmentRecord,
    AuditRecord,
    DetectionResponse,
    DuplicateAssessmentRecord,
    EvidenceRecord,
    IncidentRecord,
    NotificationRecord,
    VerificationRecord,
)


class DatabaseOperationError(HTTPException):
    """Internal database failure retaining only a safe HTTP status for handling."""


class Repository(Protocol):
    """Persistence contract used by trusted command handlers."""

    def get_incident(self, incident_id: UUID) -> IncidentRecord | None: ...
    def save_incident(self, incident: IncidentRecord) -> None: ...
    def save_analysis(self, incident_id: UUID, analysis: DetectionResponse) -> None: ...
    def list_incidents(self) -> list[IncidentRecord]: ...
    def count_incidents_by_status(self) -> dict[str, int]: ...
    def save_duplicate_assessment(
        self, assessment: DuplicateAssessmentRecord
    ) -> None: ...
    def list_duplicate_assessments(
        self, incident_id: UUID | None = None
    ) -> list[DuplicateAssessmentRecord]: ...
    def get_active_assignment(self, incident_id: UUID) -> AssignmentRecord | None: ...
    def save_assignment(self, assignment: AssignmentRecord) -> None: ...

    def list_assignments(
        self, incident_id: UUID | None = None
    ) -> list[AssignmentRecord]: ...
    def save_evidence(self, evidence: EvidenceRecord) -> None: ...
    def latest_evidence(self, incident_id: UUID) -> EvidenceRecord | None: ...
    def list_evidence(
        self, incident_id: UUID | None = None
    ) -> list[EvidenceRecord]: ...
    def save_verification(self, verification: VerificationRecord) -> None: ...
    def add_audit(self, record: AuditRecord) -> None: ...
    def list_audits(self, entity_ids: set[UUID] | None = None) -> list[AuditRecord]: ...
    def credit_reward(self, owner_id: UUID, incident_id: UUID, amount: int) -> bool: ...
    def ledger_for(self, owner_id: UUID) -> list[dict[str, object]]: ...

    def save_idempotent(
        self, actor_id: UUID, action: str, key: str | None, value: object
    ) -> object | None: ...

    def list_notifications(self, user_id: UUID) -> list[NotificationRecord]: ...

    def mark_notification_read(
        self, user_id: UUID, notification_id: UUID
    ) -> NotificationRecord | None: ...


class InMemoryRepository:
    """Offline repository used only by tests and local development scaffolding."""

    def __init__(self) -> None:
        self.incidents: dict[UUID, IncidentRecord] = {}
        self.assignments: dict[UUID, AssignmentRecord] = {}
        self.evidence: dict[UUID, EvidenceRecord] = {}
        self.verifications: list[VerificationRecord] = []
        self.audits: list[AuditRecord] = []
        self.duplicate_assessments: list[DuplicateAssessmentRecord] = []
        self.ledger: dict[UUID, list[dict[str, object]]] = defaultdict(list)
        self.rewarded_incidents: set[UUID] = set()
        self.idempotency: dict[tuple[UUID, str, str], object] = {}
        self.notifications: dict[UUID, NotificationRecord] = {}

    def get_incident(self, incident_id: UUID) -> IncidentRecord | None:
        return self.incidents.get(incident_id)

    def save_incident(self, incident: IncidentRecord) -> None:
        incident.updated_at = datetime.utcnow()
        self.incidents[incident.id] = incident

    def save_analysis(self, incident_id: UUID, analysis: DetectionResponse) -> None:
        incident = self.get_incident(incident_id)
        if incident is None:
            raise KeyError("incident not found")
        incident.analysis = analysis
        incident.updated_at = datetime.utcnow()

    def list_incidents(self) -> list[IncidentRecord]:
        return sorted(
            self.incidents.values(), key=lambda item: item.created_at, reverse=True
        )

    def count_incidents_by_status(self) -> dict[str, int]:
        return dict(
            Counter(incident.lifecycle_status for incident in self.incidents.values())
        )

    def save_duplicate_assessment(self, assessment: DuplicateAssessmentRecord) -> None:
        self.duplicate_assessments.append(assessment)

    def list_duplicate_assessments(
        self, incident_id: UUID | None = None
    ) -> list[DuplicateAssessmentRecord]:
        if incident_id is None:
            return list(self.duplicate_assessments)
        return [
            item
            for item in self.duplicate_assessments
            if item.incident_id == incident_id
        ]

    def get_active_assignment(self, incident_id: UUID) -> AssignmentRecord | None:
        active = {"ASSIGNED", "ACCEPTED", "EN_ROUTE", "IN_PROGRESS"}
        return next(
            (
                item
                for item in self.assignments.values()
                if item.incident_id == incident_id and item.status in active
            ),
            None,
        )

    def save_assignment(self, assignment: AssignmentRecord) -> None:
        current = self.get_active_assignment(assignment.incident_id)
        if current is not None and current.id != assignment.id:
            raise ValueError("incident already has an active assignment")
        self.assignments[assignment.id] = assignment

    def list_assignments(
        self, incident_id: UUID | None = None
    ) -> list[AssignmentRecord]:
        values = self.assignments.values()
        if incident_id is not None:
            values = (item for item in values if item.incident_id == incident_id)
        return sorted(values, key=lambda item: item.created_at, reverse=True)

    def save_evidence(self, evidence: EvidenceRecord) -> None:
        self.evidence[evidence.id] = evidence

    def latest_evidence(self, incident_id: UUID) -> EvidenceRecord | None:
        candidates = [
            item for item in self.evidence.values() if item.incident_id == incident_id
        ]
        return max(candidates, key=lambda item: item.created_at) if candidates else None

    def list_evidence(self, incident_id: UUID | None = None) -> list[EvidenceRecord]:
        values = self.evidence.values()
        if incident_id is not None:
            values = (item for item in values if item.incident_id == incident_id)
        return sorted(values, key=lambda item: item.created_at, reverse=True)

    def save_verification(self, verification: VerificationRecord) -> None:
        self.verifications.append(verification)

    def add_audit(self, record: AuditRecord) -> None:
        self.audits.append(record)

    def list_audits(self, entity_ids: set[UUID] | None = None) -> list[AuditRecord]:
        records = reversed(self.audits)
        if entity_ids is not None:
            records = (item for item in records if item.entity_id in entity_ids)
        return list(records)

    def credit_reward(self, owner_id: UUID, incident_id: UUID, amount: int) -> bool:
        if incident_id in self.rewarded_incidents:
            return False
        self.rewarded_incidents.add(incident_id)
        self.ledger[owner_id].append(
            {
                "id": str(uuid4()),
                "incident_id": str(incident_id),
                "transaction_type": "REWARD_CREDIT",
                "status": "POSTED",
                "amount": amount,
                "created_at": datetime.utcnow().isoformat(),
            }
        )
        return True

    def ledger_for(self, owner_id: UUID) -> list[dict[str, object]]:
        return list(self.ledger[owner_id])

    def save_idempotent(
        self, actor_id: UUID, action: str, key: str | None, value: object
    ) -> object | None:
        if not key:
            return None
        token = (actor_id, action, key)
        previous = self.idempotency.get(token)
        if previous is not None:
            return previous
        self.idempotency[token] = value
        return None

    def save_notification(self, notification: NotificationRecord) -> None:
        self.notifications[notification.id] = notification

    def list_notifications(self, user_id: UUID) -> list[NotificationRecord]:
        return sorted(
            (n for n in self.notifications.values() if n.recipient_id == user_id),
            key=lambda item: item.created_at,
            reverse=True,
        )

    def mark_notification_read(
        self, user_id: UUID, notification_id: UUID
    ) -> NotificationRecord | None:
        record = self.notifications.get(notification_id)
        if record is None or record.recipient_id != user_id:
            return None
        if record.read_at is None:
            record.read_at = datetime.utcnow()
            record.status = "READ"
        return record


class UnavailableRepository:
    """Fail closed when a production datastore has not been configured."""

    @staticmethod
    def _unavailable() -> None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="database is not configured",
        )

    def __getattr__(self, _: str):
        return self._unavailable


class SupabaseRepository:
    """Minimal server-only PostgREST repository using the service credential."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        key = settings.supabase_service_role_key.get_secret_value()
        if not settings.supabase_url or not key:
            raise ValueError("Supabase server credentials are required")
        self.base = f"{settings.supabase_url.rstrip('/')}/rest/v1"
        self.headers = {
            "apikey": key,
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "Prefer": "resolution=merge-duplicates,return=representation",
        }
        self.client = httpx.Client(timeout=10.0)

    def _request(
        self,
        method: str,
        table: str,
        *,
        params: dict[str, str] | None = None,
        json: object | None = None,
    ) -> list[dict[str, object]]:
        response = self.client.request(
            method,
            f"{self.base}/{table}",
            params=params,
            json=json,
            headers=self.headers,
        )
        if response.status_code >= 400:
            error = DatabaseOperationError(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="database operation failed",
            )
            error.db_status_code = response.status_code
            raise error
        return response.json() if response.content else []

    @staticmethod
    def _incident(row: dict[str, object]) -> IncidentRecord:
        return IncidentRecord(
            id=UUID(str(row["id"])),
            reporter_id=UUID(str(row["reporter_id"])),
            title=str(row["title"]),
            description=str(row["description"]),
            latitude=row.get("latitude"),
            longitude=row.get("longitude"),
            lifecycle_status=str(row["lifecycle_status"]),
            created_at=datetime.fromisoformat(str(row["created_at"])),
            updated_at=datetime.fromisoformat(str(row["updated_at"])),
            submitted_at=(
                datetime.fromisoformat(str(row["submitted_at"]))
                if row.get("submitted_at")
                else None
            ),
            citizen_verification_due_at=(
                datetime.fromisoformat(str(row["citizen_verification_due_at"]))
                if row.get("citizen_verification_due_at")
                else None
            ),
            closed_at=(
                datetime.fromisoformat(str(row["closed_at"]))
                if row.get("closed_at")
                else None
            ),
        )

    def get_incident(self, incident_id: UUID) -> IncidentRecord | None:
        rows = self._request(
            "GET", "incidents", params={"id": f"eq.{incident_id}", "select": "*"}
        )
        return self._incident(rows[0]) if rows else None

    def save_incident(self, incident: IncidentRecord) -> None:
        row = {
            "id": str(incident.id),
            "reporter_id": str(incident.reporter_id),
            "title": incident.title,
            "description": incident.description,
            "latitude": incident.latitude,
            "longitude": incident.longitude,
            "lifecycle_status": incident.lifecycle_status,
            "submitted_at": (
                incident.submitted_at.isoformat() if incident.submitted_at else None
            ),
            "citizen_verification_due_at": (
                incident.citizen_verification_due_at.isoformat()
                if incident.citizen_verification_due_at
                else None
            ),
            "closed_at": incident.closed_at.isoformat() if incident.closed_at else None,
        }
        self._request("POST", "incidents", json=row, params={"on_conflict": "id"})

    def save_analysis(self, incident_id: UUID, analysis: DetectionResponse) -> None:
        self._request(
            "POST",
            "ai_analysis_results",
            json={
                "incident_id": str(incident_id),
                "analysis_status": "COMPLETED",
                "checkpoint_sha256": self.settings.e002_expected_sha256,
                "detector_config": {
                    "confidence_threshold": self.settings.e002_confidence,
                    "image_size": self.settings.e002_imgsz,
                    "nms_iou_threshold": self.settings.e002_iou,
                },
                "detections": [
                    item.model_dump(mode="json") for item in analysis.detections
                ],
                "completed_at": datetime.utcnow().isoformat(),
            },
        )

    def _fetch_all(
        self,
        table: str,
        select: str,
        order: str,
        extra_params: dict[str, str] | None = None,
    ) -> list[dict[str, object]]:
        rows: list[dict[str, object]] = []
        offset = 0
        page_size = 1000
        while True:
            params: dict[str, str] = {
                "select": select,
                "order": order,
                "limit": str(page_size),
                "offset": str(offset),
            }
            if extra_params:
                params.update(extra_params)
            page = self._request("GET", table, params=params)
            if not page:
                break
            rows.extend(page)
            offset += len(page)
        return rows

    def list_incidents(self) -> list[IncidentRecord]:
        return [
            self._incident(row)
            for row in self._fetch_all("incidents", "*", "created_at.desc,id.asc")
        ]

    def count_incidents_by_status(self) -> dict[str, int]:
        rows = self._fetch_all("incidents", "lifecycle_status", "id.asc")
        return dict(Counter(str(row["lifecycle_status"]) for row in rows))

    def save_duplicate_assessment(self, assessment: DuplicateAssessmentRecord) -> None:
        self._request(
            "POST",
            "duplicate_assessments",
            json={
                "id": str(assessment.id),
                "incident_id": str(assessment.incident_id),
                "candidate_incident_id": str(assessment.candidate_incident_id),
                "status": assessment.status,
                "assessment_version": assessment.assessment_version,
                "assessment_evidence": assessment.assessment_evidence,
            },
        )

    def list_duplicate_assessments(
        self, incident_id: UUID | None = None
    ) -> list[DuplicateAssessmentRecord]:
        extra_params = {"incident_id": f"eq.{incident_id}"} if incident_id else None
        rows = self._fetch_all(
            "duplicate_assessments",
            "*",
            "created_at.desc,id.asc",
            extra_params=extra_params,
        )
        return [
            DuplicateAssessmentRecord(
                id=UUID(str(row["id"])),
                incident_id=UUID(str(row["incident_id"])),
                candidate_incident_id=UUID(str(row["candidate_incident_id"])),
                status=str(row["status"]),  # type: ignore[arg-type]
                assessment_version=str(row.get("assessment_version") or "geo-v1"),
                assessment_evidence=(
                    dict(row["assessment_evidence"])
                    if isinstance(row.get("assessment_evidence"), dict)
                    else {}
                ),
                created_at=(
                    datetime.fromisoformat(str(row["created_at"]))
                    if row.get("created_at")
                    else datetime.utcnow()
                ),
            )
            for row in rows
        ]

    def get_active_assignment(self, incident_id: UUID) -> AssignmentRecord | None:
        rows = self._request(
            "GET",
            "driver_assignments",
            params={
                "incident_id": f"eq.{incident_id}",
                "status": "in.(ASSIGNED,ACCEPTED,EN_ROUTE,IN_PROGRESS)",
                "select": "*",
            },
        )
        return self._assignment(rows[0]) if rows else None

    @staticmethod
    def _assignment(row: dict[str, object]) -> AssignmentRecord:
        return AssignmentRecord(
            id=UUID(str(row["id"])),
            incident_id=UUID(str(row["incident_id"])),
            driver_id=UUID(str(row["driver_id"])),
            assigned_by=UUID(str(row["assigned_by"])),
            status=str(row["status"]),
            created_at=datetime.fromisoformat(str(row["created_at"])),
            completed_at=(
                datetime.fromisoformat(str(row["completed_at"]))
                if row.get("completed_at")
                else None
            ),
        )

    def save_assignment(self, assignment: AssignmentRecord) -> None:
        self._request(
            "POST",
            "driver_assignments",
            params={"on_conflict": "id"},
            json={
                "id": str(assignment.id),
                "incident_id": str(assignment.incident_id),
                "driver_id": str(assignment.driver_id),
                "assigned_by": str(assignment.assigned_by),
                "status": assignment.status,
                "completed_at": (
                    assignment.completed_at.isoformat()
                    if assignment.completed_at
                    else None
                ),
            },
        )

    def list_assignments(
        self, incident_id: UUID | None = None
    ) -> list[AssignmentRecord]:
        params = {"select": "*"}
        if incident_id:
            params["incident_id"] = f"eq.{incident_id}"
        return [
            self._assignment(row)
            for row in self._request("GET", "driver_assignments", params=params)
        ]

    def save_evidence(self, evidence: EvidenceRecord) -> None:
        self._request(
            "POST",
            "cleanup_evidence",
            params={"on_conflict": "id"},
            json={
                "id": str(evidence.id),
                "incident_id": str(evidence.incident_id),
                "assignment_id": str(evidence.assignment_id),
                "submitted_by": str(evidence.submitted_by),
                "statement": evidence.statement,
                "status": evidence.status,
            },
        )

    def latest_evidence(self, incident_id: UUID) -> EvidenceRecord | None:
        rows = self._request(
            "GET",
            "cleanup_evidence",
            params={
                "incident_id": f"eq.{incident_id}",
                "select": "*",
                "order": "created_at.desc",
                "limit": "1",
            },
        )
        if not rows:
            return None
        row = rows[0]
        return EvidenceRecord(
            id=UUID(str(row["id"])),
            incident_id=UUID(str(row["incident_id"])),
            assignment_id=UUID(str(row["assignment_id"])),
            submitted_by=UUID(str(row["submitted_by"])),
            statement=row.get("statement"),
            status=str(row["status"]),
            created_at=datetime.fromisoformat(str(row["created_at"])),
        )

    def list_evidence(self, incident_id: UUID | None = None) -> list[EvidenceRecord]:
        extra_params = {"incident_id": f"eq.{incident_id}"} if incident_id else None
        rows = self._fetch_all(
            "cleanup_evidence",
            "*",
            "created_at.desc,id.asc",
            extra_params=extra_params,
        )
        return [
            EvidenceRecord(
                id=UUID(str(row["id"])),
                incident_id=UUID(str(row["incident_id"])),
                assignment_id=UUID(str(row["assignment_id"])),
                submitted_by=UUID(str(row["submitted_by"])),
                statement=row.get("statement"),
                status=str(row["status"]),
                created_at=datetime.fromisoformat(str(row["created_at"])),
            )
            for row in rows
        ]

    def save_verification(self, verification: VerificationRecord) -> None:
        self._request(
            "POST",
            "verification_decisions",
            json={
                "id": str(verification.id),
                "incident_id": str(verification.incident_id),
                "cleanup_evidence_id": str(verification.cleanup_evidence_id),
                "status": verification.status,
                "actor_kind": verification.actor_kind,
                "decided_by": (
                    str(verification.decided_by) if verification.decided_by else None
                ),
                "reason": verification.reason,
                "decided_at": (
                    verification.decided_at.isoformat()
                    if verification.decided_at
                    else None
                ),
            },
        )

    def add_audit(self, record: AuditRecord) -> None:
        self._request(
            "POST",
            "audit_logs",
            json={
                "actor_id": str(record.actor_id) if record.actor_id else None,
                "actor_role": record.actor_role,
                "action": record.action,
                "entity_type": record.entity_type,
                "entity_id": str(record.entity_id) if record.entity_id else None,
                "request_id": record.request_id,
            },
        )

    def list_audits(self, entity_ids: set[UUID] | None = None) -> list[AuditRecord]:
        extra_params: dict[str, str] | None = None
        if entity_ids is not None:
            if not entity_ids:
                return []
            joined = ",".join(sorted(str(item) for item in entity_ids))
            extra_params = {"entity_id": f"in.({joined})"}
        rows = self._fetch_all(
            "audit_logs",
            "*",
            "created_at.desc,id.asc",
            extra_params=extra_params,
        )
        return [
            AuditRecord(
                id=UUID(str(row["id"])),
                actor_id=(UUID(str(row["actor_id"])) if row.get("actor_id") else None),
                actor_role=(
                    str(row["actor_role"]) if row.get("actor_role") else None  # type: ignore[arg-type]
                ),
                action=str(row["action"]),
                entity_type=str(row["entity_type"]),
                entity_id=UUID(str(row["entity_id"])) if row.get("entity_id") else None,
                request_id=(
                    str(row["request_id"])
                    if row.get("request_id") is not None
                    else None
                ),
                created_at=datetime.fromisoformat(str(row["created_at"])),
            )
            for row in rows
        ]

    def credit_reward(self, owner_id: UUID, incident_id: UUID, amount: int) -> bool:
        accounts = self._request(
            "GET",
            "safai_coin_accounts",
            params={"owner_id": f"eq.{owner_id}", "select": "id"},
        )
        account_id = str(accounts[0]["id"]) if accounts else str(uuid4())
        if not accounts:
            self._request(
                "POST",
                "safai_coin_accounts",
                json={"id": account_id, "owner_id": str(owner_id)},
            )
        key = f"reward:{incident_id}"
        try:
            self._request(
                "POST",
                "safai_coin_transactions",
                json={
                    "account_id": account_id,
                    "incident_id": str(incident_id),
                    "transaction_type": "REWARD_CREDIT",
                    "amount": amount,
                    "idempotency_key": key,
                },
            )
            return True
        except DatabaseOperationError as exc:
            if getattr(exc, "db_status_code", None) == status.HTTP_409_CONFLICT:
                return False
            raise

    def ledger_for(self, owner_id: UUID) -> list[dict[str, object]]:
        accounts = self._request(
            "GET",
            "safai_coin_accounts",
            params={"owner_id": f"eq.{owner_id}", "select": "id"},
        )
        if not accounts:
            return []
        return self._request(
            "GET",
            "safai_coin_transactions",
            params={
                "account_id": f"eq.{accounts[0]['id']}",
                "select": "*",
                "order": "created_at.desc",
            },
        )

    def save_idempotent(
        self, actor_id: UUID, action: str, key: str | None, value: object
    ) -> object | None:
        # Durable idempotency uses the unique ledger key; other commands are
        # state-idempotent.
        return None

    @staticmethod
    def _to_notification(row: dict[str, object]) -> NotificationRecord:
        payload = row.get("payload")
        return NotificationRecord(
            id=UUID(str(row["id"])),
            recipient_id=UUID(str(row["recipient_id"])),
            incident_id=(
                UUID(str(row["incident_id"]))
                if row.get("incident_id") is not None
                else None
            ),
            event_type=str(row["event_type"]),
            payload=dict(payload) if isinstance(payload, dict) else {},
            status=str(row.get("status", "PENDING")),  # type: ignore[arg-type]
            read_at=(
                datetime.fromisoformat(str(row["read_at"]))
                if row.get("read_at") is not None
                else None
            ),
            created_at=datetime.fromisoformat(str(row["created_at"])),
            sent_at=(
                datetime.fromisoformat(str(row["sent_at"]))
                if row.get("sent_at") is not None
                else None
            ),
        )

    def list_notifications(self, user_id: UUID) -> list[NotificationRecord]:
        rows = self._fetch_all(
            "notifications",
            "*",
            "created_at.desc,id.asc",
            extra_params={"recipient_id": f"eq.{user_id}"},
        )
        return [self._to_notification(row) for row in rows]

    def mark_notification_read(
        self, user_id: UUID, notification_id: UUID
    ) -> NotificationRecord | None:
        now = datetime.utcnow().isoformat()
        rows = self._request(
            "PATCH",
            "notifications",
            params={
                "id": f"eq.{notification_id}",
                "recipient_id": f"eq.{user_id}",
                "read_at": "is.null",
                "select": "*",
            },
            json={"status": "READ", "read_at": now},
        )
        if rows:
            return self._to_notification(rows[0])
        existing = self._request(
            "GET",
            "notifications",
            params={
                "id": f"eq.{notification_id}",
                "recipient_id": f"eq.{user_id}",
                "select": "*",
            },
        )
        if not existing:
            return None
        return self._to_notification(existing[0])
