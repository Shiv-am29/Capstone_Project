from dataclasses import dataclass
from typing import Protocol

from app.models import (
    AlertResponse,
    DeviceAlertCount,
    DeviceCreate,
    DeviceResponse,
    DeviceStatus,
    DeviceType,
    LatestAlert,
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


@dataclass(frozen=True)
class StatusCounts:
    total: int
    online: int
    offline: int


@dataclass(frozen=True)
class TypeStatusCount:
    device_type: str
    status: str
    devices: int


class AnalyticsRepository(Protocol):
    """Read-only questions about devices and their alerts. Nothing here writes."""

    def count_devices(self) -> StatusCounts: ...

    def count_devices_by_type_and_status(self) -> list[TypeStatusCount]: ...

    def count_offline_devices_without_alerts(self) -> int: ...

    def count_devices_needing_attention(self, min_repeated_alerts: int) -> int: ...

    def count_alerts(self) -> int: ...

    def count_devices_without_alerts(self) -> int: ...

    def alert_counts_by_device(self, min_alerts: int = 1) -> list[DeviceAlertCount]:
        """Devices with at least `min_alerts` alerts, most alerts first."""
        ...

    def latest_alert_per_device(self, limit: int) -> list[LatestAlert]:
        """The newest alert of each device, newest first."""
        ...
