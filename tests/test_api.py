from fastapi.testclient import TestClient

from app.main import create_app
from app.repositories.device_repository import InMemoryDeviceRepository


def test_health_and_openapi_expose_eight_operations() -> None:
    client = TestClient(create_app(InMemoryDeviceRepository()))

    assert client.get("/health").json() == {"status": "ok"}
    paths = client.get("/openapi.json").json()["paths"]
    assert sum(len(operations) for operations in paths.values()) == 8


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


def test_summary_probe_and_centralized_error_responses() -> None:
    client = TestClient(create_app(InMemoryDeviceRepository()))
    router = {
        "device_id": "RTR-101",
        "name": "Branch Router",
        "device_type": "router",
        "ip_address": "192.168.10.1",
        "status": "online",
    }
    switch = {
        "device_id": "SW-102",
        "name": "Floor Switch",
        "device_type": "switch",
        "ip_address": "192.168.10.2",
        "status": "online",
    }

    assert client.get("/devices/summary").json() == {
        "total_devices": 0,
        "online_count": 0,
        "offline_count": 0,
        "device_types": [],
    }
    assert client.post("/devices", json=router).status_code == 201
    assert client.post("/devices", json=switch).status_code == 201
    assert client.post("/devices", json=router).json() == {
        "detail": "Device 'RTR-101' already exists."
    }
    summary = client.get("/devices/summary").json()
    assert summary == {
        "total_devices": 2,
        "online_count": 2,
        "offline_count": 0,
        "device_types": ["router", "switch"],
    }

    probe = client.get("/devices/RTR-101/probe")
    assert probe.status_code == 200
    assert probe.json() == {
        "device_id": "RTR-101",
        "reachable": True,
        "simulated": True,
    }
    assert client.get("/devices/missing/probe").status_code == 404
    assert client.get("/devices/missing").json() == {
        "detail": "Device 'missing' not found."
    }
    assert client.patch(
        "/devices/RTR-101/status", json={"status": "unrecognized"}
    ).status_code == 422
    assert client.get("/devices/RTR-101").json()["status"] == "online"
    assert client.get("/alerts").json() == []

    client.patch("/devices/RTR-101/status", json={"status": "offline"})
    client.patch("/devices/RTR-101/status", json={"status": "offline"})
    assert client.get("/devices/summary").json()["offline_count"] == 1
    assert len(client.get("/alerts").json()) == 1
    assert client.get("/devices/RTR-101/probe").json()["simulated"] is True
    assert client.get("/devices/RTR-101").json()["status"] == "offline"
    assert len(client.get("/alerts").json()) == 1
