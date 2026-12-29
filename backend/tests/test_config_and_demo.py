from datetime import date
from pathlib import Path

import pytest
from pydantic import PostgresDsn, ValidationError

from app.core.config import DataMode, Environment, Settings
from app.demo.generator import generate_dataset
from app.modules.tournaments.models import RegistrationStatus, TournamentStatus
from app.seed import PROVINCES

FIXTURE = Path(__file__).parents[2] / "fixtures" / "synthetic" / "tournaments.json"


def test_production_refuses_demo_data() -> None:
    url = PostgresDsn("postgresql+psycopg://localhost/db")
    with pytest.raises(ValidationError, match="demo data"):
        Settings(environment=Environment.PRODUCTION, data_mode=DataMode.DEMO, database_url=url)
    Settings(environment=Environment.PRODUCTION, data_mode=DataMode.LIVE, database_url=url)


def test_admin_without_login_stays_local() -> None:
    url = PostgresDsn("postgresql+psycopg://localhost/db")
    with pytest.raises(ValidationError, match="local_admin"):
        Settings(environment=Environment.STAGING, local_admin=True, database_url=url)


def test_private_server_belongs_to_the_owner() -> None:
    url = PostgresDsn("postgresql+psycopg://localhost/db")
    assert Settings(environment=Environment.PRIVATE, local_admin=True, database_url=url).owner_only
    for shared in (Environment.STAGING, Environment.PRODUCTION):
        settings = Settings(environment=shared, data_mode=DataMode.LIVE, database_url=url)
        assert not settings.owner_only


def test_database_address_of_a_host_gets_the_driver(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(
        "SHUTTLEONE_DATABASE_URL", "postgresql://me:p%40ss@db.test/x?sslmode=require"
    )
    settings = Settings(_env_file=None)
    assert str(settings.database_url) == "postgresql+psycopg://me:p%40ss@db.test/x?sslmode=require"


def test_committed_fixture_matches_generator() -> None:
    dataset = generate_dataset(20261227, date(2026, 12, 27))
    assert FIXTURE.read_text("utf-8") == dataset.model_dump_json(indent=2) + "\n"


def test_demo_covers_every_region_and_status() -> None:
    tournaments = generate_dataset(1, date(2027, 3, 1)).tournaments
    assert {t.region_code for t in tournaments} == {code for code, _, _ in PROVINCES}
    assert {t.status for t in tournaments} == set(TournamentStatus) - {"UNKNOWN"}
    assert {t.registration_status for t in tournaments} == set(RegistrationStatus)
