from hashlib import sha256
from pathlib import Path
from uuid import UUID, uuid4

import anyio
import httpx
import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from pydantic import SecretStr

from Application.Backend.app.auth import StaticAuthGateway
from Application.Backend.app.commands import CommandService
from Application.Backend.app.config import Settings
from Application.Backend.app.main import create_app
from Application.Backend.app.media import InMemoryMediaGateway
from Application.Backend.app.models import Actor, IncidentRecord
from Application.Backend.app.repository import InMemoryRepository, SupabaseRepository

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
async def test_self_verification_admin_branch_and_media(
    client: httpx.AsyncClient,
) -> None:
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


def test_supabase_metrics_summary_and_list_paginate_past_row_cap() -> None:
    status_distribution = (
        ["DRAFT"] * 500
        + ["ADMIN_REVIEW"] * 300
        + ["AWAITING_CITIZEN_VERIFICATION"] * 250
        + ["CLOSED"] * 200
    )
    stored_rows = [
        {
            "id": str(uuid4()),
            "reporter_id": str(IDS["citizen"]),
            "title": f"Incident {index}",
            "description": "Seeded row",
            "latitude": None,
            "longitude": None,
            "lifecycle_status": status_name,
            "created_at": "2026-01-01T00:00:00",
            "updated_at": "2026-01-01T00:00:00",
            "submitted_at": None,
            "citizen_verification_due_at": None,
            "closed_at": None,
        }
        for index, status_name in enumerate(status_distribution)
    ]
    select_queries: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/rest/v1/incidents"
        select_value = request.url.params.get("select", "*")
        select_queries.append(select_value)
        offset = int(request.url.params.get("offset", "0"))
        limit = int(request.url.params.get("limit", "1000"))
        page = stored_rows[offset : offset + min(limit, 1000)]
        if select_value != "*":
            columns = {col.strip() for col in select_value.split(",")}
            page = [{k: row[k] for k in columns if k in row} for row in page]
        return httpx.Response(200, json=page)

    settings = Settings(
        supabase_url="https://example.supabase.co",
        supabase_service_role_key="service-role-secret",
    )
    repo = SupabaseRepository(settings)
    repo.client = httpx.Client(transport=httpx.MockTransport(handler))
    try:
        summary = CommandService(repo, settings).get_operational_summary(
            Actor(actor_id=IDS["admin"], roles={"ADMIN"})
        )
        assert summary.total_incidents == 1250
        assert summary.draft == 500
        assert summary.admin_review == 300
        assert summary.awaiting_citizen_verification == 250
        assert summary.closed == 200
        assert summary.submitted == 0
        assert select_queries
        assert all(select == "lifecycle_status" for select in select_queries)

        incidents = repo.list_incidents()
        assert len(incidents) == 1250
    finally:
        repo.client.close()


@pytest.mark.anyio
async def test_incident_timeline_authorization_and_chronology(
    client: httpx.AsyncClient,
) -> None:
    incident_id = await create_draft(client)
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

    denied = await client.get(
        f"/incidents/{incident_id}/timeline", headers=auth("citizen_b")
    )
    assert denied.status_code == 404

    response = await client.get(
        f"/incidents/{incident_id}/timeline", headers=auth("citizen")
    )
    assert response.status_code == 200
    events = response.json()
    assert len(events) >= 2
    assert all(event["incident_id"] == str(incident_id) for event in events)
    actions = [event["action"] for event in events]
    assert actions[0] == "incident.draft_created"
    assert "incident.submitted" in actions
    assert "incident.driver_assigned" in actions
    timestamps = [event["created_at"] for event in events]
    assert timestamps == sorted(timestamps)

    admin_response = await client.get(
        f"/incidents/{incident_id}/timeline", headers=auth("admin")
    )
    assert admin_response.status_code == 200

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
    assert (
        await client.post(
            f"/incidents/{incident_id}/verify",
            headers=auth("citizen"),
            json={"decision": "APPROVED"},
        )
    ).status_code == 200

    response = await client.get(
        f"/incidents/{incident_id}/timeline", headers=auth("citizen")
    )
    assert response.status_code == 200
    events = response.json()
    actions = [event["action"] for event in events]
    assert "cleanup_evidence.submitted" in actions
    assert "cleanup_verification.approved" in actions
    roles_by_action = {event["action"]: event["actor_role"] for event in events}
    assert roles_by_action["incident.draft_created"] == "CITIZEN"
    assert roles_by_action["incident.driver_assigned"] == "ADMIN"
    assert roles_by_action["cleanup_evidence.submitted"] == "DRIVER"


