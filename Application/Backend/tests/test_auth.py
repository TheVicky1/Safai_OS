"""Unit tests for bearer authentication and role checks in app/auth.py.

Everything runs offline: Supabase is replaced by an httpx.MockTransport.
"""

from uuid import UUID, uuid4

from fastapi import HTTPException
import httpx
from pydantic import SecretStr
import pytest

from Application.Backend.app.auth import (
    SupabaseAuthGateway,
    require_admin,
    require_mutation_actor,
)
from Application.Backend.app.config import Settings
from Application.Backend.app.main import create_app
from Application.Backend.app.media import InMemoryMediaGateway
from Application.Backend.app.models import Actor
from Application.Backend.app.repository import InMemoryRepository

from .conftest import IDS, FakeInference, auth

USER_ID = UUID("00000000-0000-0000-0000-0000000000aa")
SERVICE_KEY = "test-service-role-key"
EXPIRED_REPLY = {"code": 403, "error_code": "bad_jwt", "msg": "token is expired"}


def fake_supabase(
    user_status: int = 200,
    user_body: object = None,
    roles: tuple[str, ...] = ("CITIZEN",),
) -> httpx.AsyncClient:
    """Return an HTTP client that answers like Supabase Auth and PostgREST."""
    if user_body is None:
        user_body = {"id": str(USER_ID)}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/auth/v1/user":
            return httpx.Response(user_status, json=user_body)
        if request.url.path == "/rest/v1/user_roles":
            return httpx.Response(200, json=[{"role": role} for role in roles])
        return httpx.Response(200, json=[])

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def supabase_gateway(http: httpx.AsyncClient) -> SupabaseAuthGateway:
    settings = Settings(
        _env_file=None,
        supabase_url="https://example.supabase.co",
        supabase_publishable_key=SecretStr("test-publishable-key"),
        supabase_service_role_key=SecretStr(SERVICE_KEY),
    )
    return SupabaseAuthGateway(settings, client=http)


def actor_with(*roles: str) -> Actor:
    return Actor(actor_id=uuid4(), roles=set(roles))


# Bearer token extraction


@pytest.mark.anyio
@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": ""},
        {"Authorization": "Bearer"},
        {"Authorization": "Bearer "},
        {"Authorization": "citizen"},
        {"Authorization": "Basic Y2l0aXplbjpzZWNyZXQ="},
    ],
)
async def test_missing_or_non_bearer_header_returns_401(
    client: httpx.AsyncClient, headers: dict[str, str]
) -> None:
    response = await client.get("/auth/me", headers=headers)

    assert response.status_code == 401
    assert response.json()["detail"] == "missing bearer token"


@pytest.mark.anyio
async def test_unknown_token_returns_401(client: httpx.AsyncClient) -> None:
    response = await client.get("/auth/me", headers=auth("not-a-real-token"))

    assert response.status_code == 401
    assert response.json()["detail"] == "invalid authentication token"


# Invalid and expired tokens


@pytest.mark.anyio
@pytest.mark.parametrize("upstream_status", [401, 403])
async def test_expired_token_is_rejected_with_401(upstream_status: int) -> None:
    async with fake_supabase(upstream_status, EXPIRED_REPLY) as http:
        with pytest.raises(HTTPException) as error:
            await supabase_gateway(http).authenticate("expired-token")

    assert error.value.status_code == 401
    assert error.value.detail == "invalid authentication token"


@pytest.mark.anyio
async def test_expired_token_response_does_not_leak_internals() -> None:
    async with fake_supabase(403, EXPIRED_REPLY) as http:
        app = create_app(
            settings=Settings(reward_amount=10),
            repository=InMemoryRepository(),
            auth_gateway=supabase_gateway(http),
            inference_adapter=FakeInference(),
            media_gateway=InMemoryMediaGateway(),
        )
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            response = await client.get("/auth/me", headers=auth("expired-token"))

    assert response.status_code == 401
    assert response.json() == {
        "detail": "invalid authentication token",
        "error": {"code": "401", "message": "invalid authentication token"},
    }
    for leaked in ("Traceback", "bad_jwt", "token is expired", SERVICE_KEY):
        assert leaked not in response.text


