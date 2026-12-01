import pytest

from app.models import DeviceCreate
from app.repositories.device_repository import InMemoryDeviceRepository
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
    DeviceService,
)


@pytest.fixture
def service() -> DeviceService:
    return DeviceService(InMemoryDeviceRepository())


def device(device_id: str = "RTR-101", status: str = "online") -> DeviceCreate:
    return DeviceCreate(
        device_id=device_id,
        name="Branch Router",
        device_type="router",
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