@pytest.mark.anyio
async def test_notifications_actor_isolation_and_read_transition(
    client: httpx.AsyncClient, repository
) -> None:
    from Application.Backend.app.models import NotificationRecord

    citizen_note = NotificationRecord(
        recipient_id=IDS["citizen"],
        event_type="cleanup_evidence.submitted",
        payload={"title": "Cleanup submitted"},
    )
    driver_note = NotificationRecord(
        recipient_id=IDS["driver"],
        event_type="incident.driver_assigned",
        payload={"title": "New assignment"},
    )
    repository.save_notification(citizen_note)
    repository.save_notification(driver_note)

    # Actor isolation: citizen sees only their own notification
    res = await client.get("/notifications/me", headers=auth("citizen"))
    assert res.status_code == 200
    items = res.json()
    assert [item["id"] for item in items] == [str(citizen_note.id)]
    assert items[0]["status"] == "PENDING"
    assert items[0]["read_at"] is None

    # Citizen cannot mark another user's notification as read
    cross = await client.post(
        f"/notifications/{driver_note.id}/read", headers=auth("citizen")
    )
    assert cross.status_code == 404
    assert not any(a.action == "notification.read" for a in repository.list_audits())

    # Citizen marks their own notification as read
    marked = await client.post(
        f"/notifications/{citizen_note.id}/read", headers=auth("citizen")
    )
    assert marked.status_code == 200
    first_read_at = marked.json()["read_at"]
    assert marked.json()["id"] == str(citizen_note.id)
    assert marked.json()["status"] == "READ"
    assert first_read_at is not None

    # Repeated read request is idempotent and preserves the original read_at
    retry = await client.post(
        f"/notifications/{citizen_note.id}/read", headers=auth("citizen")
    )
    assert retry.status_code == 200
    assert retry.json()["read_at"] == first_read_at
    assert any(
        a.action == "notification.read" and a.entity_id == citizen_note.id
        for a in repository.list_audits()
    )

    # Subsequent GET reflects the read_at timestamp and READ status
    after = await client.get("/notifications/me", headers=auth("citizen"))
    assert after.status_code == 200
    assert after.json()[0]["status"] == "READ"
    assert after.json()[0]["read_at"] == first_read_at


@pytest.mark.anyio
async def test_request_limit() -> None:
    from Application.Backend.app.main import SECURITY_HEADERS, create_app

    app = create_app(settings=Settings(max_request_body_bytes=1024))
    calls = []

    @app.post("/echo-limit")
    async def echo(request: Request) -> dict:
        calls.append(True)
        return {"size": len(await request.body())}

    async def chunks(extra: int):
        yield b"a" * 512
        yield b"b" * (512 + extra)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        for data in (b"x" * 1025, chunks(1)):
            response = await c.post("/echo-limit", content=data)
            assert response.status_code == 413
            payload = response.json()
            assert payload["error"] == {"code": "413", "message": payload["detail"]}
            for key, value in SECURITY_HEADERS:
                assert response.headers[key] == value
        assert not calls
        response = await c.post("/echo-limit", content=chunks(0))
        assert response.json() == {"size": 1024}
        assert calls == [True]


@pytest.mark.anyio
async def test_request_read_deadline(monkeypatch) -> None:
    from Application.Backend.app import main

    monkeypatch.setattr(main, "BODY_READ_TIMEOUT_SECONDS", 0.02, raising=False)
    app = main.create_app(settings=Settings())

    async def slow_body():
        yield b"a"
        await anyio.sleep(0.1)
        yield b"b"

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        response = await c.request("GET", "/health", content=slow_body())
        assert response.status_code == 408
        assert response.json()["error"]["code"] == "408"
        for key, value in main.SECURITY_HEADERS:
            assert response.headers[key] == value


