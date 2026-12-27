"""배드민턴매니아 (badmintonmania.co.kr, a Cafe24 store). Personal use only."""

import asyncio
import json
import re
from dataclasses import replace
from typing import Any

from bs4 import Tag
from sqlalchemy.ext.asyncio import AsyncSession

from app.collectors.badmintonmarket import structured_product
from app.collectors.http import SourceClient, UnexpectedFormat
from app.collectors.pipeline import Sleep
from app.collectors.shops import (
    MIN_SHARE_OF_LIST,
    STRING_CHOICE,
    WITHOUT,
    ListedItem,
    Option,
    ProductPage,
    Shop,
    collect_shop,
    won,
)
from app.collectors.web import soup, text
from app.modules.products.models import ProductCategory
from app.modules.sources.models import CollectionRun

SITE = "https://www.badmintonmania.co.kr"
SOURCE_CODE = "badmintonmania"
CATEGORIES = {
    ProductCategory.RACKET: "101",
    ProductCategory.STRING: "224",
    ProductCategory.SHUTTLECOCK: "144",
}
PAGE_SIZE = 20
MAX_PAGES = 40
_STOCK = re.compile(r"var option_stock_data = '(.*?)';")
_ADDED = re.compile(r"\s*\(\+[\d,]+원\)$")
_SHIPPING = re.compile(r"([\d,]+)원(?:\s*\(([\d,]+)원 이상 구매 시 무료\))?")


async def fetch_list(client: SourceClient) -> list[ListedItem]:
    items: dict[str, ListedItem] = {}
    for category, code in CATEGORIES.items():
        found: dict[str, ListedItem] = {}
        for page in range(1, MAX_PAGES + 1):
            params = {"cate_no": code, "page": str(page)}
            listed, total = parse_list(
                await client.get(f"{SITE}/product/list.html", params), category
            )
            found |= {item.external_id: item for item in listed}
            if not listed or page * PAGE_SIZE >= total:
                break
        if len(found) < total * MIN_SHARE_OF_LIST:
            raise UnexpectedFormat("incomplete list")
        items = found | items
    return list(items.values())


def parse_list(content: bytes, category: ProductCategory) -> tuple[list[ListedItem], int]:
    page = soup(content)
    total = re.search(r"총\s*([\d,]+)\s*개의 상품", text(page))
    if total is None:
        raise UnexpectedFormat("list")
    items = []
    for entry in page.select("li[id^=anchorBoxId_]"):
        name, price = entry.select_one(".name a"), entry.select_one("[ec-data-price]")
        if name is None or price is None:
            raise UnexpectedFormat("list item")
        items.append(
            ListedItem(
                external_id=str(entry["id"]).removeprefix("anchorBoxId_"),
                category=category,
                title=text(name).removeprefix("상품명 : ")[:300],
                price=won(str(price["ec-data-price"])),
                sold_out=entry.select_one("img[alt=품절]") is not None,
            )
        )
    return items, int(total[1].replace(",", ""))


def product_url(external_id: str) -> str:
    return f"{SITE}/product/detail.html?product_no={external_id}"


def parse_product(content: bytes) -> ProductPage:
    page = soup(content)
    data = structured_product(page)
    # With options the brand is only stated on each of them.
    variants = data.get("hasVariant")
    brand = (variants[0] if isinstance(variants, list) and variants else data).get("brand")
    shown = page.select_one("#span_product_price_text")
    if shown is None:
        raise UnexpectedFormat("price")
    listed = page.select_one("#span_product_price_custom")
    shipping = _SHIPPING.search(text(page.select_one(".delv_price_B")))
    table = _stock_table(content.decode("utf-8", "replace"))
    options = _combinations(table) or _separate_choices(page, table, won(text(shown)))
    if not options:
        offer = data.get("offers")
        available = isinstance(offer, dict) and str(offer.get("availability")).endswith("/InStock")
        options = [Option((), won(text(shown)), available)]
    if _string_is_added(page):
        options = [_without_string(option) for option in options]
    return ProductPage(
        title=str(data["name"]),
        brand=str(brand["name"]) if isinstance(brand, dict) and brand.get("name") else None,
        list_price=won(text(listed)) if listed and re.search(r"\d", text(listed)) else None,
        shipping_fee=won(shipping[1]) if shipping else None,
        free_shipping_from=won(shipping[2]) if shipping and shipping[2] else None,
        options=options,
    )


def _string_is_added(page: Tag) -> bool:
    """Whether stringing is a second product in the cart, with "only the racket" as a choice."""
    choices = page.select("select[product_type=addproduct_option] option")
    return any("라켓만" in text(choice) for choice in choices)


def _without_string(option: Option) -> Option:
    if any(STRING_CHOICE.search(name) for name, _ in option.choices):
        return option
    return replace(option, choices=(*option.choices, ("스트링", "라켓만")))


def _stock_table(page: str) -> dict[str, Any]:
    """The page's own option table: JSON inside a JavaScript string."""
    found = _STOCK.search(page)
    if found is None:
        return {}
    literal = found[1].replace("\\'", "'")
    table = json.loads(json.loads(f'"{literal}"'))
    # Without options there is one bare row that says nothing the page does not.
    return {
        key: entry
        for key, entry in table.items()
        if entry["is_display"] == "T" and "option_price" in entry
    }


def _combinations(table: dict[str, Any]) -> list[Option]:
    """Most pages have a row, with its full price, for each combination of choices."""
    return [
        Option(
            choices=tuple(
                (" ".join(name.split()), " ".join(value.split()))
                for name, value in zip(
                    entry["option_name_original"], entry["option_value_orginal"], strict=True
                )
            ),
            price=int(entry["option_price"]),
            in_stock=entry["is_selling"] == "T",
        )
        for entry in table.values()
        if "option_name_original" in entry
    ]


def _separate_choices(page: Tag, table: dict[str, Any], base: int) -> list[Option]:
    """Older pages have a row for each single choice, with what it adds to the price."""
    options = [Option((), base, True)]
    for select in page.select("select[product_type=product_option]"):
        name = str(select["option_title"])
        choices = [
            (_ADDED.sub("", text(choice)), table[str(choice["value"])])
            for choice in select.select("option")
            if str(choice["value"]) in table
        ]
        without = next((value for value, _ in choices if WITHOUT.search(value)), None)
        if without:
            # Something extra, such as a string or a grip. The racket alone is what we compare.
            options = [
                replace(one, choices=(*one.choices, (name, without)))
                for one in options
                if STRING_CHOICE.search(name)
            ] or options
            continue
        options = [
            Option(
                (*one.choices, (name, value)),
                one.price + int(float(entry["option_price"])),
                one.in_stock and entry["is_selling"] == "T",
            )
            for one in options
            for value, entry in choices
        ] or options
    return options if options[0].choices else []


SHOP = Shop(SOURCE_CODE, fetch_list, product_url, parse_product)


async def collect_prices(
    session: AsyncSession, client: SourceClient | None = None, *, sleep: Sleep = asyncio.sleep
) -> CollectionRun:
    return await collect_shop(session, SHOP, client, sleep=sleep)
