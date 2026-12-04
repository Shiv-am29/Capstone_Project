from typing import get_args

from app.config import LATEST_ALERT_LIMIT, REPEATED_ALERT_THRESHOLD
from app.models import (
    AlertAnalytics,
    DeviceAnalyticsResponse,
    DeviceCounts,
    DeviceType,
    TypeBreakdown,
)
from app.repositories.contracts import AnalyticsRepository, TypeStatusCount

KNOWN_DEVICE_TYPES: tuple[str, ...] = get_args(DeviceType)


def _breakdown_by_type(rows: list[TypeStatusCount]) -> list[TypeBreakdown]:
    """Pivot (type, status, count) rows into one entry per type.

    Every known device type is listed, even with no devices, so a chart keeps its
    shape; any other type found in the data follows in alphabetical order.
    """
    online: dict[str, int] = {}
    offline: dict[str, int] = {}
    totals: dict[str, int] = {}
    for row in rows:
        totals[row.device_type] = totals.get(row.device_type, 0) + row.devices
        if row.status == "online":
            online[row.device_type] = row.devices
        elif row.status == "offline":
            offline[row.device_type] = row.devices

    other_types = sorted(set(totals) - set(KNOWN_DEVICE_TYPES))
    return [
        TypeBreakdown(
            device_type=device_type,
            total=totals.get(device_type, 0),
            online=online.get(device_type, 0),
            offline=offline.get(device_type, 0),
        )
        for device_type in (*KNOWN_DEVICE_TYPES, *other_types)
    ]


class AnalyticsService:
    """Read-only device and alert analytics; it never changes a record."""

    def __init__(self, repository: AnalyticsRepository) -> None:
        self._repository = repository

    def device_analytics(self) -> DeviceAnalyticsResponse:
        totals = self._repository.count_devices()
        return DeviceAnalyticsResponse(
            devices=DeviceCounts(
                total=totals.total,
                online=totals.online,
                offline=totals.offline,
                offline_without_alerts=(
                    self._repository.count_offline_devices_without_alerts()
                ),
                needing_attention=self._repository.count_devices_needing_attention(
                    REPEATED_ALERT_THRESHOLD
                ),
                by_type=_breakdown_by_type(
                    self._repository.count_devices_by_type_and_status()
                ),
            ),
            alerts=AlertAnalytics(
                total=self._repository.count_alerts(),
                devices_without_alerts=self._repository.count_devices_without_alerts(),
                per_device=self._repository.alert_counts_by_device(min_alerts=1),
                repeated_devices=self._repository.alert_counts_by_device(
                    min_alerts=REPEATED_ALERT_THRESHOLD
                ),
                latest=self._repository.latest_alert_per_device(LATEST_ALERT_LIMIT),
            ),
        )
