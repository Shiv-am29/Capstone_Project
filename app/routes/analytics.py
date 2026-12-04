from typing import Annotated

from fastapi import APIRouter, Depends

from app.dependencies import get_analytics_service
from app.models import DeviceAnalyticsResponse
from app.services.analytics_service import AnalyticsService

router = APIRouter()
AnalyticsDep = Annotated[AnalyticsService, Depends(get_analytics_service)]


@router.get("/analytics/devices", response_model=DeviceAnalyticsResponse)
def device_analytics(service: AnalyticsDep) -> DeviceAnalyticsResponse:
    """Device health and alert analytics, computed by the database.

    Read-only: it counts devices by type and status, counts alerts per device with
    joins, lists the devices with repeated alerts, and returns each device's newest
    alert. Devices with no alerts and an empty database are valid.
    """
    return service.device_analytics()
