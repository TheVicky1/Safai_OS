from uuid import UUID, uuid4

import httpx
import pytest

from Application.Backend.app.models import Actor, IncidentRecord
from Application.Backend.app.repository import InMemoryRepository

from .conftest import IDS, auth


async def create_draft(client: httpx.AsyncClient, token: str = "citizen") -> UUID:
    response = await client.post(
        "/incidents/drafts",
        headers=auth(token),
        json={
            "title": "Street waste",
            "description": "Mixed waste near the road",
            "latitude": 19.076,
            "longitude": 72.8777,
        },
    )
    assert response.status_code == 200, response.text
    return UUID(response.json()["id"])


@pytest.mark.anyio
async def test_health_auth_me_cors_and_error_shape(client: httpx.AsyncClient) -> None:
    health = await client.get("/health")
    assert health.status_code == 200
    me = await client.get("/auth/me", headers=auth("citizen"))
    assert me.json() == {
        "user_id": str(IDS["citizen"]),
        "role": "CITIZEN",
        "display_name": "Asha",
    }
    cors = await client.options(
        "/incidents",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert cors.headers["access-control-allow-origin"] == "http://localhost:5173"
    denied = await client.post(
        "/incidents/drafts", json={"title": "x", "description": "y"}
    )
    assert denied.status_code == 401
    assert denied.json()["detail"] == "missing bearer token"
    assert denied.json()["error"]["code"] == "401"
    assert denied.headers["x-request-id"]


@pytest.mark.anyio
async def test_isolation_lifecycle_and_one_reward(client: httpx.AsyncClient) -> None:
    incident_id = await create_draft(client)
    assert (
        await client.get(f"/incidents/{incident_id}", headers=auth("citizen_b"))
    ).status_code == 404
    assert (
        await client.post(f"/incidents/{incident_id}/submit", headers=auth("citizen"))
    ).status_code == 200
    assert (
        await client.post(
            f"/incidents/{incident_id}/assign",
            headers=auth("admin"),
            json={"driver_id": str(IDS["driver"])},
        )
    ).status_code == 200
    assert (
        await client.post(
            f"/incidents/{incident_id}/evidence", headers=auth("driver_b"), json={}
        )
    ).status_code == 403
    assert (
        await client.post(
            f"/incidents/{incident_id}/assignment/start", headers=auth("driver")
        )
    ).status_code == 200
    assert (
        await client.post(
            f"/incidents/{incident_id}/evidence", headers=auth("driver"), json={}
        )
    ).status_code == 200
    approved = await client.post(
        f"/incidents/{incident_id}/verify",
        headers=auth("citizen"),
        json={"decision": "APPROVED"},
    )
    assert approved.json()["lifecycle_status"] == "CLOSED"
    ledger = await client.get("/ledger/me", headers=auth("citizen"))
    assert len(ledger.json()["transactions"]) == 1
    retry = await client.post(
        f"/incidents/{incident_id}/verify",
        headers=auth("citizen"),
        json={"decision": "APPROVED"},
    )
    assert retry.status_code == 409


@pytest.mark.anyio
async def test_self_verification_admin_branch_and_media(client: httpx.AsyncClient) -> None:
    incident_id = await create_draft(client, "reporter_driver")
    assert (
        await client.post(
            f"/incidents/{incident_id}/submit", headers=auth("reporter_driver")
        )
    ).status_code == 200
    assert (
        await client.post(
            f"/incidents/{incident_id}/assign",
            headers=auth("admin"),
            json={"driver_id": str(IDS["reporter_driver"])},
        )
    ).status_code == 200
    assert (
        await client.post(
            f"/incidents/{incident_id}/assignment/start",
            headers=auth("reporter_driver"),
        )
    ).status_code == 200
    assert (
        await client.post(
            f"/incidents/{incident_id}/evidence",
            headers=auth("reporter_driver"),
            json={},
        )
    ).status_code == 200
    assert (
        await client.post(
            f"/incidents/{incident_id}/verify",
            headers=auth("reporter_driver"),
            json={"decision": "APPROVED"},
        )
    ).status_code == 403
    denied = await client.post(
        f"/incidents/{incident_id}/admin-verify",
        headers=auth("admin"),
        json={"decision": "DENIED", "reason": "insufficient"},
    )
    assert denied.json()["lifecycle_status"] == "RESOLUTION_REQUIRED"
    signed = await client.post(
        "/media/signed-upload",
        headers=auth("reporter_driver"),
        json={
            "incident_id": str(incident_id),
            "media_kind": "REPORT",
            "filename": "report.png",
        },
    )
    assert signed.status_code == 200


@pytest.mark.anyio
async def test_metrics_summary_rbac_and_counts(
    client: httpx.AsyncClient,
    repository: InMemoryRepository,
    actors: dict[str, Actor],
) -> None:
    actors["superadmin"] = Actor(actor_id=uuid4(), roles={"SUPERADMIN"})

    empty = await client.get("/metrics/summary", headers=auth("viewer"))
    assert empty.status_code == 200
    assert empty.json() == {
        "total_incidents": 0,
        "draft": 0,
        "submitted": 0,
        "admin_review": 0,
        "assigned": 0,
        "cleanup_in_progress": 0,
        "awaiting_citizen_verification": 0,
        "awaiting_admin_review": 0,
        "resolution_required": 0,
        "closed": 0,
    }

    statuses = [
        "DRAFT",
        "DRAFT",
        "SUBMITTED",
        "ADMIN_REVIEW",
        "ASSIGNED",
        "CLEANUP_IN_PROGRESS",
        "AWAITING_CITIZEN_VERIFICATION",
        "AWAITING_ADMIN_REVIEW",
        "RESOLUTION_REQUIRED",
        "CLOSED",
        "CLOSED",
    ]
    for status_name in statuses:
        repository.save_incident(
            IncidentRecord(
                reporter_id=IDS["citizen"],
                title=f"Incident {status_name}",
                description="Seeded incident",
                lifecycle_status=status_name,
            )
        )

    expected = {
        "total_incidents": 11,
        "draft": 2,
        "submitted": 1,
        "admin_review": 1,
        "assigned": 1,
        "cleanup_in_progress": 1,
        "awaiting_citizen_verification": 1,
        "awaiting_admin_review": 1,
        "resolution_required": 1,
        "closed": 2,
    }

    for token in ("viewer", "admin", "superadmin"):
        response = await client.get("/metrics/summary", headers=auth(token))
        assert response.status_code == 200
        assert response.json() == expected

    for token in ("citizen", "driver", "reporter_driver"):
        response = await client.get("/metrics/summary", headers=auth(token))
        assert response.status_code == 403

    unauthenticated = await client.get("/metrics/summary")
    assert unauthenticated.status_code == 401