# Missing configuration and malformed subjects


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("supabase_url", "publishable_key", "service_role_key"),
    [
        ("", "", ""),
        ("https://example.supabase.co", "", SERVICE_KEY),
    ],
)
async def test_missing_auth_config_returns_503_without_calling_supabase(
    supabase_url: str, publishable_key: str, service_role_key: str
) -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json={"id": str(USER_ID)})

    settings = Settings(
        _env_file=None,
        supabase_url=supabase_url,
        supabase_publishable_key=SecretStr(publishable_key),
        supabase_service_role_key=SecretStr(service_role_key),
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        gateway = SupabaseAuthGateway(settings, client=http)
        with pytest.raises(HTTPException) as error:
            await gateway.authenticate("some-token")

    assert error.value.status_code == 503
    assert error.value.detail == "authentication is not configured"
    assert calls == 0


@pytest.mark.anyio
@pytest.mark.parametrize("upstream_status", [400, 401, 403, 500])
async def test_non_200_auth_user_response_returns_401(upstream_status: int) -> None:
    async with fake_supabase(upstream_status, {"msg": "upstream failure"}) as http:
        with pytest.raises(HTTPException) as error:
            await supabase_gateway(http).authenticate("bad-token")

    assert error.value.status_code == 401
    assert error.value.detail == "invalid authentication token"


@pytest.mark.anyio
@pytest.mark.parametrize(
    "user_body",
    [
        {},
        {"id": ""},
        {"id": "not-a-uuid"},
    ],
)
async def test_missing_or_malformed_subject_uuid_returns_401(
    user_body: dict[str, object],
) -> None:
    async with fake_supabase(user_status=200, user_body=user_body) as http:
        with pytest.raises(HTTPException) as error:
            await supabase_gateway(http).authenticate("valid-token-bad-subject")

    assert error.value.status_code == 401
    assert error.value.detail == "invalid authentication subject"


# Server-side roles


@pytest.mark.anyio
async def test_server_side_roles_override_token_claims() -> None:
    user = {"id": str(USER_ID), "app_metadata": {"role": "ADMIN"}}

    async with fake_supabase(user_body=user, roles=("CITIZEN",)) as http:
        actor = await supabase_gateway(http).authenticate("token-claiming-admin")

    assert actor.actor_id == USER_ID
    assert actor.roles == {"CITIZEN"}
    assert not actor.is_admin


# Role enforcement


@pytest.mark.parametrize("roles", [("VIEWER",), ("VIEWER", "DRIVER")])
def test_viewer_is_blocked_from_mutations(roles: tuple[str, ...]) -> None:
    with pytest.raises(HTTPException) as error:
        require_mutation_actor(actor_with(*roles))

    assert error.value.status_code == 403
    assert error.value.detail == "viewer access is read-only"


@pytest.mark.parametrize("roles", [("CITIZEN",), ("DRIVER",)])
def test_require_admin_rejects_non_admins(roles: tuple[str, ...]) -> None:
    with pytest.raises(HTTPException) as error:
        require_admin(actor_with(*roles))

    assert error.value.status_code == 403
    assert error.value.detail == "admin role required"


@pytest.mark.parametrize("roles", [("ADMIN",), ("SUPERADMIN",), ("VIEWER", "ADMIN")])
def test_admins_pass_both_checks(roles: tuple[str, ...]) -> None:
    actor = actor_with(*roles)

    assert require_mutation_actor(actor) is actor
    assert require_admin(actor) is actor


@pytest.mark.anyio
async def test_viewer_cannot_create_draft(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/incidents/drafts",
        headers=auth("viewer"),
        json={"title": "Waste", "description": "Near the road"},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "viewer access is read-only"


@pytest.mark.anyio
async def test_viewer_can_still_read(client: httpx.AsyncClient) -> None:
    response = await client.get("/auth/me", headers=auth("viewer"))

    assert response.status_code == 200
    assert response.json()["role"] == "VIEWER"


@pytest.mark.anyio
@pytest.mark.parametrize("token", ["citizen", "driver"])
async def test_non_admin_cannot_assign_incident(
    client: httpx.AsyncClient, token: str
) -> None:
    response = await client.post(
        f"/incidents/{uuid4()}/assign",
        headers=auth(token),
        json={"driver_id": str(IDS["driver"])},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "admin role required"
