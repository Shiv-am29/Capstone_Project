from fastapi import APIRouter, Request, status

from app.models import (
    AlertResponse,
    DeviceCreate,
    DeviceProbeResponse,
    DeviceResponse,
    DeviceSummary,
    StatusUpdate,
)
from app.services.device_service import DeviceService
from app.services.probe import simulate_device_probe

router = APIRouter()


def _service(request: Request) -> DeviceService:
    return request.app.state.device_service


@router.post(
    "/devices",
    response_model=DeviceResponse,
    status_code=status.HTTP_201_CREATED,
    responses={409: {"description": "A device with this ID already exists."}},
)
def register_device(device: DeviceCreate, request: Request) -> DeviceResponse:
    return _service(request).register(device)


@router.get("/devices", response_model=list[DeviceResponse])
def list_devices(request: Request) -> list[DeviceResponse]:
    return _service(request).list_devices()


@router.get("/devices/summary", response_model=DeviceSummary)
def get_device_summary(request: Request) -> DeviceSummary:
    return _service(request).get_device_summary()


@router.get(
    "/devices/{device_id}",
    response_model=DeviceResponse,
    responses={404: {"description": "Device not found."}},
)
def get_device(device_id: str, request: Request) -> DeviceResponse:
    return _service(request).get_device(device_id)


@router.get(
    "/devices/{device_id}/probe",
    response_model=DeviceProbeResponse,
    responses={404: {"description": "Device not found."}},
)
async def probe_device(
    device_id: str, request: Request
) -> DeviceProbeResponse:
    _service(request).get_device(device_id)
    return DeviceProbeResponse(**await simulate_device_probe(device_id))


@router.patch(
    "/devices/{device_id}/status",
    response_model=DeviceResponse,
    responses={404: {"description": "Device not found."}},
)
def update_device_status(
    device_id: str, update: StatusUpdate, request: Request
) -> DeviceResponse:
    return _service(request).update_status(device_id, update.status)


@router.get("/alerts", response_model=list[AlertResponse])
def list_alerts(request: Request) -> list[AlertResponse]:
    return _service(request).list_alerts()


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