@pytest.mark.anyio
async def test_list_incidents_pagination_status_filter_and_validation(
    client: httpx.AsyncClient,
) -> None:
    first_id = await create_draft(client, "citizen")
    second_id = await create_draft(client, "citizen")
    third_id = await create_draft(client, "citizen")
    other_citizen_id = await create_draft(client, "citizen_b")

    # Submit the second incident so it transitions to ADMIN_REVIEW
    submit_resp = await client.post(
        f"/incidents/{second_id}/submit", headers=auth("citizen")
    )
    assert submit_resp.status_code == 200

    # Default behavior: returns citizen's own incidents sorted by created_at desc
    default_resp = await client.get("/incidents", headers=auth("citizen"))
    assert default_resp.status_code == 200
    default_items = default_resp.json()
    default_ids = [item["id"] for item in default_items]
    assert set(default_ids) == {str(first_id), str(second_id), str(third_id)}
    assert str(other_citizen_id) not in default_ids
    timestamps = [item["created_at"] for item in default_items]
    assert timestamps == sorted(timestamps, reverse=True)

    # Status filtering preserves role-based isolation
    drafts_resp = await client.get(
        "/incidents",
        params={"lifecycle_status": "DRAFT"},
        headers=auth("citizen"),
    )
    assert drafts_resp.status_code == 200
    assert {item["id"] for item in drafts_resp.json()} == {
        str(first_id),
        str(third_id),
    }

    review_resp = await client.get(
        "/incidents",
        params={"lifecycle_status": "ADMIN_REVIEW"},
        headers=auth("citizen"),
    )
    assert review_resp.status_code == 200
    assert [item["id"] for item in review_resp.json()] == [str(second_id)]

    # Other citizen cannot see citizen's ADMIN_REVIEW incident
    other_review_resp = await client.get(
        "/incidents",
        params={"lifecycle_status": "ADMIN_REVIEW"},
        headers=auth("citizen_b"),
    )
    assert other_review_resp.status_code == 200
    assert other_review_resp.json() == []

    # Admin sees all 4 incidents and can paginate deterministically
    admin_all = await client.get("/incidents", headers=auth("admin"))
    assert admin_all.status_code == 200
    all_admin_ids = [item["id"] for item in admin_all.json()]
    assert len(all_admin_ids) == 4

    page1 = await client.get(
        "/incidents", params={"limit": 2, "offset": 0}, headers=auth("admin")
    )
    page2 = await client.get(
        "/incidents", params={"limit": 2, "offset": 2}, headers=auth("admin")
    )
    assert page1.status_code == 200
    assert page2.status_code == 200
    assert [item["id"] for item in page1.json()] == all_admin_ids[:2]
    assert [item["id"] for item in page2.json()] == all_admin_ids[2:4]

    # Invalid bounds and invalid lifecycle_status return 422
    for invalid_params in (
        {"limit": 0},
        {"limit": 201},
        {"offset": -1},
        {"lifecycle_status": "INVALID_STATUS"},
    ):
        resp = await client.get(
            "/incidents", params=invalid_params, headers=auth("citizen")
        )
        assert resp.status_code == 422, invalid_params


@pytest.mark.anyio
async def test_incident_evidence_actor_isolation(
    client: httpx.AsyncClient,
) -> None:
    incident_id = await create_draft(client, "citizen")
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
            f"/incidents/{incident_id}/assignment/start",
            headers=auth("driver"),
        )
    ).status_code == 200
    submitted = await client.post(
        f"/incidents/{incident_id}/evidence",
        headers=auth("driver"),
        json={},
    )
    assert submitted.status_code == 200
    evidence_id = submitted.json()["id"]

    # Owner, assigned driver, and admin can read evidence
    for role in ("citizen", "driver", "admin"):
        resp = await client.get(
            f"/incidents/{incident_id}/evidence", headers=auth(role)
        )
        assert resp.status_code == 200, role
        assert [item["id"] for item in resp.json()] == [evidence_id]

    # Unrelated citizen gets 404
    denied = await client.get(
        f"/incidents/{incident_id}/evidence", headers=auth("citizen_b")
    )
    assert denied.status_code == 404


@pytest.mark.anyio
async def test_incident_duplicates_rbac_and_candidates(
    client: httpx.AsyncClient,
) -> None:
    first_id = await create_draft(client, "citizen")
    assert (
        await client.post(f"/incidents/{first_id}/submit", headers=auth("citizen"))
    ).status_code == 200
    second_id = await create_draft(client, "citizen_b")
    assert (
        await client.post(f"/incidents/{second_id}/submit", headers=auth("citizen_b"))
    ).status_code == 200

    # Citizen and driver are forbidden
    for role in ("citizen", "citizen_b", "driver"):
        resp = await client.get(
            f"/incidents/{second_id}/duplicates", headers=auth(role)
        )
        assert resp.status_code == 403, role

    # Admin and viewer can inspect duplicate candidates
    for role in ("admin", "viewer"):
        resp = await client.get(
            f"/incidents/{second_id}/duplicates", headers=auth(role)
        )
        assert resp.status_code == 200, role
        items = resp.json()
        assert len(items) == 1
        assert items[0]["incident_id"] == str(second_id)
        assert items[0]["candidate_incident_id"] == str(first_id)
        assert items[0]["status"] == "POTENTIAL_MATCH"

    # Missing incident returns 404 for authorized roles
    missing = await client.get(
        f"/incidents/{uuid4()}/duplicates", headers=auth("admin")
    )
    assert missing.status_code == 404


