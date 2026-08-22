"""FastAPI application factory."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from trainhard.infrastructure.database.session import get_engine
from trainhard.interfaces.http.errors import register_exception_handlers
from trainhard.interfaces.http.routers import analytics as analytics_router
from trainhard.interfaces.http.routers import athletes as athletes_router
from trainhard.interfaces.http.routers import auth as auth_router
from trainhard.interfaces.http.routers import invitations as invitations_router
from trainhard.interfaces.http.routers import planned as planned_router
from trainhard.interfaces.http.routers import sync as sync_router
from trainhard.interfaces.http.routers import users as users_router
from trainhard.interfaces.http.routers import workouts as workouts_router


def create_app() -> FastAPI:
    api = FastAPI(title="trainhard", version="0.1.0")
    api.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["*"],
    )
    register_exception_handlers(api)
    api.include_router(auth_router.router)
    api.include_router(users_router.router)
    api.include_router(invitations_router.router)
    api.include_router(athletes_router.router)
    api.include_router(planned_router.router)
    api.include_router(sync_router.router)
    api.include_router(analytics_router.router)
    api.include_router(workouts_router.router)

    @api.on_event("startup")
    def _warm_engine() -> None:
        get_engine()

    return api


app = create_app()


def serve(host: str = "127.0.0.1", port: int = 8000, reload: bool = False) -> None:
    import uvicorn

    uvicorn.run(
        "trainhard.interfaces.http.app:app" if reload else app,
        host=host,
        port=port,
        reload=reload,
    )
