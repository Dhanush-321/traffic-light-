from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.clustering.router import router as clusters_router
from app.config import Settings, get_settings
from app.health.router import router as health_router
from app.reports.router import router as reports_router
from app.telemetry.router import router as telemetry_router
from app.tickets.router import router as tickets_router


def create_app(settings: Settings | None = None) -> FastAPI:
    app_settings = settings or get_settings()
    app = FastAPI(
        title="Smart Streetlight & Pole Breakage Alert API",
        version="0.1.0",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=app_settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=["Content-Type", "X-Staff-Key"],
    )
    app.include_router(health_router)
    app.include_router(reports_router)
    app.include_router(tickets_router)
    app.include_router(clusters_router)
    app.include_router(telemetry_router)
    return app


app = create_app()
