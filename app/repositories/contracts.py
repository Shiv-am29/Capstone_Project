from dataclasses import dataclass
from typing import Protocol

from app.models import (
    AlertResponse,
    DeviceCreate,
    DeviceResponse,
    DeviceStatus,
    DeviceType,
)


@dataclass(frozen=True)
class DeviceQuery:
    """Filters and page window for listing devices.

    `search` is a case-insensitive text match on name, device ID or IP address.
    A `limit` of None means no upper bound.
    """

    status: DeviceStatus | None = None
    device_type: DeviceType | None = None
    search: str | None = None
    limit: int | None = None
    offset: int = 0


class DuplicateDeviceError(Exception):
    """add_device found a stored device with the same ID."""


class DeviceRepository(Protocol):
    def add_device(self, device: DeviceCreate) -> DeviceResponse:
        """Store a new device; raise DuplicateDeviceError if its ID is taken."""
        ...

    def list_devices(self) -> list[DeviceResponse]: ...

    def find_devices(self, query: DeviceQuery) -> list[DeviceResponse]:
        """Matching devices sorted by device_id, then paged by offset/limit."""
        ...

    def get_device(self, device_id: str) -> DeviceResponse | None: ...

    def update_status(
        self, device_id: str, status: DeviceStatus
    ) -> DeviceResponse | None: ...

    def save_alert(self, alert: AlertResponse) -> None: ...

    def list_alerts(self) -> list[AlertResponse]: ...
