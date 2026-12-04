from fastapi import Depends
from sqlalchemy.orm import Session

from app.config import SecuritySettings, get_security_settings
from app.db.database import get_session
from app.repositories.analytics_repository import SQLAlchemyAnalyticsRepository
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.repositories.sqlalchemy_user_repository import SQLAlchemyUserRepository
from app.services.analytics_service import AnalyticsService
from app.services.auth_service import AuthService
from app.services.device_service import DeviceService


def get_device_service(
    session: Session = Depends(get_session, scope="function"),
) -> DeviceService:
    """One session, repository and service per request."""
    return DeviceService(SQLAlchemyDeviceRepository(session))


def get_analytics_service(
    session: Session = Depends(get_session, scope="function"),
) -> AnalyticsService:
    """Read-only analytics on the request's session."""
    return AnalyticsService(SQLAlchemyAnalyticsRepository(session))


def get_auth_service(
    session: Session = Depends(get_session, scope="function"),
    settings: SecuritySettings = Depends(get_security_settings),
) -> AuthService:
    """Authentication on the request's session; shares it with the data service."""
    return AuthService(SQLAlchemyUserRepository(session), settings)
