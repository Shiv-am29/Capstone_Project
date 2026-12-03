import asyncio
from collections.abc import Iterator

import pytest

from app.models import DeviceCreate
from app.repositories.device_repository import InMemoryDeviceRepository
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
    DeviceService,
)
from app.services.probe import simulate_device_probe


@pytest.fixture(params=["in-memory", "sqlite"])
def service(request: pytest.FixtureRequest) -> Iterator[DeviceService]:
    """Run the business rules against both repository implementations."""
    if request.param == "in-memory":
        yield DeviceService(InMemoryDeviceRepository())
        return
    session_factory = request.getfixturevalue("session_factory")
    with session_factory() as session:
        yield DeviceService(SQLAlchemyDeviceRepository(session))


def device(
    device_id: str = "RTR-101",
    status: str = "online",
    device_type: str = "router",
) -> DeviceCreate:
    return DeviceCreate(
        device_id=device_id,
        name="Branch Router",
        device_type=device_type,
        ip_address="192.168.10.1",
        status=status,
    )


def test_register_device(service: DeviceService) -> None:
    created = service.register(device())

    assert created.device_id == "RTR-101"
    assert created.status == "online"
    assert service.get("RTR-101") == created


def test_duplicate_registration_raises_error(service: DeviceService) -> None:
    service.register(device())

    with pytest.raises(DeviceAlreadyExistsError):
        service.register(device())


def test_missing_device_raises_error(service: DeviceService) -> None:
    with pytest.raises(DeviceNotFoundError):
        service.get("missing")


def test_initial_offline_registration_does_not_create_alert(
    service: DeviceService,
) -> None:
    service.register(device(status="offline"))

    assert service.list_alerts() == []


def test_online_to_offline_creates_one_alert(service: DeviceService) -> None:
    service.register(device())

    updated = service.update_status("RTR-101", "offline")
    alerts = service.list_alerts()

    assert updated.status == "offline"
    assert len(alerts) == 1
    assert alerts[0].device_id == "RTR-101"
    assert alerts[0].timestamp.tzinfo is not None


def test_repeated_offline_status_creates_no_second_alert(
    service: DeviceService,
) -> None:
    service.register(device())

    service.update_status("RTR-101", "offline")
    service.update_status("RTR-101", "offline")

    assert len(service.list_alerts()) == 1


def test_empty_device_summary(service: DeviceService) -> None:
    assert service.get_device_summary().model_dump() == {
        "total_devices": 0,
        "online_count": 0,
        "offline_count": 0,
        "device_types": [],
    }


def test_populated_summary_counts_statuses_and_sorts_unique_types(
    service: DeviceService,
) -> None:
    service.register(device(device_id="RTR-101", device_type="router"))
    service.register(device(device_id="SW-102", device_type="switch"))
    service.register(
        device(device_id="RTR-103", status="offline", device_type="router")
    )

    assert service.get_device_summary().model_dump() == {
        "total_devices": 3,
        "online_count": 2,
        "offline_count": 1,
        "device_types": ["router", "switch"],
    }


def test_simulated_device_probe_returns_expected_result() -> None:
    assert asyncio.run(simulate_device_probe("RTR-101")) == {
        "device_id": "RTR-101",
        "reachable": True,
        "simulated": True,
    }
