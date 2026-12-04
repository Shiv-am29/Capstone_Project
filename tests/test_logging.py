import json
import logging
import re

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.logging_config import LOGGER_NAME, configure_logging, redact_sensitive
from app.middleware.request_id import REQUEST_ID_HEADER

DEVICE = {
    "device_id": "RTR-201",
    "name": "Branch Router",
    "device_type": "router",
    "ip_address": "192.168.10.21",
    "status": "online",
}


def read_events(capsys: pytest.CaptureFixture[str]) -> list[dict]:
    out = capsys.readouterr().out
    return [json.loads(line) for line in out.splitlines() if line.startswith("{")]


def test_configure_logging_is_idempotent() -> None:
    configure_logging()
    configure_logging()
    logger = logging.getLogger(LOGGER_NAME)
    assert len(logger.handlers) == 1
    assert logger.level == logging.INFO
    assert logger.propagate is False


def test_request_id_is_generated_supplied_or_replaced(client: TestClient) -> None:
    generated = client.get("/health").headers[REQUEST_ID_HEADER]
    assert re.fullmatch(r"[0-9a-f]{32}", generated)

    supplied = client.get("/health", headers={REQUEST_ID_HEADER: "lab-trace-101"})
    assert supplied.headers[REQUEST_ID_HEADER] == "lab-trace-101"

    for bad in ("bad id!", "x" * 65, "a;b", "<script>"):
        replaced = client.get("/health", headers={REQUEST_ID_HEADER: bad})
        assert re.fullmatch(r"[0-9a-f]{32}", replaced.headers[REQUEST_ID_HEADER])


def test_workflow_events_share_request_id(
    client: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    assert client.post("/devices", json=DEVICE).status_code == 201
    capsys.readouterr()

    response = client.patch(
        "/devices/RTR-201/status",
        json={"status": "offline"},
        headers={REQUEST_ID_HEADER: "lab-trace-201"},
    )
    assert response.headers[REQUEST_ID_HEADER] == "lab-trace-201"

    events = {e["event"]: e for e in read_events(capsys)}
    assert {"device_status_changed", "offline_alert_created", "request_completed"} <= set(
        events
    )
    for event in events.values():
        assert event["request_id"] == "lab-trace-201"
        assert event["timestamp"]
    assert events["device_status_changed"]["level"] == "info"
    assert events["device_status_changed"]["device_id"] == "RTR-201"
    completed = events["request_completed"]
    assert completed["method"] == "PATCH"
    assert completed["path"] == "/devices/{device_id}/status"
    assert completed["status_code"] == 200
    assert completed["duration_ms"] >= 0


def test_registration_events_and_single_persisted_alert(
    client: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    assert client.post("/devices", json=DEVICE).status_code == 201
    names = [e["event"] for e in read_events(capsys)]
    assert names == [
        "device_registration_requested",
        "device_registered",
        "request_completed",
    ]

    for _ in range(2):
        client.patch("/devices/RTR-201/status", json={"status": "offline"})
    events = read_events(capsys)
    assert [e["event"] for e in events].count("offline_alert_created") == 1
    assert [e["event"] for e in events].count("device_status_changed") == 1
    assert len(client.get("/alerts").json()) == 1


def test_handled_errors_log_one_warning_without_query_or_body(
    client: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    response = client.get(
        "/devices/unknown-404?token=DEMO-DO-NOT-USE",
        headers={REQUEST_ID_HEADER: "lab-trace-301"},
    )
    assert response.status_code == 404
    assert response.json() == {"detail": "Device 'unknown-404' not found."}

    events = read_events(capsys)
    warnings = [e for e in events if e["level"] == "warning"]
    assert len(warnings) == 1
    assert warnings[0]["error_type"] == "DeviceNotFoundError"
    assert warnings[0]["device_id"] == "unknown-404"
    assert warnings[0]["request_id"] == "lab-trace-301"
    completed = [e for e in events if e["event"] == "request_completed"]
    assert len(completed) == 1 and completed[0]["status_code"] == 404
    assert completed[0]["path"] == "/devices/{device_id}"
    assert "DEMO-DO-NOT-USE" not in json.dumps(events)

    assert client.post("/devices", json=DEVICE).status_code == 201
    capsys.readouterr()
    assert client.post("/devices", json=DEVICE).status_code == 409
    conflict = [e for e in read_events(capsys) if e["level"] == "warning"]
    assert len(conflict) == 1
    assert conflict[0]["error_type"] == "DeviceAlreadyExistsError"


def test_unexpected_error_logs_error_once_and_reraises(
    app: FastAPI, capsys: pytest.CaptureFixture[str]
) -> None:
    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("internal failure")

    client = TestClient(app, raise_server_exceptions=False)
    assert client.get("/boom").status_code == 500

    events = read_events(capsys)
    errors = [e for e in events if e["level"] == "error"]
    assert len(errors) == 1
    assert errors[0]["error_type"] == "RuntimeError"
    assert "Traceback" in errors[0]["exception"]
    completed = [e for e in events if e["event"] == "request_completed"]
    assert len(completed) == 1 and completed[0]["status_code"] == 500


def test_redaction_masks_sensitive_fields_in_rendered_json(
    capsys: pytest.CaptureFixture[str],
) -> None:
    import structlog

    configure_logging()
    structlog.get_logger("netpulse.demo").info(
        "redaction_demo",
        token="DEMO-DO-NOT-USE",
        Authorization="Bearer DEMO-DO-NOT-USE",
        device_id="RTR-TEST",
    )
    out = capsys.readouterr().out
    assert "DEMO-DO-NOT-USE" not in out
    event = json.loads(out.splitlines()[-1])
    assert event["token"] == "***"
    assert event["Authorization"] == "***"
    assert event["device_id"] == "RTR-TEST"


def test_redaction_covers_the_field_names_authentication_adds() -> None:
    names = [
        "access_token",
        "refresh_token",
        "hashed_password",
        "password_hash",
        "jwt_secret_key",
        "client_secret",
        "Cookie",
        "Set-Cookie",
    ]

    result = redact_sensitive(None, "info", {name: "DEMO-DO-NOT-USE" for name in names})

    assert result == {name: "***" for name in names}


def test_redaction_processor_is_exact_and_case_insensitive() -> None:
    result = redact_sensitive(
        None,
        "info",
        {"PASSWORD": "x", "api_key": "x", "secret": "x", "token_count": 3, "device_id": "R"},
    )
    assert result == {
        "PASSWORD": "***",
        "api_key": "***",
        "secret": "***",
        "token_count": 3,
        "device_id": "R",
    }
