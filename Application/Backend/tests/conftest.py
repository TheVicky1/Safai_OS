from collections.abc import AsyncIterator
from uuid import UUID

from fastapi import FastAPI
import httpx
import pytest

from Application.Backend.app.auth import StaticAuthGateway
from Application.Backend.app.config import Settings
from Application.Backend.app.main import create_app
from Application.Backend.app.media import InMemoryMediaGateway
from Application.Backend.app.models import Actor, DetectionResponse
from Application.Backend.app.repository import InMemoryRepository


IDS = {
    "citizen": UUID("00000000-0000-0000-0000-000000000001"),
    "citizen_b": UUID("00000000-0000-0000-0000-000000000002"),
    "driver": UUID("00000000-0000-0000-0000-000000000003"),
    "driver_b": UUID("00000000-0000-0000-0000-000000000004"),
    "admin": UUID("00000000-0000-0000-0000-000000000005"),
    "viewer": UUID("00000000-0000-0000-0000-000000000006"),
    "reporter_driver": UUID("00000000-0000-0000-0000-000000000007"),
}


class FakeInference:
    loaded = True

    @property
    def is_ready(self) -> bool:
        return self.loaded
    

    def verify_checkpoint(self) -> None:
        return None

    async def analyze_bytes(self, _: bytes) -> DetectionResponse:
        return DetectionResponse(num_detections=0, inference_time_ms=1.0)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def repository() -> InMemoryRepository:
    return InMemoryRepository()


@pytest.fixture
def actors() -> dict[str, Actor]:
    return {
        "citizen": Actor(
            actor_id=IDS["citizen"], roles={"CITIZEN"}, display_name="Asha"
        ),
        "citizen_b": Actor(actor_id=IDS["citizen_b"], roles={"CITIZEN"}),
        "driver": Actor(actor_id=IDS["driver"], roles={"DRIVER"}),
        "driver_b": Actor(actor_id=IDS["driver_b"], roles={"DRIVER"}),
        "admin": Actor(actor_id=IDS["admin"], roles={"ADMIN"}),
        "viewer": Actor(actor_id=IDS["viewer"], roles={"VIEWER"}),
        "reporter_driver": Actor(
            actor_id=IDS["reporter_driver"], roles={"CITIZEN", "DRIVER"}
        ),
    }

@pytest.fixture
def app(
    repository: InMemoryRepository,
    actors: dict[str, Actor],
) -> FastAPI:
    return create_app(
        settings=Settings(reward_amount=10),
        repository=repository,
        auth_gateway=StaticAuthGateway(actors),
        inference_adapter=FakeInference(),
        media_gateway=InMemoryMediaGateway(),
    )

@pytest.fixture
async def client(
    app: FastAPI
) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://testserver"
    ) as test_client:
        yield test_client


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
