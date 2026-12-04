import asyncio
from collections.abc import Iterator

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.config import DEFAULT_PAGE_SIZE
from app.models import DeviceCreate
from app.repositories.contracts import DuplicateDeviceError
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
    name: str = "Branch Router",
    ip_address: str = "192.168.10.1",
) -> DeviceCreate:
    return DeviceCreate(
        device_id=device_id,
        name=name,
        device_type=device_type,
        ip_address=ip_address,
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


def test_in_memory_repository_rejects_a_taken_id_without_overwriting() -> None:
    repository = InMemoryDeviceRepository()
    repository.add_device(device())

    with pytest.raises(DuplicateDeviceError):
        repository.add_device(device(name="Other Router"))

    stored = repository.get_device("RTR-101")
    assert stored is not None and stored.name == "Branch Router"


def test_sqlalchemy_repository_reports_an_id_stored_by_another_session(
    session_factory: sessionmaker[Session],
) -> None:
    """The database, not the service's pre-check, is the last line of defence."""
    with session_factory() as first, session_factory() as second:
        SQLAlchemyDeviceRepository(first).add_device(device())
        first.commit()

        with pytest.raises(DuplicateDeviceError):
            SQLAlchemyDeviceRepository(second).add_device(device(name="Other Router"))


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


def register_inventory(service: DeviceService) -> None:
    """Registered out of order so sorting by device_id is observable."""
    for device_id, status, device_type, name, ip_address in (
        ("SW-102", "online", "switch", "Floor-Switch", "10.20.60.22"),
        ("RTR-101", "online", "router", "Cisco-Core-Router", "192.168.60.11"),
        ("SRV-301", "offline", "server", "Backup_Server-100%", "172.16.60.33"),
        ("RTR-102", "offline", "router", "Branch-Router", "192.168.60.12"),
    ):
        service.register(device(device_id, status, device_type, name, ip_address))


def listed_ids(service: DeviceService, **filters) -> list[str]:
    return [found.device_id for found in service.list_devices(**filters)]


def test_list_devices_returns_all_sorted_by_device_id(service: DeviceService) -> None:
    register_inventory(service)

    assert listed_ids(service) == ["RTR-101", "RTR-102", "SRV-301", "SW-102"]
    assert listed_ids(service, search="  ") == listed_ids(service)


def test_list_devices_filters_by_status_type_and_search(
    service: DeviceService,
) -> None:
    register_inventory(service)

    assert listed_ids(service, status="offline") == ["RTR-102", "SRV-301"]
    assert listed_ids(service, device_type="router") == ["RTR-101", "RTR-102"]
    assert listed_ids(service, status="offline", device_type="router") == ["RTR-102"]
    assert listed_ids(service, search="CISCO") == ["RTR-101"]
    assert listed_ids(service, search="172.16.60") == ["SRV-301"]
    assert listed_ids(service, search="sw-") == ["SW-102"]
    assert listed_ids(service, search="router", status="online") == ["RTR-101"]
    assert listed_ids(service, search="no-such-device") == []


def test_search_treats_like_wildcards_literally(service: DeviceService) -> None:
    register_inventory(service)

    assert listed_ids(service, search="%") == ["SRV-301"]
    assert listed_ids(service, search="_") == ["SRV-301"]


def test_list_devices_pagination_and_default_page_size(
    service: DeviceService,
) -> None:
    total = DEFAULT_PAGE_SIZE + 5
    for number in range(1, total + 1):
        service.register(
            device(
                f"D-{number:03d}",
                name=f"Device {number}",
                ip_address=f"10.0.0.{number}",
            )
        )
    ids = [f"D-{number:03d}" for number in range(1, total + 1)]

    assert listed_ids(service) == ids
    assert listed_ids(service, limit=5, offset=5) == ids[5:10]
    assert listed_ids(service, limit=5) == ids[:5]
    assert listed_ids(service, offset=0) == ids[:DEFAULT_PAGE_SIZE]
    assert listed_ids(service, offset=DEFAULT_PAGE_SIZE) == ids[DEFAULT_PAGE_SIZE:]
    assert listed_ids(service, limit=5, offset=total) == []


def test_simulated_device_probe_returns_expected_result() -> None:
    assert asyncio.run(simulate_device_probe("RTR-101")) == {
        "device_id": "RTR-101",
        "reachable": True,
        "simulated": True,
    }
