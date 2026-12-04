"""Seed 15 repeatable demo devices into the live NetPulse SQLite database.

Run: python scripts/seed_devices.py (from any directory; it always seeds the
project's netpulse.db).

Safe to repeat: a demo device is skipped when a device with the same name, IP
address or device ID already exists. Existing records are never changed or deleted.
"""

import os
import sys
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if __name__ == "__main__":
    # The app's SQLite URL is relative to the working directory and is resolved as
    # soon as app.db.database is imported, so switch to the project root first: the
    # script then always seeds the project's netpulse.db, wherever it is started.
    os.chdir(PROJECT_ROOT)
if str(PROJECT_ROOT) not in sys.path:
    # Lets `python scripts/seed_devices.py` import the app package.
    sys.path.insert(0, str(PROJECT_ROOT))

from sqlalchemy import text  # noqa: E402

from app.db.database import get_session, init_db  # noqa: E402
from app.logging_config import configure_logging  # noqa: E402
from app.models import DeviceCreate  # noqa: E402
from app.repositories.sqlalchemy_device_repository import (  # noqa: E402
    SQLAlchemyDeviceRepository,
)
from app.services.device_service import DeviceService  # noqa: E402

# POST /devices takes a caller-supplied device_id and status, so each demo row gets
# a stable ID (type prefix + 60x, matching the 60 in its IP address).
# device_id, name, device_type, ip_address, status
_DEMO_ROWS = (
    ("RTR-601", "Cisco-Core-Router-01", "router", "192.168.60.11", "online"),
    ("RTR-602", "Branch-Router-02", "router", "192.168.60.12", "offline"),
    ("RTR-603", "Office-Router-03", "router", "192.168.60.13", "online"),
    ("RTR-604", "Edge-Router-04", "router", "192.168.60.14", "online"),
    ("RTR-605", "Lab-Router-05", "router", "192.168.60.15", "offline"),
    ("SW-601", "Cisco-Edge-Switch-01", "switch", "10.20.60.21", "online"),
    ("SW-602", "Floor-Switch-02", "switch", "10.20.60.22", "online"),
    ("SW-603", "Branch-Switch-03", "switch", "10.20.60.23", "offline"),
    ("SW-604", "Lab-Switch-04", "switch", "10.20.60.24", "online"),
    ("SW-605", "Access-Switch-05", "switch", "10.20.60.25", "online"),
    ("SRV-601", "App-Server-01", "server", "172.16.60.31", "online"),
    ("SRV-602", "Database-Server-02", "server", "172.16.60.32", "online"),
    ("SRV-603", "Backup-Server-03", "server", "172.16.60.33", "offline"),
    ("SRV-604", "File-Server-04", "server", "172.16.60.34", "online"),
    ("SRV-605", "Monitoring-Server-05", "server", "172.16.60.35", "online"),
)
DEMO_DEVICES = tuple(
    DeviceCreate(
        device_id=device_id,
        name=name,
        device_type=device_type,
        ip_address=ip_address,
        status=status,
    )
    for device_id, name, device_type, ip_address, status in _DEMO_ROWS
)


@dataclass(frozen=True)
class SeedResult:
    inserted: tuple[DeviceCreate, ...]
    skipped: tuple[DeviceCreate, ...]


def seed_devices(service: DeviceService) -> SeedResult:
    """Register the demo devices that are not already present.

    Devices are registered through the service, so they follow the same rules as
    POST /devices. Offline demo devices are created offline, which (as in the API)
    creates no alert. The caller owns the transaction.
    """
    existing = service.list_devices()
    names = {device.name for device in existing}
    addresses = {device.ip_address for device in existing}
    device_ids = {device.device_id for device in existing}

    inserted: list[DeviceCreate] = []
    skipped: list[DeviceCreate] = []
    for demo in DEMO_DEVICES:
        if (
            demo.name in names
            or demo.ip_address in addresses
            or demo.device_id in device_ids
        ):
            skipped.append(demo)
            continue
        service.register(demo)
        names.add(demo.name)
        addresses.add(demo.ip_address)
        device_ids.add(demo.device_id)
        inserted.append(demo)
    return SeedResult(tuple(inserted), tuple(skipped))


def main() -> None:
    configure_logging("WARNING")  # keep the console to the report below
    init_db()  # creates missing tables only; existing data is untouched

    with contextmanager(get_session)() as session:  # one commit, rollback on error
        # On a new database SQLite also lists a "temp" schema, so pick the main file.
        database_file = next(
            row.file
            for row in session.execute(text("PRAGMA database_list"))
            if row.name == "main"
        )
        print(f"Seeding demo devices into {database_file}")
        result = seed_devices(DeviceService(SQLAlchemyDeviceRepository(session)))

    for device in result.inserted:
        print(f"  inserted  {device.device_id:<8} {device.name}")
    for device in result.skipped:
        print(f"  skipped   {device.device_id:<8} {device.name} (already present)")
    print(f"Done: {len(result.inserted)} inserted, {len(result.skipped)} skipped.")


if __name__ == "__main__":
    main()
