"""Server-authoritative SafaiOS incident command service."""

from datetime import datetime, timedelta
from uuid import UUID

from fastapi import HTTPException, status

from .config import Settings
from .duplicates import DuplicateAssessmentEngine
from .models import (
    Actor,
    AssignmentRecord,
    AuditRecord,
    DetectionResponse,
    DuplicateAssessmentRecord,
    EvidenceRecord,
    IncidentRecord,
    LifecycleStatus,
    NotificationRecord,
    OperationalMetricsSummary,
    TimelineEvent,
    VerificationRecord,
)
from .repository import Repository


class CommandService:
    """Apply approved lifecycle transitions and record immutable audit events."""

    def __init__(
        self,
        repository: Repository,
        settings: Settings,
        duplicate_engine: DuplicateAssessmentEngine | None = None,
    ) -> None:
        self.repository = repository
        self.settings = settings
        self.duplicate_engine = duplicate_engine or DuplicateAssessmentEngine()

    def create_draft(
        self,
        actor: Actor,
        title: str,
        description: str,
        latitude: float | None,
        longitude: float | None,
        key: str | None,
    ) -> IncidentRecord:
        self._require_role(actor, "CITIZEN")
        incident = IncidentRecord(
            reporter_id=actor.actor_id,
            title=title,
            description=description,
            latitude=latitude,
            longitude=longitude,
        )
        cached = self.repository.save_idempotent(
            actor.actor_id, "draft.create", key, incident
        )
        if cached is not None:
            return cached  # type: ignore[return-value]
        self.repository.save_incident(incident)
        self._audit(actor, "incident.draft_created", "incidents", incident.id, key)
        return incident

    def attach_analysis(
        self,
        actor: Actor,
        incident_id: UUID,
        analysis: DetectionResponse,
        key: str | None,
    ) -> IncidentRecord:
        incident = self._incident(incident_id)
        self._require_reporter(actor, incident)
        self._require_state(incident, "DRAFT")
        cached = self.repository.save_idempotent(
            actor.actor_id, "draft.analyze", key, incident
        )
        if cached is not None:
            return cached  # type: ignore[return-value]
        incident.analysis = analysis
        self.repository.save_incident(incident)
        self.repository.save_analysis(incident.id, analysis)
        self._audit(
            actor, "incident.ai_analysis_attached", "incidents", incident.id, key
        )
        return incident

    def submit(
        self, actor: Actor, incident_id: UUID, key: str | None
    ) -> IncidentRecord:
        incident = self._incident(incident_id)
        self._require_reporter(actor, incident)
        if incident.lifecycle_status == "ADMIN_REVIEW":
            return incident
        self._require_state(incident, "DRAFT")
        cached = self.repository.save_idempotent(
            actor.actor_id, "incident.submit", key, incident
        )
        if cached is not None:
            return cached  # type: ignore[return-value]
        incident.lifecycle_status = "SUBMITTED"
        incident.submitted_at = datetime.utcnow()
        self.repository.save_incident(incident)
        self._audit(actor, "incident.submitted", "incidents", incident.id, key)
        for assessment in self.duplicate_engine.assess(
            incident, self.repository.list_incidents(), datetime.utcnow()
        ):
            self.repository.save_duplicate_assessment(assessment)
        # Duplicate results remain advisory. They never merge, delete, or close.
        incident.lifecycle_status = "ADMIN_REVIEW"
        self.repository.save_incident(incident)
        self._audit(
            actor,
            "incident.duplicate_assessment_requested",
            "incidents",
            incident.id,
            key,
        )
        return incident

    def assign(
        self, actor: Actor, incident_id: UUID, driver_id: UUID, key: str | None
    ) -> AssignmentRecord:
        self._require_admin(actor)
        incident = self._incident(incident_id)
        self._require_state(incident, "ADMIN_REVIEW")
        assignment = AssignmentRecord(
            incident_id=incident.id, driver_id=driver_id, assigned_by=actor.actor_id
        )
        cached = self.repository.save_idempotent(
            actor.actor_id, "incident.assign", key, assignment
        )
        if cached is not None:
            return cached  # type: ignore[return-value]
        try:
            self.repository.save_assignment(assignment)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail=str(exc)
            ) from exc
        incident.lifecycle_status = "ASSIGNED"
        self.repository.save_incident(incident)
        self._audit(
            actor, "incident.driver_assigned", "driver_assignments", assignment.id, key
        )
        return assignment

    def accept_assignment(
        self, actor: Actor, incident_id: UUID, key: str | None
    ) -> AssignmentRecord:
        assignment = self._driver_assignment(actor, incident_id)
        if assignment.status == "ACCEPTED":
            return assignment
        if assignment.status != "ASSIGNED":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="assignment cannot be accepted",
            )
        assignment.status = "ACCEPTED"
        self.repository.save_assignment(assignment)
        self._audit(
            actor, "assignment.accepted", "driver_assignments", assignment.id, key
        )
        return assignment

    def start_assignment(
        self, actor: Actor, incident_id: UUID, key: str | None
    ) -> AssignmentRecord:
        assignment = self._driver_assignment(actor, incident_id)
        if assignment.status == "IN_PROGRESS":
            return assignment
        if assignment.status not in {"ASSIGNED", "ACCEPTED", "EN_ROUTE"}:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="assignment cannot be started",
            )
        assignment.status = "IN_PROGRESS"
        self.repository.save_assignment(assignment)
        incident = self._incident(incident_id)
        incident.lifecycle_status = "CLEANUP_IN_PROGRESS"
        self.repository.save_incident(incident)
        self._audit(
            actor, "assignment.started", "driver_assignments", assignment.id, key
        )
        return assignment

    def submit_evidence(
        self,
        actor: Actor,
        incident_id: UUID,
        statement: str | None,
        media_ids: list[UUID],
        key: str | None,
    ) -> EvidenceRecord:
        assignment = self._driver_assignment(actor, incident_id)
        if assignment.status not in {"ACCEPTED", "EN_ROUTE", "IN_PROGRESS"}:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="assignment is not eligible for evidence",
            )
        evidence = EvidenceRecord(
            incident_id=incident_id,
            assignment_id=assignment.id,
            submitted_by=actor.actor_id,
            statement=statement,
            media_ids=media_ids,
        )
        cached = self.repository.save_idempotent(
            actor.actor_id, "evidence.submit", key, evidence
        )
        if cached is not None:
            return cached  # type: ignore[return-value]
        self.repository.save_evidence(evidence)
        assignment.status = "COMPLETED"
        assignment.completed_at = datetime.utcnow()
        self.repository.save_assignment(assignment)
        incident = self._incident(incident_id)
        incident.lifecycle_status = "AWAITING_CITIZEN_VERIFICATION"
        incident.citizen_verification_due_at = datetime.utcnow() + timedelta(days=7)
        self.repository.save_incident(incident)
        self._audit(
            actor, "cleanup_evidence.submitted", "cleanup_evidence", evidence.id, key
        )
        return evidence

    def verify(
        self,
        actor: Actor,
        incident_id: UUID,
        approved: bool,
        reason: str | None,
        key: str | None,
    ) -> IncidentRecord:
        incident = self._incident(incident_id)
        self._require_reporter(actor, incident)
        evidence = self._pending_evidence(incident)
        if evidence.submitted_by == actor.actor_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="cleanup performer cannot verify their own cleanup",
            )
        if approved:
            self._close_with_reward(actor, incident, key)
            evidence.status = "ACCEPTED"
            self.repository.save_evidence(evidence)
            self.repository.save_verification(
                VerificationRecord(
                    incident_id=incident.id,
                    cleanup_evidence_id=evidence.id,
                    status="APPROVED",
                    actor_kind="CITIZEN",
                    decided_by=actor.actor_id,
                    reason=reason,
                    decided_at=datetime.utcnow(),
                )
            )
            self._audit(
                actor,
                "cleanup_verification.approved",
                "verification_decisions",
                evidence.id,
                key,
            )
        else:
            incident.lifecycle_status = "AWAITING_ADMIN_REVIEW"
            self.repository.save_incident(incident)
            self.repository.save_verification(
                VerificationRecord(
                    incident_id=incident.id,
                    cleanup_evidence_id=evidence.id,
                    status="DENIED",
                    actor_kind="CITIZEN",
                    decided_by=actor.actor_id,
                    reason=reason,
                    decided_at=datetime.utcnow(),
                )
            )
            self._audit(
                actor,
                "cleanup_verification.denied",
                "verification_decisions",
                evidence.id,
                key,
                {"reason": reason},
            )
        return incident

    def admin_verify(
        self,
        actor: Actor,
        incident_id: UUID,
        approved: bool,
        reason: str | None,
        key: str | None,
    ) -> IncidentRecord:
        self._require_admin(actor)
        incident = self._incident(incident_id)
        if incident.lifecycle_status not in {
            "AWAITING_ADMIN_REVIEW",
            "AWAITING_CITIZEN_VERIFICATION",
        }:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="incident is not awaiting admin verification",
            )
        evidence = self._pending_evidence(incident)
        if evidence.submitted_by == actor.actor_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="cleanup performer cannot verify their own cleanup",
            )
        if approved:
            self._close_with_reward(actor, incident, key)
            evidence.status = "ACCEPTED"
            self.repository.save_evidence(evidence)
            self.repository.save_verification(
                VerificationRecord(
                    incident_id=incident.id,
                    cleanup_evidence_id=evidence.id,
                    status="APPROVED",
                    actor_kind="ADMIN",
                    decided_by=actor.actor_id,
                    reason=reason,
                    decided_at=datetime.utcnow(),
                )
            )
            self._audit(
                actor,
                "admin_verification.approved",
                "verification_decisions",
                evidence.id,
                key,
            )
        else:
            if not reason:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="rejection reason is required",
                )
            evidence.status = "REJECTED"
            self.repository.save_evidence(evidence)
            incident.lifecycle_status = "RESOLUTION_REQUIRED"
            self.repository.save_incident(incident)
            self.repository.save_verification(
                VerificationRecord(
                    incident_id=incident.id,
                    cleanup_evidence_id=evidence.id,
                    status="DENIED",
                    actor_kind="ADMIN",
                    decided_by=actor.actor_id,
                    reason=reason,
                    decided_at=datetime.utcnow(),
                )
            )
            self._audit(
                actor,
                "admin_verification.rejected",
                "verification_decisions",
                evidence.id,
                key,
                {"reason": reason},
            )
        return incident

    def visible_incidents(
        self,
        actor: Actor,
        lifecycle_status: LifecycleStatus | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[IncidentRecord]:
        incidents = self.repository.list_incidents()
        if actor.is_admin or actor.is_viewer_only:
            visible = list(incidents)
        elif "DRIVER" in actor.roles:
            active_statuses = {"ASSIGNED", "ACCEPTED", "EN_ROUTE", "IN_PROGRESS"}
            driver_incident_ids = {
                item.incident_id
                for item in self.repository.list_assignments()
                if item.driver_id == actor.actor_id and item.status in active_statuses
            }
            visible = [item for item in incidents if item.id in driver_incident_ids]
        else:
            visible = [item for item in incidents if item.reporter_id == actor.actor_id]

        if lifecycle_status is not None:
            visible = [
                item for item in visible if item.lifecycle_status == lifecycle_status
            ]

        visible.sort(key=lambda item: item.created_at, reverse=True)

        if limit is not None:
            return visible[offset : offset + limit]
        if offset > 0:
            return visible[offset:]
        return visible

    def ledger(self, actor: Actor) -> list[dict[str, object]]:
        return self.repository.ledger_for(actor.actor_id)

    def list_notifications(self, actor: Actor) -> list[NotificationRecord]:
        return self.repository.list_notifications(actor.actor_id)

    def mark_notification_read(
        self, actor: Actor, notification_id: UUID
    ) -> NotificationRecord:
        record = self.repository.mark_notification_read(
            actor.actor_id, notification_id
        )
        if record is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="notification not found",
            )
        self._audit(
            actor,
            "notification.read",
            "notifications",
            record.id,
            None,
        )
        return record

    def audits(self, actor: Actor) -> list[AuditRecord]:
        if not (actor.is_admin or actor.is_viewer_only):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="admin or viewer role required",
            )
        return self.repository.list_audits()

    def get_operational_summary(self, actor: Actor) -> OperationalMetricsSummary:
        if not (actor.is_admin or actor.is_viewer_only):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="admin or viewer role required",
            )
        counts = self.repository.count_incidents_by_status()
        return OperationalMetricsSummary(
            total_incidents=sum(counts.values()),
            draft=counts.get("DRAFT", 0),
            submitted=counts.get("SUBMITTED", 0),
            admin_review=counts.get("ADMIN_REVIEW", 0),
            assigned=counts.get("ASSIGNED", 0),
            cleanup_in_progress=counts.get("CLEANUP_IN_PROGRESS", 0),
            awaiting_citizen_verification=counts.get(
                "AWAITING_CITIZEN_VERIFICATION", 0
            ),
            awaiting_admin_review=counts.get("AWAITING_ADMIN_REVIEW", 0),
            resolution_required=counts.get("RESOLUTION_REQUIRED", 0),
            closed=counts.get("CLOSED", 0),
        )

    def _close_with_reward(
        self, actor: Actor, incident: IncidentRecord, key: str | None
    ) -> None:
        if self.settings.reward_amount is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="reward policy is not configured",
            )
        created = self.repository.credit_reward(
            incident.reporter_id, incident.id, self.settings.reward_amount
        )
        incident.lifecycle_status = "CLOSED"
        incident.closed_at = datetime.utcnow()
        self.repository.save_incident(incident)
        self._audit(
            actor,
            "incident.closed",
            "incidents",
            incident.id,
            key,
            {"reward_created": created},
        )

    def _driver_assignment(self, actor: Actor, incident_id: UUID) -> AssignmentRecord:
        self._require_role(actor, "DRIVER")
        assignment = self.repository.get_active_assignment(incident_id)
        if assignment is None or assignment.driver_id != actor.actor_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="driver is not assigned to this incident",
            )
        return assignment

    def _pending_evidence(self, incident: IncidentRecord) -> EvidenceRecord:
        evidence = self.repository.latest_evidence(incident.id)
        if evidence is None or evidence.status != "SUBMITTED":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="no submitted cleanup evidence is available",
            )
        return evidence

    @staticmethod
    def _require_state(incident: IncidentRecord, expected: str) -> None:
        if incident.lifecycle_status != expected:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"incident must be {expected}",
            )

    @staticmethod
    def _require_role(actor: Actor, role: str) -> None:
        if role not in actor.roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"{role.lower()} role required",
            )

    @staticmethod
    def _require_reporter(actor: Actor, incident: IncidentRecord) -> None:
        if incident.reporter_id != actor.actor_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="incident reporter required",
            )

    @staticmethod
    def _require_admin(actor: Actor) -> None:
        if not actor.is_admin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="admin role required"
            )

    def _incident(self, incident_id: UUID) -> IncidentRecord:
        incident = self.repository.get_incident(incident_id)
        if incident is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="incident not found"
            )
        return incident

    def _audit(
        self,
        actor: Actor,
        action: str,
        entity_type: str,
        entity_id: UUID,
        key: str | None,
        details: dict[str, object] | None = None,
    ) -> None:
        self.repository.add_audit(
            AuditRecord(
                actor_id=actor.actor_id,
                actor_role=actor.primary_role,  # type: ignore[arg-type]
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                request_id=key,
                details=details or {},
            )
        )

    def get_incident_evidence(
        self, actor: Actor, incident_id: UUID
    ) -> list[EvidenceRecord]:
        incident = next(
            (item for item in self.visible_incidents(actor) if item.id == incident_id),
            None,
        )
        if incident is None and "DRIVER" in actor.roles:
            # Allow the assigned driver to inspect evidence they submitted
            # after the assignment transitions to COMPLETED.
            allowed_statuses = {
                "ASSIGNED",
                "ACCEPTED",
                "EN_ROUTE",
                "IN_PROGRESS",
                "COMPLETED",
            }
            assigned = any(
                item.driver_id == actor.actor_id and item.status in allowed_statuses
                for item in self.repository.list_assignments(incident_id)
            )
            if assigned:
                incident = self.repository.get_incident(incident_id)
        if incident is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="incident not found",
            )
        return self.repository.list_evidence(incident_id)

    def get_incident_duplicates(
        self, actor: Actor, incident_id: UUID
    ) -> list[DuplicateAssessmentRecord]:
        if not (actor.is_admin or actor.is_viewer_only):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="admin or viewer role required",
            )
        incident = self.repository.get_incident(incident_id)
        if incident is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="incident not found",
            )
        return [
            item
            for item in self.repository.list_duplicate_assessments()
            if item.incident_id == incident_id
        ]

    def get_incident_timeline(
        self, actor: Actor, incident_id: UUID
    ) -> list[TimelineEvent]:
        incident = next(
            (item for item in self.visible_incidents(actor) if item.id == incident_id),
            None,
        )
        if incident is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="incident not found",
            )
        assignment_ids = {
            item.id for item in self.repository.list_assignments(incident_id)
        }
        evidence_ids = {item.id for item in self.repository.list_evidence(incident_id)}
        entity_ids = {incident_id, *assignment_ids, *evidence_ids}
        events = [
            TimelineEvent(
                id=record.id,
                incident_id=incident_id,
                action=record.action,
                actor_id=record.actor_id,
                actor_role=record.actor_role,
                created_at=record.created_at,
                details=record.details,
            )
            for record in self.repository.list_audits(entity_ids=entity_ids)
            if (record.entity_type == "incidents" and record.entity_id == incident_id)
            or (
                record.entity_type == "driver_assignments"
                and record.entity_id in assignment_ids
            )
            or (
                record.entity_type in {"cleanup_evidence", "verification_decisions"}
                and record.entity_id in evidence_ids
            )
        ]
        return sorted(events, key=lambda event: event.created_at)
