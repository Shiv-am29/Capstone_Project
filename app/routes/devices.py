from typing import Annotated

import structlog
from fastapi import APIRouter, Depends, status
from fastapi.concurrency import run_in_threadpool

from app.dependencies import get_device_service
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
logger = structlog.get_logger("netpulse.routes")
ServiceDep = Annotated[DeviceService, Depends(get_device_service)]


@router.post(
    "/devices",
    response_model=DeviceResponse,
    status_code=status.HTTP_201_CREATED,
    responses={409: {"description": "A device with this ID already exists."}},
)
def register_device(device: DeviceCreate, service: ServiceDep) -> DeviceResponse:
    logger.info("device_registration_requested", device_id=device.device_id)
    return service.register(device)


@router.get("/devices", response_model=list[DeviceResponse])
def list_devices(service: ServiceDep) -> list[DeviceResponse]:
    return service.list_devices()


@router.get("/devices/summary", response_model=DeviceSummary)
def get_device_summary(service: ServiceDep) -> DeviceSummary:
    return service.get_device_summary()


@router.get(
    "/devices/{device_id}",
    response_model=DeviceResponse,
    responses={404: {"description": "Device not found."}},
)
def get_device(device_id: str, service: ServiceDep) -> DeviceResponse:
    return service.get_device(device_id)


@router.get(
    "/devices/{device_id}/probe",
    response_model=DeviceProbeResponse,
    responses={404: {"description": "Device not found."}},
)
async def probe_device(
    device_id: str, service: ServiceDep
) -> DeviceProbeResponse:
    # The database lookup is blocking; keep it off the event loop.
    await run_in_threadpool(service.get_device, device_id)
    return DeviceProbeResponse(**await simulate_device_probe(device_id))


@router.patch(
    "/devices/{device_id}/status",
    response_model=DeviceResponse,
    responses={404: {"description": "Device not found."}},
)
def update_device_status(
    device_id: str, update: StatusUpdate, service: ServiceDep
) -> DeviceResponse:
    return service.update_status(device_id, update.status)


@router.get("/alerts", response_model=list[AlertResponse])
def list_alerts(service: ServiceDep) -> list[AlertResponse]:
    return service.list_alerts()


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
