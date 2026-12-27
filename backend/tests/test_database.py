import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.regions.models import Region
from app.modules.sources.models import PolicyStatus, Source, UsageScope
from app.seed import PROVINCES, SOURCES, seed_reference_data


def test_models_match_migrations(migrated: Config) -> None:
    command.check(migrated)


async def test_every_candidate_source_is_disabled_and_unchecked(session: AsyncSession) -> None:
    codes = [code for code, _, _ in SOURCES]
    sources = (await session.scalars(select(Source).where(Source.code.in_(codes)))).all()
    assert len(sources) == len(SOURCES)
    for source in sources:
        assert source.enabled is False
        assert source.policy_status == PolicyStatus.NOT_CHECKED
        assert source.capabilities == []
        assert source.allowlisted_hosts == []


async def test_only_reviewed_open_data_is_enabled(session: AsyncSession) -> None:
    enabled = (await session.scalars(select(Source).where(Source.enabled))).all()
    open_data = [source for source in enabled if source.usage_scope == UsageScope.OPEN]
    assert [source.code for source in open_data] == ["ksoc-registrations"]
    assert all(source.policy_url and source.policy_checked_on for source in enabled)


async def test_unapproved_source_cannot_be_enabled(session: AsyncSession) -> None:
    with pytest.raises(IntegrityError, match="enabled_needs_approval"):
        await session.execute(update(Source).where(Source.code == "sponet").values(enabled=True))


async def test_reseeding_adds_nothing_and_keeps_decisions(session: AsyncSession) -> None:
    await session.execute(
        update(Source)
        .where(Source.code == "sponet")
        .values(policy_status=PolicyStatus.REJECTED, name="edited")
    )
    await seed_reference_data(session)
    session.expire_all()
    source = await session.scalar(select(Source).where(Source.code == "sponet"))
    assert source is not None
    assert (source.policy_status, source.name) == (PolicyStatus.REJECTED, "edited")
    assert await session.scalar(select(func.count()).select_from(Region)) == len(PROVINCES)
