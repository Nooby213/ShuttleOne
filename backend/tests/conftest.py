import os
from collections.abc import AsyncIterator

import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import create_engine
from app.main import create_app
from app.seed import seed_reference_data


@pytest.fixture(scope="session")
def settings() -> Settings:
    """The suite drops every table, so it only runs against a database whose name ends in _test."""
    url = os.environ.get(
        "SHUTTLEONE_TEST_DATABASE_URL",
        "postgresql+psycopg://shuttleone:local-development-only@localhost:5432/shuttleone_test",
    )
    if not (make_url(url).database or "").endswith("_test"):
        pytest.exit("SHUTTLEONE_TEST_DATABASE_URL must name a database ending in _test", 2)
    os.environ["SHUTTLEONE_DATABASE_URL"] = url
    os.environ["SHUTTLEONE_ENVIRONMENT"] = "test"
    os.environ["SHUTTLEONE_DATA_MODE"] = "demo"  # whatever the developer has in .env
    get_settings.cache_clear()
    return get_settings()


@pytest.fixture(scope="session")
def migrated(settings: Settings) -> Config:
    config = Config("alembic.ini")
    command.downgrade(config, "base")  # clears what an earlier run left behind
    command.upgrade(config, "head")
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    return config


@pytest.fixture(scope="session")
async def engine(settings: Settings, migrated: Config) -> AsyncIterator[AsyncEngine]:
    engine = create_engine(str(settings.database_url))
    async with AsyncSession(engine) as session:
        await seed_reference_data(session)
    yield engine
    await engine.dispose()


@pytest.fixture
async def session(engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    """A session whose work, commits included, is rolled back after the test."""
    async with engine.connect() as connection:
        transaction = await connection.begin()
        async with AsyncSession(
            connection, join_transaction_mode="create_savepoint", expire_on_commit=False
        ) as session:
            yield session
        await transaction.rollback()


@pytest.fixture
async def client(settings: Settings, engine: AsyncEngine) -> AsyncIterator[AsyncClient]:
    app = create_app(settings)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app), base_url="http://test") as client,
    ):
        yield client