@pytest.mark.parametrize(
    ("inference_ready", "secret_key", "url", "expected_status", "expected_body"),
    [
        (
            True,
            "key",
            "url",
            200,
            {
                "status": "ready",
                "inference_ready": True,
                "storage_configured": True,
            },
        ),
        (
            True,
            "",
            "url",
            503,
            {
                "status": "degraded",
                "inference_ready": True,
                "storage_configured": False,
            },
        ),
        (
            True,
            "   ",
            "url",
            503,
            {
                "status": "degraded",
                "inference_ready": True,
                "storage_configured": False,
            },
        ),
        (
            True,
            "key",
            "",
            503,
            {
                "status": "degraded",
                "inference_ready": True,
                "storage_configured": False,
            },
        ),
        (
            True,
            "",
            "",
            503,
            {
                "status": "degraded",
                "inference_ready": True,
                "storage_configured": False,
            },
        ),
        (
            False,
            "key",
            "url",
            503,
            {
                "status": "degraded",
                "inference_ready": False,
                "storage_configured": True,
            },
        ),
        (
            False,
            "",
            "url",
            503,
            {
                "status": "degraded",
                "inference_ready": False,
                "storage_configured": False,
            },
        ),
        (
            False,
            "key",
            "",
            503,
            {
                "status": "degraded",
                "inference_ready": False,
                "storage_configured": False,
            },
        ),
        (
            False,
            "",
            "",
            503,
            {
                "status": "degraded",
                "inference_ready": False,
                "storage_configured": False,
            },
        ),
    ],
)
@pytest.mark.anyio
async def test_health_ready_returns_expected_response(
    client: httpx.AsyncClient,
    app: FastAPI,
    monkeypatch: pytest.MonkeyPatch,
    inference_ready: bool,
    secret_key: str,
    url: str,
    expected_status: int,
    expected_body: dict[str, str | bool],
) -> None:
    settings = app.state.settings
    inference = app.state.inference

    monkeypatch.setattr(inference, "loaded", inference_ready)
    monkeypatch.setattr(settings, "supabase_service_role_key", SecretStr(secret_key))
    monkeypatch.setattr(settings, "supabase_url", url)

    response = await client.get("/health/ready")
    assert response.status_code == expected_status
    assert response.json() == expected_body


@pytest.mark.parametrize(
    ("checkpoint_contents", "expected_status", "expected_state"),
    [
        (b"expected checkpoint", 200, "ready"),
        (None, 503, "degraded"),
        (b"invalid checkpoint", 503, "degraded"),
    ],
    ids=["verified", "missing", "checksum-mismatch"],
)
def test_health_ready_checks_checkpoint_at_startup(
    tmp_path: Path,
    repository: InMemoryRepository,
    actors: dict[str, Actor],
    checkpoint_contents: bytes | None,
    expected_status: int,
    expected_state: str,
) -> None:
    checkpoint = tmp_path / "checkpoint.pt"
    if checkpoint_contents is not None:
        checkpoint.write_bytes(checkpoint_contents)
    app = create_app(
        settings=Settings(
            e002_weights_path=checkpoint,
            e002_expected_sha256=sha256(b"expected checkpoint").hexdigest(),
            supabase_url="https://storage.example",
            supabase_service_role_key=SecretStr("test-key"),
        ),
        repository=repository,
        auth_gateway=StaticAuthGateway(actors),
        media_gateway=InMemoryMediaGateway(),
    )

    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        response = client.get("/health/ready")

    assert response.status_code == expected_status
    assert response.json() == {
        "status": expected_state,
        "inference_ready": expected_status == 200,
        "storage_configured": True,
    }


def test_unexpected_checkpoint_error_aborts_startup(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail_verification() -> None:
        raise RuntimeError("Unexpected adapter error")

    monkeypatch.setattr(app.state.inference, "verify_checkpoint", fail_verification)
    with pytest.raises(RuntimeError, match="Unexpected adapter error"), TestClient(app):
        pass


def test_health_ready_documents_degraded_response(app: FastAPI) -> None:
    responses = app.openapi()["paths"]["/health/ready"]["get"]["responses"]
    assert responses["503"]["content"]["application/json"]["schema"] == (
        responses["200"]["content"]["application/json"]["schema"]
    )
