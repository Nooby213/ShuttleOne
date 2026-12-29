from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import create_engine
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.modules.admin.manual_routes import router as manual_router
from app.modules.admin.routes import router as admin_router
from app.modules.clubs.routes import router as clubs_router
from app.modules.draws.routes import router as draws_router
from app.modules.players.routes import router as players_router
from app.modules.products.alert_routes import router as price_alerts_router
from app.modules.products.routes import router as products_router
from app.modules.regions.routes import router as regions_router
from app.modules.system.routes import router as system_router
from app.modules.tournaments.routes import router as tournaments_router


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)
    engine = create_engine(str(settings.database_url))

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await engine.dispose()

    app = FastAPI(
        title="ShuttleOne API",
        version="0.1.0",
        lifespan=lifespan,
        openapi_url="/api/v1/openapi.json",
        docs_url="/api/v1/docs",
        redoc_url=None,
    )
    app.state.session_factory = async_sessionmaker(engine, expire_on_commit=False)
    app.dependency_overrides[get_settings] = lambda: settings
    register_error_handlers(app)

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["GET"]
        )
    app.add_middleware(RequestContextMiddleware)  # added last, so it wraps everything

    api = APIRouter(prefix="/api/v1")
    api.include_router(system_router)
    api.include_router(regions_router)
    api.include_router(tournaments_router)
    api.include_router(draws_router)
    api.include_router(products_router)
    api.include_router(players_router)
    if settings.local_admin:
        api.include_router(admin_router)
        api.include_router(manual_router)
        api.include_router(price_alerts_router)
        api.include_router(clubs_router)
    app.include_router(api)
    return app
