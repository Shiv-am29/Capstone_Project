from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.db.database import init_db
from app.logging_config import configure_logging
from app.middleware.request_id import request_id_middleware
from app.routes.analytics import router as analytics_router
from app.routes.devices import router
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
)

logger = structlog.get_logger("netpulse.errors")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    init_db()
    yield


def create_app() -> FastAPI:
    configure_logging()
    app = FastAPI(
        title="NetPulse",
        description="SQLite-backed network device monitoring API",
        lifespan=lifespan,
    )

    @app.exception_handler(DeviceAlreadyExistsError)
    async def device_already_exists_handler(
        request: Request, exc: DeviceAlreadyExistsError
    ) -> JSONResponse:
        logger.warning(
            "domain_error", error_type=type(exc).__name__, device_id=str(exc)
        )
        return JSONResponse(
            status_code=409,
            content={"detail": f"Device '{exc}' already exists."},
        )

    @app.exception_handler(DeviceNotFoundError)
    async def device_not_found_handler(
        request: Request, exc: DeviceNotFoundError
    ) -> JSONResponse:
        logger.warning(
            "domain_error", error_type=type(exc).__name__, device_id=str(exc)
        )
        return JSONResponse(
            status_code=404,
            content={"detail": f"Device '{exc}' not found."},
        )

    app.middleware("http")(request_id_middleware)
    app.include_router(router)
    app.include_router(analytics_router)
    return app


app = create_app()
