from fastapi import APIRouter
from sqlalchemy import select

from app.core.database import SessionDep
from app.modules.regions.models import Region
from app.modules.regions.schemas import RegionList, RegionRead

router = APIRouter(prefix="/regions", tags=["regions"])


@router.get("", summary="시·도 목록")
async def list_regions(session: SessionDep) -> RegionList:
    statement = (
        select(Region).where(Region.parent_id.is_(None)).order_by(Region.sort_order, Region.code)
    )
    regions = await session.scalars(statement)
    return RegionList(items=[RegionRead.model_validate(region) for region in regions])
