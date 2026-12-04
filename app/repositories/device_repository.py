from app.models import AlertResponse, DeviceCreate, DeviceResponse, DeviceStatus
from app.repositories.contracts import (
    DeviceQuery,
    DeviceRepository,
    DuplicateDeviceError,
)


class InMemoryDeviceRepository:
    def __init__(self) -> None:
        self._devices: dict[str, DeviceResponse] = {}
        self._alerts: list[AlertResponse] = []

    def add_device(self, device: DeviceCreate) -> DeviceResponse:
        if device.device_id in self._devices:
            raise DuplicateDeviceError(device.device_id)
        stored = DeviceResponse.model_validate(device.model_dump())
        self._devices[stored.device_id] = stored
        return stored.model_copy(deep=True)

    def list_devices(self) -> list[DeviceResponse]:
        return [device.model_copy(deep=True) for device in self._devices.values()]

    def find_devices(self, query: DeviceQuery) -> list[DeviceResponse]:
        needle = query.search.lower() if query.search else None
        matches = [
            device
            for device in self._devices.values()
            if (query.status is None or device.status == query.status)
            and (query.device_type is None or device.device_type == query.device_type)
            and (
                needle is None
                or any(
                    needle in value.lower()
                    for value in (device.name, device.device_id, device.ip_address)
                )
            )
        ]
        matches.sort(key=lambda device: device.device_id)
        end = None if query.limit is None else query.offset + query.limit
        return [device.model_copy(deep=True) for device in matches[query.offset : end]]

    def get_device(self, device_id: str) -> DeviceResponse | None:
        device = self._devices.get(device_id)
        return device.model_copy(deep=True) if device is not None else None

    def update_status(
        self, device_id: str, status: DeviceStatus
    ) -> DeviceResponse | None:
        device = self._devices.get(device_id)
        if device is None:
            return None
        updated = device.model_copy(update={"status": status}, deep=True)
        self._devices[device_id] = updated
        return updated.model_copy(deep=True)

    def save_alert(self, alert: AlertResponse) -> None:
        self._alerts.append(alert.model_copy(deep=True))

    def list_alerts(self) -> list[AlertResponse]:
        return [alert.model_copy(deep=True) for alert in self._alerts]
