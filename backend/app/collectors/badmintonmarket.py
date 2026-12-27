"""배드민턴마켓 (badmintonmarket.co.kr, a MakeShop store). Personal use only."""

import asyncio
import json
import re

from bs4 import BeautifulSoup, Tag
from sqlalchemy.ext.asyncio import AsyncSession

from app.collectors.http import SourceClient, UnexpectedFormat
from app.collectors.pipeline import Sleep
from app.collectors.shops import (
    MIN_SHARE_OF_LIST,
    ListedItem,
    Option,
    ProductPage,
    Shop,
    collect_shop,
    is_extra,
    won,
)
from app.collectors.web import soup, text
from app.modules.products.models import ProductCategory
from app.modules.sources.models import CollectionRun

SITE = "https://www.badmintonmarket.co.kr"
SOURCE_CODE = "badmintonmarket"
CATEGORIES = {
    ProductCategory.RACKET: {"xcode": "005"},
    ProductCategory.STRING: {"xcode": "010", "mcode": "218"},
    ProductCategory.SHUTTLECOCK: {"xcode": "009"},
}
PAGE_SIZE = 100
MAX_PAGES = 20
MAX_OPTIONS = 5000
_STOCK = re.compile(r"\{adminuser:.*?\}", re.DOTALL)
_FREE_FROM = re.compile(r"([\d,]+)\s*(만)?\s*원\s*이상\s*무료")


async def fetch_list(client: SourceClient) -> list[ListedItem]:
    items: dict[str, ListedItem] = {}
    for category, codes in CATEGORIES.items():
        found: dict[str, ListedItem] = {}
        for page in range(1, MAX_PAGES + 1):
            params = {"type": "X", **codes, "sort": "regdate", "page": str(page)}
            content = await client.get(f"{SITE}/shop/shopbrand.html", params)
            listed, total = parse_list(content, category)
            found |= {item.external_id: item for item in listed}
            if not listed or page * PAGE_SIZE >= total:
                break
        if len(found) < total * MIN_SHARE_OF_LIST:
            raise UnexpectedFormat("incomplete list")
        # A product in two categories stays in the first.
        items = found | items
    return list(items.values())


def parse_list(content: bytes, category: ProductCategory) -> tuple[list[ListedItem], int]:
    page = soup(content)
    # The page also has recommendations in lists of the same look, outside of this area.
    area = page.select_one("div.detail_area")
    total = re.search(r"총\s*([\d,]+)", text(page.select_one("div.detail_area") or page))
    if area is None or total is None:
        raise UnexpectedFormat("list")
    items = []
    for entry in area.select("ul.prd_list > li"):
        link = entry.select_one("a[href*=branduid]")
        code = re.search(r"branduid=(\d+)", str(link.get("href"))) if link else None
        name, price = entry.select_one(".name"), entry.select_one(".price")
        if code is None or name is None or price is None:
            raise UnexpectedFormat("list item")
        items.append(
            ListedItem(
                external_id=code[1],
                category=category,
                title=text(name)[:300],
                price=won(text(price.select_one(".normal") or price)),
                sold_out="품절" in text(price),
            )
        )
    return items, int(total[1].replace(",", ""))


def product_url(external_id: str) -> str:
    return f"{SITE}/shop/shopdetail.html?branduid={external_id}"


def structured_product(page: BeautifulSoup) -> dict[str, object]:
    """The schema.org data that shops put on the page for search engines."""
    for script in page.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(script.string or "")
        except ValueError:
            continue
        if isinstance(data, dict) and data.get("@type") in ("Product", "ProductGroup"):
            return data
    raise UnexpectedFormat("no product data")


def parse_product(content: bytes) -> ProductPage:
    page = soup(content)
    data = structured_product(page)
    offer, brand = data.get("offers"), data.get("brand")
    if not isinstance(offer, dict):
        raise UnexpectedFormat("offer")
    price = int(offer["price"])
    in_stock = str(offer.get("availability", "")).endswith("/InStock")
    form = page.select_one("form[name=form1]")
    if form is None:
        raise UnexpectedFormat("order form")
    listed = form.select_one(".price .consumer")
    fee, free_from = _shipping(form)
    return ProductPage(
        title=str(data["name"]),
        brand=str(brand["name"]) if isinstance(brand, dict) and brand.get("name") else None,
        list_price=won(text(listed)) if listed and re.search(r"\d", text(listed)) else None,
        shipping_fee=fee,
        free_shipping_from=free_from,
        options=_options(content.decode("utf-8", "replace"), price, in_stock)
        or [Option((), price, in_stock)],
    )


def _shipping(form: Tag) -> tuple[int | None, int | None]:
    """The page says from which amount shipping is free, not what it costs below that."""
    for head in form.select("tbody.prd_infomation th"):
        if text(head) == "배송비":
            value = text(head.find_next_sibling("td"))
            if found := _FREE_FROM.search(value):
                return None, won(found[1]) * (10_000 if found[2] else 1)
            return (0, None) if value.startswith("무료") else (None, None)
    return None, None


def _options(page: str, base_price: int, in_stock: bool) -> list[Option]:
    """The page's own option table: JavaScript with bare keys.

    Options are either mixed, with an entry for each combination, or independent of each other,
    with an entry for each option that lists its values.
    """
    start = page.find("var optionJsonData = {")
    if start < 0:
        return []
    entries = [
        dict(re.findall(r"(\w+):'((?:[^'\\]|\\.)*)'", entry))
        for entry in _STOCK.findall(page[start : page.find("\n", start)])
    ]
    # Socks and shuttlecocks to add to the cart are in the same table.
    entries = [entry for entry in entries if entry.get("opt_type") != "ADDITION"]
    mixed = {entry["sto_id"]: entry for entry in entries if "sto_id" in entry}
    names = {
        str(tag.get("opt_id")): str(tag.get("label"))
        for tag in soup(page.encode()).select("select[opt_id]")
    }
    result = [Option((), base_price, in_stock)]
    if mixed:
        result = [
            Option(
                choices=tuple(
                    (names.get(key, ""), " ".join(value.split()))
                    for key, value in zip(
                        entry["opt_ids"].split(","), entry["opt_values"].split(","), strict=True
                    )
                ),
                price=base_price + int(entry["sto_price"] or 0),
                in_stock=in_stock and entry["sto_state"] == "SALE",
            )
            for entry in mixed.values()
            if entry["sto_state"] != "HIDE"
        ]
    for entry in entries:
        if "sto_id" in entry or entry["opt_mandatory"] != "Y":
            continue
        values = entry["opt_value"].split(",")
        extra = [int(price or 0) for price in entry["opt_price"].split(",")]
        if is_extra(entry["opt_name"]):
            # These choices would only multiply the options.
            values, extra = values[:1], [min(extra)]
        if len(result) * len(values) > MAX_OPTIONS:
            raise UnexpectedFormat("too many options")
        result = [
            Option(
                (*option.choices, (entry["opt_name"], " ".join(value.split()))),
                option.price + more,
                option.in_stock,
            )
            for option in result
            for value, more in zip(values, extra, strict=True)
        ]
    return result


SHOP = Shop(SOURCE_CODE, fetch_list, product_url, parse_product)


async def collect_prices(
    session: AsyncSession, client: SourceClient | None = None, *, sleep: Sleep = asyncio.sleep
) -> CollectionRun:
    return await collect_shop(session, SHOP, client, sleep=sleep)
