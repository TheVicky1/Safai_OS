from uuid import UUID

import httpx
import pytest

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
async def test_security_response_headers(client: httpx.AsyncClient) -> None:
    expected = {
        "x-content-type-options": "nosniff",
        "x-frame-options": "DENY",
        "referrer-policy": "no-referrer",
    }
    health = await client.get("/health")
    assert health.status_code == 200
    incidents = await client.get("/incidents", headers=auth("citizen"))
    assert incidents.status_code == 200
    for response in (health, incidents):
        for header, value in expected.items():
            assert response.headers.get(header) == value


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
