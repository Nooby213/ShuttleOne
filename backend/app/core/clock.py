from datetime import date, datetime
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import Depends

KST = ZoneInfo("Asia/Seoul")


def kst_today() -> date:
    return datetime.now(KST).date()


# A dependency, so tests can pin the date that statuses are derived from.
TodayDep = Annotated[date, Depends(kst_today)]
