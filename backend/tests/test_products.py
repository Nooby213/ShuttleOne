"""Shop collectors, matching and price comparison, against invented pages."""

import json
from collections.abc import AsyncIterator, Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.collectors import badmintonmania, badmintonmarket
from app.collectors.http import SourceClient
from app.collectors.shops import Shop, collect_shop, sellable
from app.collectors.synthetic import ensure_synthetic_sources
from app.core.config import DataMode, Environment, Settings
from app.core.database import get_session
from app.demo.prices import load_prices
from app.main import create_app
from app.modules.products.matching import identify, read_query
from app.modules.products.models import Listing, Offer, PricePoint, Product
from app.modules.sources.models import CollectionRun

NOW = datetime(2026, 12, 27, 3, tzinfo=UTC)
DAY = timedelta(days=1)


async def no_sleep(_: float) -> None:
    pass


def counts(run: CollectionRun) -> tuple[str, int, int, int, int]:
    return run.status, run.created, run.updated, run.unchanged, run.failed


class Market:
    """A MakeShop store: products by ID, each with mixed options."""

    host = "www.badmintonmarket.co.kr"
    shop = badmintonmarket.SHOP

    def __init__(self) -> None:
        self.products: dict[str, dict[str, Any]] = {
            "1": self.product("요넥스 아스트록스 88D 프로 배드민턴라켓 화이트", 200_000),
        }
        self.read: list[str] = []
        self.broken: set[str] = set()
        self.status = 200

    @staticmethod
    def product(title: str, price: int, sold_out: bool = False) -> dict[str, Any]:
        return {"title": title, "price": price, "sold_out": sold_out}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        query = dict(request.url.params)
        if request.url.path.endswith("shopbrand.html"):
            return httpx.Response(200, text=self.list(query["xcode"]))
        self.read.append(query["branduid"])
        if query["branduid"] in self.broken:
            return httpx.Response(200, text="<p>점검 중</p>")
        return httpx.Response(self.status, text=self.page(self.products[query["branduid"]]))

    def list(self, category: str) -> str:
        products = self.products if category == "005" else {}
        entries = "".join(
            f"<li><a href='/shop/shopdetail.html?branduid={key}&xcode=005'><div class='name'>"
            f"{item['title']}</div><div class='price'><span class='normal'>{item['price']:,}</span>"
            f"{'품절' if item['sold_out'] else ''}</div></a></li>"
            for key, item in products.items()
        )
        advert = "<ul class='prd_list'><li><a href='?branduid=999'>추천</a></li></ul>"
        return (
            f"{advert}<div class='detail_area'>총 <strong>{len(products)}</strong>"
            f"<ul class='prd_list'>{entries}</ul></div>"
        )

    def page(self, item: dict[str, Any]) -> str:
        stock = "OutOfStock" if item["sold_out"] else "InStock"
        data = {
            "@type": "Product",
            "name": item["title"],
            "brand": {"name": "요넥스"},
            "offers": {
                "price": item["price"],
                "availability": f"https://schema.org/{stock}",
            },
        }
        rows = [
            ("선택,라켓만구매,해당없음", -30_000, "SALE"),
            ("선택 안함,라켓만구매,해당없음", 0, "SALE"),
            ("선택 안함,BG80,24lbs", 15_000, "SOLDOUT"),
            ("선택 안함,BG80,25lbs", 18_000, "SALE"),
            ("선택 안함,BG66,25lbs", 1_000, "HIDE"),
        ]
        table = ",".join(
            f"{i}:{{adminuser:'x',opt_id:'1',opt_name:'보상판매',opt_mandatory:'Y',sto_id:'{i}',"
            f"opt_ids:'1,2,3',opt_values:'{values}',sto_price:'{price}',sto_state:'{state}'}}"
            for i, (values, price, state) in enumerate(rows)
        )
        return (
            f"<script type='application/ld+json'>{json.dumps(data)}</script><form name='form1'>"
            "<div class='price'><span class='consumer'>300,000원</span></div><table>"
            "<tbody class='prd_infomation'><tr><th>배송비</th>"
            "<td>결제 금액 기준 5만원이상 무료배송</td></tr></tbody></table>"
            "<select opt_id='1' label='보상판매'></select>"
            "<select opt_id='2' label='스트링'></select>"
            "<select opt_id='3' label='텐션'></select></form>"
            f"<script>\nvar optionJsonData = {{basic:{{0:{{{table}}}}}}};\nvar x = 1;</script>"
        )


