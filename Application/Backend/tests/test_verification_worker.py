from datetime import datetime, timedelta
from uuid import uuid4

import pytest

from Application.Backend.app.models import IncidentRecord, LifecycleStatus
from Application.Backend.app.repository import InMemoryRepository
from Application.Backend.app.workers.verification_expiry import VerificationExpiryWorker

FIXED_NOW = datetime(2026, 6, 15, 12, 0, 0)


def _make_incident(
    lifecycle_status: LifecycleStatus = "AWAITING_CITIZEN_VERIFICATION",
    due_at: datetime | None = None,
) -> IncidentRecord:
    return IncidentRecord(
        reporter_id=uuid4(),
        title="Waste",
        description="Road",
        lifecycle_status=lifecycle_status,
        citizen_verification_due_at=due_at,
    )


def test_verification_expiry_escalates_once_and_audits() -> None:
    repository = InMemoryRepository()
    incident = IncidentRecord(
        reporter_id=uuid4(),
        title="Waste",
        description="Road",
        lifecycle_status="AWAITING_CITIZEN_VERIFICATION",
        citizen_verification_due_at=datetime.utcnow() - timedelta(seconds=1),
    )
    repository.save_incident(incident)
    worker = VerificationExpiryWorker(repository)
    assert worker.run_once() == 1
    assert worker.run_once() == 0
    assert incident.lifecycle_status == "AWAITING_ADMIN_REVIEW"
    assert repository.audits[0].action == "VERIFICATION_TIMEOUT_ESCALATED"
    assert repository.audits[0].details["actor_role"] == "SYSTEM"


def test_incident_before_seven_day_deadline_is_not_escalated() -> None:
    repository = InMemoryRepository()
    incident = _make_incident(
        lifecycle_status="AWAITING_CITIZEN_VERIFICATION",
        due_at=FIXED_NOW + timedelta(days=7),
    )
    repository.save_incident(incident)

    worker = VerificationExpiryWorker(repository)
    changed = worker.run_once(now=FIXED_NOW)

    assert changed == 0
    assert incident.lifecycle_status == "AWAITING_CITIZEN_VERIFICATION"
    assert repository.audits == []


@pytest.mark.parametrize(
    "status",
    [
        "DRAFT",
        "SUBMITTED",
        "ADMIN_REVIEW",
        "ASSIGNED",
        "CLEANUP_IN_PROGRESS",
        "AWAITING_ADMIN_REVIEW",
        "RESOLUTION_REQUIRED",
        "CLOSED",
    ],
)
def test_non_awaiting_citizen_states_ignored_even_when_past_due(
    status: LifecycleStatus,
) -> None:
    repository = InMemoryRepository()
    incident = _make_incident(
        lifecycle_status=status,
        due_at=FIXED_NOW - timedelta(days=10),
    )
    repository.save_incident(incident)

    worker = VerificationExpiryWorker(repository)
    changed = worker.run_once(now=FIXED_NOW)

    assert changed == 0
    assert incident.lifecycle_status == status
    assert repository.audits == []


def test_incident_with_missing_due_date_is_skipped() -> None:
    repository = InMemoryRepository()
    incident = _make_incident(
        lifecycle_status="AWAITING_CITIZEN_VERIFICATION",
        due_at=None,
    )
    repository.save_incident(incident)

    worker = VerificationExpiryWorker(repository)
    changed = worker.run_once(now=FIXED_NOW)

    assert changed == 0
    assert incident.lifecycle_status == "AWAITING_CITIZEN_VERIFICATION"
    assert repository.audits == []


def test_repeated_worker_runs_do_not_emit_duplicate_audits() -> None:
    repository = InMemoryRepository()
    due_at = FIXED_NOW - timedelta(hours=1)
    incident = _make_incident(
        lifecycle_status="AWAITING_CITIZEN_VERIFICATION",
        due_at=due_at,
    )
    repository.save_incident(incident)

    worker = VerificationExpiryWorker(repository)
    first_changed = worker.run_once(now=FIXED_NOW)
    second_changed = worker.run_once(now=FIXED_NOW + timedelta(minutes=5))

    assert first_changed == 1
    assert second_changed == 0
    assert incident.lifecycle_status == "AWAITING_ADMIN_REVIEW"
    assert len(repository.audits) == 1
    audit = repository.audits[0]
    assert audit.actor_id is None
    assert audit.action == "VERIFICATION_TIMEOUT_ESCALATED"
    assert audit.entity_type == "incidents"
    assert audit.entity_id == incident.id
    assert audit.details == {"actor_role": "SYSTEM", "due_at": due_at.isoformat()}


def test_incident_at_exact_deadline_is_escalated_while_others_untouched() -> None:
    repository = InMemoryRepository()
    exact_due = _make_incident(
        lifecycle_status="AWAITING_CITIZEN_VERIFICATION",
        due_at=FIXED_NOW,
    )
    not_due_yet = _make_incident(
        lifecycle_status="AWAITING_CITIZEN_VERIFICATION",
        due_at=FIXED_NOW + timedelta(seconds=1),
    )
    missing_due = _make_incident(
        lifecycle_status="AWAITING_CITIZEN_VERIFICATION",
        due_at=None,
    )
    closed_past_due = _make_incident(
        lifecycle_status="CLOSED",
        due_at=FIXED_NOW - timedelta(days=2),
    )
    for item in (exact_due, not_due_yet, missing_due, closed_past_due):
        repository.save_incident(item)

    worker = VerificationExpiryWorker(repository)
    changed = worker.run_once(now=FIXED_NOW)

    assert changed == 1
    assert exact_due.lifecycle_status == "AWAITING_ADMIN_REVIEW"
    assert not_due_yet.lifecycle_status == "AWAITING_CITIZEN_VERIFICATION"
    assert missing_due.lifecycle_status == "AWAITING_CITIZEN_VERIFICATION"
    assert closed_past_due.lifecycle_status == "CLOSED"
    assert len(repository.audits) == 1
    assert repository.audits[0].entity_id == exact_due.id
