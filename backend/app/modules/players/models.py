from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, one_of


class AthleteCategory(StrEnum):
    PLAYER = "PLAYER"
    COACH = "COACH"


class AthleteStatistic(Base):
    """How many people one source counted. Never a person, and never added up across sources."""

    __tablename__ = "athlete_statistics"
    __table_args__ = (
        UniqueConstraint("source_id", "sport", "category", "year", "region_label"),
        CheckConstraint(one_of("category", AthleteCategory), name="category_valid"),
        CheckConstraint(
            "male_count >= 0 AND female_count >= 0 AND person_count = male_count + female_count",
            name="counts_add_up",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    source_id: Mapped[UUID] = mapped_column(ForeignKey("sources.id"))
    # The newest release that contained this row.
    release_id: Mapped[UUID] = mapped_column(ForeignKey("dataset_releases.id"))
    sport: Mapped[str] = mapped_column(String(40))
    category: Mapped[str] = mapped_column(String(20))
    year: Mapped[int]
    # As the source wrote it. Two labels can share a region: Gwangju and Jeonnam merged in 2026.
    region_label: Mapped[str] = mapped_column(String(40))
    region_id: Mapped[UUID | None] = mapped_column(ForeignKey("regions.id"))
    male_count: Mapped[int]
    female_count: Mapped[int]
    person_count: Mapped[int]