def mania(request: httpx.Request) -> httpx.Response:
    if request.url.path.endswith("list.html"):
        racket = request.url.params["cate_no"] == "101"
        entry = (
            "<li id='anchorBoxId_5'><div class='description' ec-data-price='190000'>"
            "<div class='name'><a>"
            "상품명 : 요넥스 아스트록스88D PRO 선수용 배드민턴라켓</a></div></div></li>"
        )
        return httpx.Response(
            200, text=f"<p>총 {int(racket)} 개의 상품이 있습니다.</p>{entry if racket else ''}"
        )
    rows = [("3U", "줄없이 라켓만", 190_000, "T"), ("4U", "줄없이 라켓만", 195_000, "F")]
    rows.append(("3U", "줄작업 희망 (추가옵션 1번.2번 필수선택)", 190_000, "T"))
    stock = {
        str(number): {
            "option_name_original": ["제품선택", "스트링(줄) 작업여부"],
            "option_value_orginal": [f"아스트록스 88D 프로 ({weight})", string],
            "option_price": price,
            "is_selling": selling,
            "is_display": "T",
        }
        for number, (weight, string, price, selling) in enumerate(rows)
    }
    data = {
        "@type": "ProductGroup",
        "name": "요넥스 아스트록스88D PRO 선수용 배드민턴라켓",
        "hasVariant": [{"brand": {"name": "YONEX"}}],
    }
    literal = json.dumps(json.dumps(stock))[1:-1]
    return httpx.Response(
        200,
        text=f"<script type='application/ld+json'>{json.dumps(data)}</script>"
        "<strong id='span_product_price_text'>190,000원</strong>"
        "<span class='delv_price_B'><strong>3,000원</strong> (50,000원 이상 구매 시 무료)</span>"
        f"<script>var option_stock_data = '{literal}';</script>",
    )


async def run(
    session: AsyncSession,
    handler: Callable[[httpx.Request], httpx.Response],
    shop: Shop,
    host: str,
    now: datetime = NOW,
    **options: Any,
) -> CollectionRun:
    web = SourceClient([host], sleep=no_sleep, transport=httpx.MockTransport(handler))
    return await collect_shop(session, shop, web, sleep=no_sleep, now=now, **options)


async def run_market(
    session: AsyncSession, site: Market, now: datetime = NOW, **options: Any
) -> CollectionRun:
    return await run(session, site, site.shop, site.host, now, **options)


async def run_mania(session: AsyncSession, now: datetime = NOW) -> CollectionRun:
    return await run(session, mania, badmintonmania.SHOP, "www.badmintonmania.co.kr", now)


async def offers(session: AsyncSession) -> list[Offer]:
    return list(await session.scalars(select(Offer).order_by(Offer.price)))


async def test_options_are_reduced_to_what_can_be_compared(session: AsyncSession) -> None:
    assert counts(await run_market(session, Market())) == ("SUCCEEDED", 1, 0, 0, 0)
    # No trade-in price, no hidden string, and the strung racket that is not sold out.
    assert [(o.price, o.strung, o.in_stock, o.option_label) for o in await offers(session)] == [
        (200_000, False, True, ""),
        (218_000, True, True, ""),
    ]
    listing = (await session.scalars(select(Listing))).one()
    assert (listing.shipping_fee, listing.free_shipping_from) == (None, 50_000)
    assert listing.list_price == 300_000


def mania_page(product: str, table: dict[str, Any]) -> bytes:
    data = json.dumps({"@type": "Product", "name": "요넥스 가상 370 (4U/5U)"})
    literal = json.dumps(json.dumps(table))[1:-1]
    return (
        f"<script type='application/ld+json'>{data}</script>"
        "<strong id='span_product_price_text'>100,000원</strong>"
        f"{product}<script>var option_stock_data = '{literal}';</script>"
    ).encode()


def select_box(kind: str, title: str, values: dict[str, str]) -> str:
    options = "".join(f"<option value='{key}'>{value}</option>" for key, value in values.items())
    return f"<select product_type='{kind}' option_title='{title}'>{options}</select>"


