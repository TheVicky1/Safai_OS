from datetime import datetime
from uuid import uuid4

from Application.Backend.app.commands import CommandService
from Application.Backend.app.config import Settings
from Application.Backend.app.duplicates import DuplicateAssessmentEngine, haversine_meters
from Application.Backend.app.models import Actor, IncidentRecord
from Application.Backend.app.repository import SupabaseRepository


def test_haversine_distance_is_approximately_correct() -> None:
    assert 110_000 < haversine_meters(0, 0, 1, 0) < 112_000


def test_duplicate_assessment_is_advisory_only() -> None:
    first = IncidentRecord(reporter_id=uuid4(), title="A", description="A", latitude=19.0, longitude=72.0)
    second = IncidentRecord(reporter_id=uuid4(), title="B", description="B", latitude=19.0001, longitude=72.0001)
    results = DuplicateAssessmentEngine(radius_meters=100).assess(second, [first], datetime.utcnow())
    assert len(results) == 1
    assert results[0].status == "POTENTIAL_MATCH"
    assert first.lifecycle_status == "DRAFT"
    assert second.lifecycle_status == "DRAFT"


def test_supabase_repository_lists_duplicate_assessments(monkeypatch) -> None:
    repo = SupabaseRepository(
        Settings(
            supabase_url="https://example.supabase.co",
            supabase_service_role_key="service-role-key",
        )
    )
    incident_id = uuid4()
    candidate_id = uuid4()
    record_id = uuid4()
    calls: list[tuple[str, str, str, dict[str, str] | None]] = []

    def fake_fetch_all(table, select, order, extra_params=None):
        calls.append((table, select, order, extra_params))
        return [
            {
                "id": str(record_id),
                "incident_id": str(incident_id),
                "candidate_incident_id": str(candidate_id),
                "status": "POTENTIAL_MATCH",
                "assessment_version": "geo-v1",
                "assessment_evidence": {"distance_meters": 12.5},
                "created_at": "2026-12-27T10:00:00+00:00",
            }
        ]

    monkeypatch.setattr(repo, "_fetch_all", fake_fetch_all)

    try:
        filtered = repo.list_duplicate_assessments(incident_id)
        assert len(filtered) == 1
        assert filtered[0].id == record_id
        assert filtered[0].incident_id == incident_id
        assert filtered[0].candidate_incident_id == candidate_id
        assert filtered[0].status == "POTENTIAL_MATCH"
        assert filtered[0].assessment_evidence == {"distance_meters": 12.5}
        assert calls[0] == (
            "duplicate_assessments",
            "*",
            "created_at.desc,id.asc",
            {"incident_id": f"eq.{incident_id}"},
        )

        unfiltered = repo.list_duplicate_assessments()
        assert len(unfiltered) == 1
        assert calls[1][3] is None

        # Verify CommandService.get_incident_duplicates reads through SupabaseRepository.
        incident = IncidentRecord(
            id=incident_id,
            reporter_id=uuid4(),
            title="Test",
            description="Test",
            latitude=19.0,
            longitude=72.0,
        )
        monkeypatch.setattr(repo, "get_incident", lambda _id: incident)
        service = CommandService(repo, Settings())
        admin = Actor(actor_id=uuid4(), roles={"ADMIN"})
        found = service.get_incident_duplicates(admin, incident_id)
        assert len(found) == 1
        assert found[0].id == record_id
    finally:
        repo.client.close()
