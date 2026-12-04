from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.auth import get_current_user
from app.config import get_cors_origins, get_security_settings
from app.db.database import init_db
from app.error_handlers import register_error_handlers
from app.logging_config import configure_logging
from app.middleware.request_id import REQUEST_ID_HEADER, request_id_middleware
from app.middleware.security_headers import SecurityHeadersMiddleware
from app.routes.analytics import router as analytics_router
from app.routes.auth import router as auth_router
from app.routes.devices import router as devices_router
from app.routes.health import router as health_router

UNAUTHENTICATED = {401: {"description": "Missing, invalid or expired access token."}}


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    init_db()
    # Resolve the security settings at start-up: a missing signing key is generated now
    # and a weak or malformed setting stops the server here, not at the first login.
    get_security_settings()
    yield


def create_app() -> FastAPI:
    configure_logging()
    app = FastAPI(
        title="NetPulse",
        description="SQLite-backed network device monitoring API",
        lifespan=lifespan,
    )

    register_error_handlers(app)

    # Middleware added last runs first. Order, outermost to innermost: security headers,
    # request ID and logging, CORS, then the routes.
    app.add_middleware(
        CORSMiddleware,
        # Only the real front-end origins, never "*".
        allow_origins=list(get_cors_origins()),
        # The token travels in the Authorization header; no cookies are involved.
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH"],
        allow_headers=["Authorization", "Content-Type", REQUEST_ID_HEADER],
        expose_headers=[REQUEST_ID_HEADER],
        max_age=600,
    )
    app.middleware("http")(request_id_middleware)
    app.add_middleware(SecurityHeadersMiddleware)

    # Public: health checks and login. Everything else needs a signed-in user.
    app.include_router(health_router)
    app.include_router(auth_router)
    signed_in = [Depends(get_current_user)]
    app.include_router(devices_router, dependencies=signed_in, responses=UNAUTHENTICATED)
    app.include_router(analytics_router, dependencies=signed_in, responses=UNAUTHENTICATED)
    return app


app = create_app()