def test_older_pages_price_each_choice_separately() -> None:
    row = {"is_display": "T", "is_selling": "T"}
    choices = {
        "제품선택": {"1": "가상 370 (4U)", "2": "가상 370 (5U) (+5,000원)"},
        "스트링(줄) 종류": {"3": "작업안함 - 라켓만발송", "4": "BG67 (+7,900원)"},
        "그립 추가옵션": {"5": "추가안함", "6": "오버그립 (+1,000원)"},
    }
    added = {"2": "5000.00", "4": "7900.00", "6": "1000.00"}
    table = {str(n): {**row, "option_price": added.get(str(n), "0.00")} for n in range(1, 7)}
    table["1"]["is_selling"] = "F"
    page = "".join(select_box("product_option", *choice) for choice in choices.items())
    found = sellable(badmintonmania.parse_product(mania_page(page, table)).options, "RACKET")
    assert {key: (option.price, option.in_stock) for key, option in found.items()} == {
        ("가상 370 (4U)", False): (100_000, False),
        ("가상 370 (5U)", False): (105_000, True),
    }


def test_a_string_sold_as_a_second_product_leaves_a_bare_racket() -> None:
    page = select_box("addproduct_option", "스트링(줄) 종류", {"9": "스트링없이 라켓만발송"})
    options = badmintonmania.parse_product(mania_page(page, {})).options
    assert list(sellable(options, "RACKET")) == [("", False)]


def test_gifts_extras_and_trade_ins_are_not_rackets() -> None:
    def row(kind: str, name: str, values: str, prices: str, mandatory: str = "Y") -> str:
        return (
            f"{{adminuser:'x',opt_type:'{kind}',opt_id:'1',opt_name:'{name}',"
            f"opt_value:'{values}',opt_price:'{prices}',opt_mandatory:'{mandatory}'}}"
        )

    grips = ",".join(f"그립 {number}" for number in range(100))
    free = ",".join(["0"] * 100)
    rows = [
        row("SELECT", "라켓선택", "가상 9,반값 보상판매", "0,-50000"),
        row("SELECT", "사은품 그립 1", grips, free),
        row("SELECT", "그립선택", grips, free),
        row("SELECT", "거트장력", grips, free),
        row("ADDITION", "양말 추가구매", "양말", "3000", "Y"),
    ]
    table = ",".join(f"{number}:{entry}" for number, entry in enumerate(rows))
    page = f"<script>\nvar optionJsonData = {{basic:{{0:{{{table}}}}}}};\n</script>"
    options = badmintonmarket._options(page, 100_000, True)
    assert {key: one.price for key, one in sellable(options, "RACKET").items()} == {
        ("가상 9", None): 100_000
    }


async def test_the_history_only_grows_when_something_changed(session: AsyncSession) -> None:
    site = Market()
    await run_market(session, site)
    assert counts(await run_market(session, site, NOW + DAY)) == ("SUCCEEDED", 0, 0, 1, 0)
    assert await session.scalar(select(func.count()).select_from(PricePoint)) == 2
    assert {o.observed_at for o in await offers(session)} == {NOW + DAY}

    site.products["1"]["price"] = 180_000
    # A changed price in the list is reason enough to read a page that was read an hour ago.
    later = NOW + DAY + timedelta(hours=1)
    assert counts(await run_market(session, site, later)) == ("SUCCEEDED", 0, 1, 0, 0)
    prices = await session.scalars(select(PricePoint.price).order_by(PricePoint.price))
    assert list(prices) == [180_000, 198_000, 200_000, 218_000]


async def test_pages_are_read_only_when_needed_and_up_to_a_limit(session: AsyncSession) -> None:
    site = Market()
    site.products |= {str(n): Market.product(f"요넥스 가상 {n}", 90_000) for n in range(2, 5)}
    assert (await run_market(session, site, max_pages=3)).created == 3
    assert (await run_market(session, site, max_pages=3)).created == 1
    site.read.clear()
    assert counts(await run_market(session, site)) == ("SUCCEEDED", 0, 0, 0, 0)
    assert site.read == []


async def test_a_broken_page_or_a_struggling_shop_keeps_the_known_prices(
    session: AsyncSession,
) -> None:
    site = Market()
    site.products["2"] = Market.product("요넥스 가상 2", 90_000)
    await run_market(session, site)
    site.broken = {"2"}
    assert counts(await run_market(session, site, NOW + DAY)) == ("PARTIAL", 0, 0, 1, 1)
    site.status, site.broken = 503, set()
    site.read.clear()
    assert (await run_market(session, site, NOW + 2 * DAY)).status == "FAILED"
    assert len(site.read) == 3
    assert len(await offers(session)) == 4


