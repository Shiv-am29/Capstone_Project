from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

import scripts.seed_devices as seed_script
from app.db.database import init_db, session_dependency
from app.models import AlertResponse, DeviceCreate, DeviceResponse
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.services.device_service import DeviceService
from scripts.seed_devices import DEMO_DEVICES, seed_devices

ORIGINAL = DeviceCreate(
    device_id="95d48e3c-7846-4f48-bc14-ca1bba899a3b",
    name="Cisco-Core-Router",
    device_type="router",
    ip_address="192.168.10.2",
    status="online",
)


def register(session_factory: sessionmaker[Session], *devices: DeviceCreate) -> None:
    with session_factory() as session:
        service = DeviceService(SQLAlchemyDeviceRepository(session))
        for device in devices:
            service.register(device)
        session.commit()


def run_seed(session_factory: sessionmaker[Session]) -> tuple[int, int]:
    with session_factory() as session:
        result = seed_devices(DeviceService(SQLAlchemyDeviceRepository(session)))
        session.commit()
    return len(result.inserted), len(result.skipped)


def stored(
    session_factory: sessionmaker[Session],
) -> tuple[list[DeviceResponse], list[AlertResponse]]:
    with session_factory() as session:
        service = DeviceService(SQLAlchemyDeviceRepository(session))
        return service.list_devices(), service.list_alerts()


def test_demo_dataset_has_fifteen_unique_rows() -> None:
    assert len(DEMO_DEVICES) == 15
    for attribute in ("device_id", "name", "ip_address"):
        assert len({getattr(device, attribute) for device in DEMO_DEVICES}) == 15
    assert [d.status for d in DEMO_DEVICES].count("offline") == 4
    for device_type in ("router", "switch", "server"):
        assert [d.device_type for d in DEMO_DEVICES].count(device_type) == 5


def test_seed_is_idempotent_and_preserves_the_original_device(
    session_factory: sessionmaker[Session],
) -> None:
    register(session_factory, ORIGINAL)

    assert run_seed(session_factory) == (15, 0)
    assert run_seed(session_factory) == (0, 15)

    devices, alerts = stored(session_factory)
    assert len(devices) == 16
    assert devices[0].model_dump() == ORIGINAL.model_dump()
    assert [d.status for d in devices].count("online") == 12
    assert [d.status for d in devices].count("offline") == 4
    assert alerts == []


def test_seed_skips_devices_already_present_by_name_or_ip_address(
    session_factory: sessionmaker[Session],
) -> None:
    by_name = DeviceCreate(
        device_id="LEGACY-1",
        name="Lab-Router-05",
        device_type="router",
        ip_address="10.9.9.1",
        status="online",
    )
    by_ip = DeviceCreate(
        device_id="LEGACY-2",
        name="Legacy Server",
        device_type="server",
        ip_address="172.16.60.35",
        status="offline",
    )
    register(session_factory, by_name, by_ip)

    assert run_seed(session_factory) == (13, 2)

    devices = {d.device_id: d for d in stored(session_factory)[0]}
    assert len(devices) == 15
    assert devices["LEGACY-1"].model_dump() == by_name.model_dump()
    assert devices["LEGACY-2"].model_dump() == by_ip.model_dump()


def test_main_seeds_a_brand_new_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # The first run of a new install: neither the file nor its tables exist yet.
    database = tmp_path / "fresh.db"
    fresh = create_engine(f"sqlite:///{database}")
    monkeypatch.setattr(seed_script, "configure_logging", lambda level: None)
    monkeypatch.setattr(seed_script, "init_db", lambda: init_db(fresh))
    monkeypatch.setattr(
        seed_script, "get_session", session_dependency(lambda: Session(fresh))
    )

    seed_script.main()
    first = capsys.readouterr().out
    seed_script.main()
    second = capsys.readouterr().out
    fresh.dispose()

    assert f"Seeding demo devices into {database}" in first
    assert "Done: 15 inserted, 0 skipped." in first
    assert "Done: 0 inserted, 15 skipped." in second
