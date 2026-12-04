from fastapi.testclient import TestClient


def test_health_and_openapi_expose_eight_operations(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}
    paths = client.get("/openapi.json").json()["paths"]
    assert sum(len(operations) for operations in paths.values()) == 8


def test_device_lifecycle_and_offline_alert(client: TestClient) -> None:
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


def test_invalid_ipv4_and_missing_device_return_errors(client: TestClient) -> None:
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


def test_summary_probe_and_centralized_error_responses(client: TestClient) -> None:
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


def register(
    client: TestClient,
    device_id: str,
    name: str,
    device_type: str,
    ip_address: str,
    status: str,
) -> None:
    response = client.post(
        "/devices",
        json={
            "device_id": device_id,
            "name": name,
            "device_type": device_type,
            "ip_address": ip_address,
            "status": status,
        },
    )
    assert response.status_code == 201


def test_list_devices_filters_and_pagination(client: TestClient) -> None:
    register(client, "SW-101", "Cisco-Edge-Switch", "switch", "10.20.60.21", "online")
    register(client, "RTR-103", "Office-Router", "router", "192.168.60.13", "offline")
    register(client, "RTR-101", "Cisco-Core-Router", "router", "192.168.60.11", "online")
    register(client, "RTR-102", "Branch-Router", "router", "192.168.60.12", "offline")

    def ids(query: str) -> list[str]:
        response = client.get(f"/devices{query}")
        assert response.status_code == 200
        return [device["device_id"] for device in response.json()]

    assert ids("") == ["RTR-101", "RTR-102", "RTR-103", "SW-101"]
    assert ids("?status=offline") == ["RTR-102", "RTR-103"]
    assert ids("?device_type=switch") == ["SW-101"]
    assert ids("?search=cisco") == ["RTR-101", "SW-101"]
    assert ids("?search=cisco&device_type=router&status=online") == ["RTR-101"]
    assert ids("?limit=2&offset=1") == ["RTR-102", "RTR-103"]
    assert ids("?limit=1") == ["RTR-101"]
    assert ids("?offset=3") == ["SW-101"]
    assert ids("?limit=100&offset=4") == []
    assert client.get("/devices?limit=1").json() == [
        {
            "device_id": "RTR-101",
            "name": "Cisco-Core-Router",
            "device_type": "router",
            "ip_address": "192.168.60.11",
            "status": "online",
        }
    ]


def test_list_devices_rejects_invalid_query_values(client: TestClient) -> None:
    for query in (
        "limit=0",
        "limit=101",
        "offset=-1",
        "limit=abc",
        "status=unknown",
        "device_type=firewall",
        "search=" + "x" * 101,
    ):
        response = client.get(
            f"/devices?{query}", headers={"X-Request-ID": "lab-trace-422"}
        )
        assert response.status_code == 422, query
        assert response.headers["X-Request-ID"] == "lab-trace-422"