async def test_products_that_leave_the_list_are_hidden_but_a_short_list_is_refused(
    session: AsyncSession,
) -> None:
    site = Market()
    site.products |= {str(n): Market.product(f"요넥스 가상 {n}", 90_000) for n in range(2, 5)}
    await run_market(session, site)
    del site.products["4"]
    await run_market(session, site)
    gone = select(func.count()).where(Listing.delisted_at.is_not(None))
    assert await session.scalar(gone) == 1
    site.products = {"1": site.products["1"]}
    failed = await run_market(session, site)
    assert (failed.status, failed.error_class) == ("FAILED", "UnexpectedFormat")
    assert await session.scalar(gone) == 1


@pytest.mark.parametrize(
    ("one", "other", "same"),
    [
        (
            "요넥스 아스트록스 88D 프로 3세대 배드민턴라켓",
            "요넥스 아스트록스88D PRO 3세대 선수용",
            True,
        ),
        ("요넥스 아스트록스 88S 게임 GAME 실버", "요넥스 아스트록스 88S GAME 4U", True),
        ("요넥스 아스트록스 88D 프로", "요넥스 아스트록스 88S 프로", False),
        ("요넥스 아스트록스 88D 프로", "요넥스 아스트록스 88D 투어", False),
        ("요넥스 아스트록스 88D 프로", "요넥스 아스트록스 88D 프로 3세대", False),
        ("요넥스 나노플레어 1000Z", "요넥스 나노플레어 1000 플레이", False),
    ],
)
def test_only_equal_models_match(one: str, other: str, same: bool) -> None:
    keys = {identify("RACKET", "yonex", title, [""])[0].model_key for title in (one, other)}
    assert (len(keys) == 1) is same


def test_an_option_can_name_the_model_or_only_describe_it() -> None:
    title = "빅터 브레이브소드 12L 12N 배드민턴라켓 3U/4U"
    first, second = identify("RACKET", "victor", title, ["소드12L 4U", "소드12N 3U"])
    assert (first.model_key, first.weight_class) == ("bravesword12l", "4U")
    assert (second.model_key, second.weight_class) == ("bravesword12n", "3U")
    alone = identify("RACKET", "victor", "빅터 브레이브소드 12L 배드민턴라켓", [""])[0]
    assert alone.model_key == first.model_key

    white, black = identify("RACKET", "victor", "빅터 가상 9 4U", ["화이트 G5", "블랙 (5U)"])
    assert white.model_key == black.model_key
    assert (white.color, white.grip_size, white.weight_class) == ("화이트", "G5", "4U")
    assert (black.color, black.weight_class) == ("블랙", "5U")
    # Two weights in the title and none in the option: unknown, not a guess.
    assert identify("RACKET", "victor", title, [""])[0].weight_class is None


def test_quantities_are_kept_apart() -> None:
    def pack(category: str, title: str) -> str | None:
        return identify(category, "yonex", title, [""])[0].pack

    assert pack("STRING", "요넥스 BG80 배드민턴스트링 (200m)") == "200m"
    assert pack("SHUTTLECOCK", "강산연 301 셔틀콕 1타 12개입") == "1통"
    assert pack("SHUTTLECOCK", "강산연 301 배드민턴 셔틀콕 1박스 25타") == "25통"
    assert pack("SHUTTLECOCK", "강산연 골드 셔틀콕 1타 6개입") == "6개입"
    assert pack("STRING", "고센 지톤 9 스트링 거트 10m 24개 G-TONE 9") == "10m 24개"
    # The P belongs to the model: this is not 68 pieces.
    assert pack("STRING", "빅터 VBS-68P 배드민턴 스트링 거트 10m") == "10m"
    assert read_query("요넥스 88d 프로") == ("yonex", "88dpro")


