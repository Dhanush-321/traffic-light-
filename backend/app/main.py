from fastapi import FastAPI

from app.health.router import router as health_router
from app.reports.router import router as reports_router
from app.tickets.router import router as tickets_router


def create_app() -> FastAPI:
    app = FastAPI(
        title="Smart Streetlight & Pole Breakage Alert API",
        version="0.1.0",
    )
    app.include_router(health_router)
    app.include_router(reports_router)
    app.include_router(tickets_router)
    return app


app = create_app()
