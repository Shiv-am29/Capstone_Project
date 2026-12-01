from fastapi.testclient import TestClient

from app.main import create_app
from app.repositories.device_repository import InMemoryDeviceRepository


def test_health_and_openapi_expose_six_operations() -> None:
    client = TestClient(create_app(InMemoryDeviceRepository()))

    assert client.get("/health").json() == {"status": "ok"}
    paths = client.get("/openapi.json").json()["paths"]
    assert sum(len(operations) for operations in paths.values()) == 6


def test_device_lifecycle_and_offline_alert() -> None:
    client = TestClient(create_app(InMemoryDeviceRepository()))
    device = {
        "device_id": "RTR-101",
        "name": "Branch Router",
        "device_type": "router",
        "ip_address": "192.168.10.1",
        "status": "online",
    }

    assert client.post("/devices", json=device).status_code == 201
    assert client.post("/devices", json=device).status_code == 409
    assert client.patch(
        "/devices/RTR-101/status", json={"status": "offline"}
    ).json()["status"] == "offline"
    client.patch("/devices/RTR-101/status", json={"status": "offline"})
    alerts = client.get("/alerts").json()
    assert len(alerts) == 1
    assert alerts[0]["device_id"] == "RTR-101"


def test_invalid_ipv4_and_missing_device_return_errors() -> None:
    client = TestClient(create_app(InMemoryDeviceRepository()))
    invalid_device = {
        "device_id": "RTR-101",
        "name": "Branch Router",
        "device_type": "router",
        "ip_address": "999.1.1.1",
    }

    assert client.post("/devices", json=invalid_device).status_code == 422
    assert client.get("/devices/missing").status_code == 404
    assert (
        client.patch("/devices/missing/status", json={"status": "offline"}).status_code
        == 404
    )