@pytest.mark.parametrize(
    ("category", "brand", "one", "other", "same"),
    [
        ("STRING", "victor", "VBS-68P 스트링 10m", "VBS-70P 스트링 200m", False),
        ("STRING", "yonex", "BG66 울티맥스 ULTIMAX 거트 10m", "BG66ULTIMAX (200m)", True),
        ("STRING", "yonex", "BG65 티타늄 거트 10m", "BG65 거트 10m", False),
        ("STRING", "li-ning", "NO.1 넘버원 AXJT019 거트 200m", "NO.1 스트링 200m", True),
        ("STRING", "gosen", "지톤 9 G-TONE 9 거트", "G-TONE 9 거트", True),
        ("SHUTTLECOCK", "KBB", "KBB 78 거위털 셔틀콕 1박스 25타", "KBB78 (1통_12개입)", True),
        ("SHUTTLECOCK", "KBB", "KBB 78 거위털 셔틀콕", "KBB 78 골드 셔틀콕", False),
        ("RACKET", "victor", "트러스터 K 류가 5U (75~79.9g)", "트러스터 K 류가 채", True),
        ("RACKET", "yonex", "나노레이 70 딥퍼플", "나노레이 70 핫핑크", True),
        ("RACKET", "yonex", "나노레이 70 라이트", "나노레이 70", False),
        ("RACKET", "victor", "드라이브 X 12", "드라이브X12 (3U)", True),
        ("RACKET", "victor", "제트 스피드 S12 II 2세대", "제트스피드 S12 II", True),
        ("RACKET", "victor", "제트스피드 S12 II 3세대", "제트스피드 S12 II", False),
        ("RACKET", "yonex", "나노플레어 X5 미스트퍼플 (MPU)", "나노플레어 X5", True),
    ],
)
def test_ways_shops_write_names(
    category: str, brand: str, one: str, other: str, same: bool
) -> None:
    keys = {identify(category, brand, title, [""])[0].model_key for title in (one, other)}
    assert (len(keys) == 1) is same


def test_shades_and_maker_letters_are_colors() -> None:
    title = "빅터 스트링 VBS-61 200m"
    labels = ["체리 블라썸 (I) 200m-1롤", "라이트 블루 (M) 200m-1롤", "화이트(A)"]
    found = identify("STRING", "victor", title, labels)
    assert {(one.model_key, one.pack) for one in found} == {("vbs61", "200m")}
    assert [one.color for one in found] == ["체리 블라썸", "라이트 블루", "화이트"]


def test_options_that_do_not_repeat_the_title_keep_it() -> None:
    title = "아펙스 가상코어 8000 배드민턴라켓"
    one, other = identify("RACKET", "apacs", title, ["프리미엄 4U", "스탠다드 4U"])
    assert one.model_key != other.model_key
    assert one.model_key.startswith("가상코어8000")

    # Every option is a more exact name than the title.
    options = ["아크세이버 71 라이트 (골드 5U)", "아크세이버 71 라이트 (레드 5U)"]
    found = identify("RACKET", "yonex", "요넥스 아크세이버 71 배드민턴라켓", options)
    assert {one.model_key for one in found} == {"arcsaber71light"}

    # The page lists other models as well, each with its full name.
    options = ["01번_강산연 501", "02번_강산연 301"]
    found = identify("SHUTTLECOCK", "강산연", "강산연 501 셔틀콕", options)
    assert [one.model_key for one in found] == ["501", "301"]


def test_a_box_named_by_the_option_keeps_the_count_in_the_title() -> None:
    title = "강산연 301 셔틀콕 1박스 25타"
    assert identify("SHUTTLECOCK", "강산연", title, ["강산연 301 1박스"])[0].pack == "25통"


def app_client(settings: Settings, session: AsyncSession) -> AsyncClient:
    app = create_app(settings)
    app.dependency_overrides[get_session] = lambda: session
    return AsyncClient(transport=ASGITransport(app), base_url="http://test/api/v1")


@pytest.fixture
async def live(settings: Settings, session: AsyncSession) -> AsyncIterator[AsyncClient]:
    now = datetime.now(UTC)
    await run_market(session, Market(), now)
    await run_mania(session, now)
    session.expire_all()
    async with app_client(
        settings.model_copy(update={"data_mode": DataMode.LIVE}), session
    ) as client:
        yield client


