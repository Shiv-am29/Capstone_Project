import structlog

from app.config import DEFAULT_PAGE_SIZE
from app.events import create_offline_alert
from app.models import (
    AlertResponse,
    DeviceCreate,
    DeviceResponse,
    DeviceStatus,
    DeviceSummary,
    DeviceType,
)
from app.repositories.contracts import (
    DeviceQuery,
    DeviceRepository,
    DuplicateDeviceError,
)

logger = structlog.get_logger("netpulse.services")


class DeviceAlreadyExistsError(Exception):
    pass


class DeviceNotFoundError(Exception):
    pass


class DeviceService:
    def __init__(self, repository: DeviceRepository) -> None:
        self._repository = repository

    def register(self, device: DeviceCreate) -> DeviceResponse:
        if self._repository.get_device(device.device_id) is not None:
            raise DeviceAlreadyExistsError(device.device_id)
        try:
            registered = self._repository.add_device(device)
        except DuplicateDeviceError:
            # A concurrent request registered the same ID after the check above.
            raise DeviceAlreadyExistsError(device.device_id) from None
        logger.info("device_registered", device_id=registered.device_id)
        return registered

    def list_devices(
        self,
        status: DeviceStatus | None = None,
        device_type: DeviceType | None = None,
        search: str | None = None,
        limit: int | None = None,
        offset: int | None = None,
    ) -> list[DeviceResponse]:
        """Matches sorted by device_id. No limit and no offset returns all matches;
        an offset without a limit returns DEFAULT_PAGE_SIZE devices."""
        if limit is None and offset is not None:
            limit = DEFAULT_PAGE_SIZE
        return self._repository.find_devices(
            DeviceQuery(
                status=status,
                device_type=device_type,
                search=(search or "").strip() or None,
                limit=limit,
                offset=offset or 0,
            )
        )

    def get(self, device_id: str) -> DeviceResponse:
        return self.get_device(device_id)

    def get_device(self, device_id: str) -> DeviceResponse:
        device = self._repository.get_device(device_id)
        if device is None:
            raise DeviceNotFoundError(device_id)
        return device

    def get_device_summary(self) -> DeviceSummary:
        devices = self._repository.list_devices()
        status_counts = {"online": 0, "offline": 0}
        device_types: set[str] = set()
        statuses = [device.status for device in devices]
        types = [device.device_type for device in devices]

        for device_status in statuses:
            status_counts[device_status] += 1
        device_types.update(types)

        return DeviceSummary(
            total_devices=len(devices),
            online_count=status_counts["online"],
            offline_count=status_counts["offline"],
            device_types=sorted(device_types),
        )

    def update_status(
        self, device_id: str, status: DeviceStatus
    ) -> DeviceResponse:
        existing = self._repository.get_device(device_id)
        if existing is None:
            raise DeviceNotFoundError(device_id)

        updated = self._repository.update_status(device_id, status)
        if updated is None:
            raise DeviceNotFoundError(device_id)
        if existing.status != updated.status:
            logger.info(
                "device_status_changed",
                device_id=device_id,
                previous_status=existing.status,
                new_status=updated.status,
            )
        if existing.status == "online" and updated.status == "offline":
            create_offline_alert(self._repository, device_id)
            logger.info("offline_alert_created", device_id=device_id)
        return updated

    def list_alerts(self) -> list[AlertResponse]:
        return self._repository.list_alerts()
