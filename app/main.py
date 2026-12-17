from fastapi import FastAPI

from app.routers import auth_router, health_router


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    application = FastAPI(title="SlotSafe", version="0.1.0")
    application.include_router(health_router)
    application.include_router(auth_router)
    return application


app = create_app()