async def test_two_shops_meet_in_one_product_with_options_kept_apart(live: AsyncClient) -> None:
    body = (await live.get("/products", params={"q": "88d 프로", "min_shops": 2})).json()
    assert [(i["shop_count"], i["lowest_total"]) for i in body["items"]] == [(2, 190_000)]
    assert body["brands"] == [{"code": "yonex", "name": "요넥스", "count": 1}]

    product = (await live.get(f"/products/{body['items'][0]['id']}")).json()
    found = {
        (v["weight_class"], v["strung"]): [
            (o["shop"], o["total"], o["lowest"]) for o in v["offers"]
        ]
        for v in product["variants"]
    }
    # Nothing is the lowest price without a second shop to compare it with.
    assert found == {
        ("3U", False): [("배드민턴매니아", 190_000, False)],
        ("4U", False): [("배드민턴매니아", 195_000, False)],  # sold out
        (None, False): [("배드민턴마켓", 200_000, False)],
        (None, True): [("배드민턴마켓", 218_000, False)],
    }
    prices = (await live.get(f"/products/{product['id']}/prices")).json()["items"]
    assert sorted(p["points"][0]["price"] for p in prices) == [190_000, 195_000, 200_000, 218_000]


async def test_a_grip_only_one_shop_names_does_not_prevent_the_comparison(
    live: AsyncClient, session: AsyncSession
) -> None:
    async def bare(grip_of_other: str | None) -> list[list[tuple[int, bool]]]:
        await session.execute(
            update(Offer)
            .where(Offer.price == 200_000)
            .values(weight_class="3U", grip_size="G5", strung=False)
        )
        await session.execute(
            update(Offer)
            .where(Offer.price == 218_000)
            .values(weight_class="3U", grip_size=grip_of_other, strung=False, option_label="B")
        )
        session.expire_all()
        item = (await live.get("/products")).json()["items"][0]
        product = (await live.get(f"/products/{item['id']}")).json()
        return [
            [(offer["total"], offer["lowest"]) for offer in variant["offers"]]
            for variant in product["variants"]
            if variant["weight_class"] == "3U"
        ]

    assert await bare(None) == [[(190_000, True), (200_000, False), (218_000, False)]]
    # With two grips to choose from, the one that is not named could be either.
    assert await bare("G6") == [[(200_000, False)], [(218_000, False)], [(190_000, False)]]


async def test_old_prices_and_unknown_shipping_never_count_as_lowest(
    live: AsyncClient, session: AsyncSession
) -> None:
    listing = await session.scalar(select(Listing).where(Listing.external_id == "1"))
    assert listing is not None
    listing.free_shipping_from = None
    await session.execute(
        update(Offer)
        .where(Offer.listing_id != listing.id)
        .values(observed_at=datetime.now(UTC) - 8 * DAY)
    )
    await session.flush()
    session.expire_all()
    item = (await live.get("/products")).json()["items"][0]
    assert (item["shop_count"], item["lowest_total"]) == (1, None)
    product = (await live.get(f"/products/{item['id']}")).json()
    shown = [offer for variant in product["variants"] for offer in variant["offers"]]
    assert not any(offer["lowest"] for offer in shown)
    assert {offer["stale"] for offer in shown if offer["shop"] == "배드민턴매니아"} == {True}


async def test_collected_prices_stay_on_the_owners_machine(
    live: AsyncClient, settings: Settings, session: AsyncSession
) -> None:
    public = settings.model_copy(
        update={"data_mode": DataMode.LIVE, "environment": Environment.STAGING}
    )
    item = (await live.get("/products")).json()["items"][0]
    async with app_client(public, session) as client:
        assert (await client.get("/products")).json()["total"] == 0
        assert (await client.get(f"/products/{item['id']}")).status_code == 404


async def test_demo_products_never_mix_with_real_ones(
    live: AsyncClient, settings: Settings, session: AsyncSession
) -> None:
    await ensure_synthetic_sources(session)
    for _ in range(2):
        await load_prices(session, date.today())
    session.expire_all()
    async with app_client(settings, session) as client:
        items = (await client.get("/products", params={"sort": "price"})).json()["items"]
        assert (await client.get("/products", params={"page": 0})).status_code == 422
    assert len(items) == 6
    assert all(i["name"].startswith("[데모]") and i["data_mode"] == "DEMO" for i in items)
    known = [i["lowest_total"] for i in items if i["lowest_total"] is not None]
    assert known == sorted(known)
    assert (await live.get("/products")).json()["total"] == 1
    assert await session.scalar(select(func.count()).select_from(Product)) == 7
