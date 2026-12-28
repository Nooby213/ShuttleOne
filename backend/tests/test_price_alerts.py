"""Target prices: what reaches one, and that nothing is reported twice."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import DataMode, Settings
from app.core.database import get_session
from app.main import create_app
from app.modules.products.models import Listing, Offer, Product
from tests.test_products import Market, app_client, run_mania, run_market

HOUR = timedelta(hours=1)
# Bare rackets at this shop, which does not state the weight.
BARE = {"weight_class": None, "grip_size": None, "pack": None, "strung": False}


class Site:
    """One shop whose price can change, and the target prices set on it."""

    def __init__(self, session: AsyncSession, client: AsyncClient) -> None:
        self.session, self.client = session, client
        self.market = Market()
        self.now = datetime.now(UTC) - 48 * HOUR

    async def collect(self, price: int, *, sold_out: bool = False) -> None:
        self.now += HOUR
        title = "요넥스 아스트록스 88D 프로 배드민턴라켓 화이트"
        self.market.products["1"] = self.market.product(title, price, sold_out)
        run = await run_market(self.session, self.market, self.now)
        assert run.status == "SUCCEEDED"
        self.session.expire_all()

    async def set_target(self, price: int, **options: Any) -> Any:
        product_id = await self.session.scalar(select(Product.id))
        body = {"product_id": str(product_id), "target_price": price, **BARE, **options}
        response = await self.client.put("/price-alerts", json=body)
        self.session.expire_all()
        return response

    async def alert(self) -> dict[str, Any]:
        items: list[dict[str, Any]] = (await self.client.get("/price-alerts")).json()["items"]
        assert len(items) == 1
        count = (await self.client.get("/price-alerts/unseen")).json()["count"]
        assert count == int(items[0]["hit"] is not None)
        return items[0]

    async def take_hit(self) -> int | None:
        """The price of the waiting notification, which is then marked as seen."""
        hit = (await self.alert())["hit"]
        if hit is None:
            return None
        response = await self.client.post(f"/price-alerts/hits/{hit['id']}/seen")
        assert response.status_code == 204
        assert (await self.alert())["hit"] is None
        total: int = hit["total"]
        return total


@pytest.fixture
async def site(settings: Settings, session: AsyncSession) -> AsyncIterator[Site]:
    app = create_app(settings.model_copy(update={"data_mode": DataMode.LIVE, "local_admin": True}))
    app.dependency_overrides[get_session] = lambda: session
    async with AsyncClient(
        transport=ASGITransport(app),
        base_url="http://localhost/api/v1",
        headers={"X-ShuttleOne-Admin": "1"},
    ) as client:
        site = Site(session, client)
        await site.collect(200_000)
        yield site


async def test_a_target_is_reported_once_and_again_only_when_it_gets_cheaper(site: Site) -> None:
    alert = (await site.set_target(180_000)).json()
    assert (alert["best"]["total"], alert["hit"], alert["sold"]) == (200_000, None, True)

    await site.collect(181_000)
    assert await site.take_hit() is None
    await site.collect(180_000)
    assert await site.take_hit() == 180_000
    await site.collect(180_000)
    assert await site.take_hit() is None
    await site.collect(170_000)
    assert await site.take_hit() == 170_000
    # Still under the target, but no better than what was reported.
    await site.collect(175_000)
    assert await site.take_hit() is None
    # Over the target and back is news again.
    await site.collect(200_000)
    await site.collect(175_000)
    assert await site.take_hit() == 175_000


async def test_a_sold_out_price_does_not_count_until_it_can_be_bought(site: Site) -> None:
    await site.set_target(180_000)
    await site.collect(170_000, sold_out=True)
    assert (await site.alert())["best"] is None
    assert await site.take_hit() is None
    await site.collect(170_000)
    assert await site.take_hit() == 170_000


async def test_other_options_and_other_shops_options_do_not_reach_a_target(site: Site) -> None:
    await run_mania(site.session, site.now)  # 3U at 190,000 and 4U sold out
    site.session.expire_all()
    # The same racket with a string costs more and is another choice.
    assert (await site.set_target(195_000)).json()["hit"] is None
    assert (await site.set_target(195_000, weight_class="5U")).status_code == 404
    reached = (await site.set_target(195_000, weight_class="3U")).json()
    assert (reached["hit"]["shop"], reached["hit"]["total"]) == ("배드민턴매니아", 190_000)


async def test_unknown_shipping_and_old_prices_do_not_reach_a_target(site: Site) -> None:
    listing = (await site.session.scalars(select(Listing))).one()
    listing.free_shipping_from = None
    await site.session.flush()
    site.session.expire_all()
    assert (await site.set_target(300_000)).json()["best"] is None

    listing = (await site.session.scalars(select(Listing))).one()
    listing.free_shipping_from = 0
    for offer in await site.session.scalars(select(Offer)):
        offer.observed_at = datetime.now(UTC) - timedelta(days=8)
    await site.session.flush()
    site.session.expire_all()
    assert (await site.set_target(299_000)).json()["hit"] is None


async def test_a_target_can_be_changed_and_deleted(site: Site) -> None:
    first = (await site.set_target(210_000)).json()
    assert first["hit"]["total"] == 200_000
    # Saving the same target again is not news.
    assert (await site.set_target(210_000)).json()["hit"]["id"] == first["hit"]["id"]
    # The notification no longer holds for a lower target.
    lower = (await site.set_target(150_000)).json()
    assert (lower["id"], lower["hit"]) == (first["id"], None)
    for price in (0, -1, 10_000_001):
        assert (await site.set_target(price)).status_code == 422
    for _ in range(2):
        assert (await site.client.delete(f"/price-alerts/{first['id']}")).status_code == 204
    assert (await site.client.get("/price-alerts")).json()["items"] == []


async def test_a_product_nobody_sells_any_more_keeps_its_target(site: Site) -> None:
    await site.set_target(180_000)
    # The shop now sells another model on the same page.
    title = "요넥스 나노플레어 700 배드민턴라켓"
    site.market.products = {"1": site.market.product(title, 100_000)}
    site.now += HOUR
    await run_market(site.session, site.market, site.now)
    site.session.expire_all()
    alert = await site.alert()
    assert (alert["sold"], alert["best"], alert["hit"]) == (False, None, None)


async def test_targets_exist_only_for_the_owner(
    site: Site, settings: Settings, session: AsyncSession
) -> None:
    await site.set_target(180_000)
    async with app_client(settings, session) as client:  # local management is off
        assert (await client.get("/price-alerts")).status_code == 404
    response = await site.client.get("/price-alerts", headers={"X-ShuttleOne-Admin": "0"})
    assert response.status_code == 403
    # Targets on real products stay out of demo mode.
    demo = create_app(settings.model_copy(update={"local_admin": True}))
    demo.dependency_overrides[get_session] = lambda: session
    async with AsyncClient(
        transport=ASGITransport(demo),
        base_url="http://localhost/api/v1",
        headers=site.client.headers,
    ) as client:
        assert (await client.get("/price-alerts")).json()["items"] == []
