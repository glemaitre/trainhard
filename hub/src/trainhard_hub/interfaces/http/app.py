"""FastAPI application factory."""

from __future__ import annotations

import asyncio
import logging
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from trainhard_hub.common.config import DevelopmentDefaultsError, Settings
from trainhard_hub.domain.ingest.sync_state import interrupt_running_syncs
from trainhard_hub.infrastructure.database.migrations.unfinished import EmptyUpgradeError
from trainhard_hub.infrastructure.database.session import (
    SchemaRevisionError,
    check_schema_revision,
    get_engine,
    init_schema,
)
from trainhard_hub.interfaces.http.errors import register_exception_handlers
from trainhard_hub.interfaces.http.routers import analytics as analytics_router
from trainhard_hub.interfaces.http.routers import api_keys as api_keys_router
from trainhard_hub.interfaces.http.routers import athletes as athletes_router
from trainhard_hub.interfaces.http.routers import auth as auth_router
from trainhard_hub.interfaces.http.routers import invitations as invitations_router
from trainhard_hub.interfaces.http.routers import planned as planned_router
from trainhard_hub.interfaces.http.routers import polar as polar_router
from trainhard_hub.interfaces.http.routers import saved_routes as saved_routes_router
from trainhard_hub.interfaces.http.routers import sync as sync_router
from trainhard_hub.interfaces.http.routers import teams as teams_router
from trainhard_hub.interfaces.http.routers import users as users_router
from trainhard_hub.interfaces.http.routers import workouts as workouts_router

log = logging.getLogger(__name__)


class _StartupErrorMiddleware:
    """Send expected startup failure reasons without Starlette's formatted traceback."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async def send_reason(message: Message) -> None:
            # Starlette sends it inside the except block, so sys.exc_info() has the error.
            exc = sys.exc_info()[1]
            if message["type"] == "lifespan.startup.failed" and isinstance(
                exc, (DevelopmentDefaultsError, SchemaRevisionError)
            ):
                message = {**message, "message": str(exc)}
            await send(message)

        await self.app(scope, receive, send_reason if scope["type"] == "lifespan" else send)


def _configure_logging(settings: Settings) -> None:
    root = logging.getLogger()
    if root.handlers:
        return
    logging.basicConfig(
        level=logging.WARNING,
        format="%(levelname)s [%(name)s] %(message)s",
    )
    logging.getLogger("trainhard_hub").setLevel(settings.log_level)
    logging.getLogger("alembic.runtime.migration").setLevel(logging.INFO)


@asynccontextmanager
async def _lifespan(api: FastAPI) -> AsyncIterator[None]:
    settings = Settings.load()
    settings.require_no_development_defaults()
    _configure_logging(settings)
    if settings.env in {"local", "test"}:
        try:
            init_schema()
        except EmptyUpgradeError as exc:
            log.warning("%s The API is starting without applying it.", exc)
    else:
        check_schema_revision()
    get_engine()
    await asyncio.to_thread(interrupt_running_syncs)
    try:
        yield
    finally:
        await api.state.sync_registry.aclose()


def create_app() -> FastAPI:
    settings = Settings.load()
    api = FastAPI(title="trainhard", version="0.1.0", lifespan=_lifespan)
    api.state.sync_registry = sync_router.SyncRegistry()
    api.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors.allow_origins),
        allow_credentials=settings.cors.allow_credentials,
        allow_methods=list(settings.cors.allow_methods),
        allow_headers=list(settings.cors.allow_headers),
    )
    api.add_middleware(_StartupErrorMiddleware)
    register_exception_handlers(api)
    api.include_router(auth_router.router)
    api.include_router(users_router.router)
    api.include_router(api_keys_router.router)
    api.include_router(invitations_router.router)
    api.include_router(athletes_router.router)
    api.include_router(teams_router.router)
    api.include_router(polar_router.router)
    api.include_router(planned_router.router)
    api.include_router(saved_routes_router.router)
    api.include_router(sync_router.router)
    api.include_router(analytics_router.router)
    api.include_router(workouts_router.router)
    return api


app = create_app()


def serve(host: str = "127.0.0.1", port: int = 8000, reload: bool = False) -> None:
    import uvicorn

    uvicorn.run(
        "trainhard_hub.interfaces.http.app:app" if reload else app,
        host=host,
        port=port,
        reload=reload,
    )
