import asyncio
import json
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.database import get_session, session_dependency
from app.db.models import AlertRow, DeviceRow
from app.dependencies import get_device_service
from app.main import create_app
from app.services.device_service import DeviceService

ROUTER = {
    "device_id": "RTR-101",
    "name": "Branch Router",
    "device_type": "router",
    "ip_address": "192.168.10.1",
    "status": "online",
}
APP_DIR = Path(__file__).resolve().parents[1] / "app"


def counts(session_factory: sessionmaker[Session]) -> tuple[int, int]:
    with session_factory() as session:
        devices = session.scalar(select(func.count()).select_from(DeviceRow))
        alerts = session.scalar(select(func.count()).select_from(AlertRow))
    return devices, alerts


def test_crud_and_persistence_across_separate_sessions(
    client: TestClient,
    session_factory: sessionmaker[Session],
    admin_headers: dict[str, str],
) -> None:
    assert client.post("/devices", json=ROUTER).status_code == 201
    assert client.patch(
        "/devices/RTR-101/status", json={"status": "offline"}
    ).json()["status"] == "offline"

    with session_factory() as session:
        row = session.get(DeviceRow, "RTR-101")
        assert row is not None and row.status == "offline"

    # A second application instance on the same file sees the saved data.
    other = create_app()
    other.dependency_overrides[get_session] = session_dependency(session_factory)
    other_client = TestClient(other, headers=admin_headers)
    assert [d["device_id"] for d in other_client.get("/devices").json()] == ["RTR-101"]
    assert len(other_client.get("/alerts").json()) == 1


def test_status_change_and_single_alert_are_committed_together(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    client.post("/devices", json=ROUTER)
    client.patch("/devices/RTR-101/status", json={"status": "offline"})
    client.patch("/devices/RTR-101/status", json={"status": "offline"})

    assert counts(session_factory) == (1, 1)
    alert = client.get("/alerts").json()[0]
    assert alert["device_id"] == "RTR-101"
    assert alert["timestamp"].endswith(("Z", "+00:00"))


def test_probe_does_not_change_persisted_records(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    client.post("/devices", json=ROUTER)
    before = counts(session_factory)

    assert client.get("/devices/RTR-101/probe").json()["simulated"] is True
    assert client.get("/devices/missing/probe").status_code == 404
    assert counts(session_factory) == before
    assert client.get("/devices/RTR-101").json()["status"] == "online"


def test_failure_before_commit_rolls_back_status_and_alert(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    client.post("/devices", json=ROUTER)
    failing_app = FastAPI()
    failing_app.dependency_overrides[get_session] = session_dependency(session_factory)

    @failing_app.post("/fail")
    def stage_then_fail(
        service: Annotated[DeviceService, Depends(get_device_service)],
    ) -> None:
        service.update_status("RTR-101", "offline")
        assert len(service.list_alerts()) == 1  # staged inside the transaction
        raise RuntimeError("injected failure before commit")

    failing = TestClient(failing_app, raise_server_exceptions=False)
    assert failing.post("/fail").status_code == 500

    with session_factory() as session:
        row = session.get(DeviceRow, "RTR-101")
        assert row is not None and row.status == "online"
    assert counts(session_factory) == (1, 0)


def test_transaction_is_committed_before_response_is_sent(
    app: FastAPI,
    session_factory: sessionmaker[Session],
    admin_headers: dict[str, str],
) -> None:
    events: list[str] = []
    unit_of_work = session_dependency(session_factory)

    def tracked():
        yield from unit_of_work()
        events.append("transaction finished")

    app.dependency_overrides[get_session] = tracked
    body = json.dumps(ROUTER).encode()
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/devices",
        "raw_path": b"/devices",
        "query_string": b"",
        "headers": [
            (b"content-type", b"application/json"),
            (b"authorization", admin_headers["Authorization"].encode()),
        ],
        "http_version": "1.1",
        "scheme": "http",
        "server": ("testserver", 80),
        "client": ("testclient", 1),
        "root_path": "",
    }

    async def receive() -> dict:
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message: dict) -> None:
        events.append(message["type"])

    asyncio.run(app(scope, receive, send))

    assert events.index("transaction finished") < events.index("http.response.start")
    assert counts(session_factory) == (1, 0)


def test_service_and_routes_do_not_import_sqlalchemy() -> None:
    for path in (APP_DIR / "services", APP_DIR / "routes"):
        for source in path.glob("*.py"):
            assert "sqlalchemy" not in source.read_text().lower(), source
