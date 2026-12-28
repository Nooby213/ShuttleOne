"""Finds out which offers are the same model, from the names that shops give them.

Two offers belong together only when everything left of their names after removing the brand,
the options and sales talk is equal. An unknown word keeps products apart: a missed match is
visible as two products, while a wrong one would show a price for something else.
"""

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, replace
from uuid import UUID

from sqlalchemy import delete, exists, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.products.models import Listing, Offer, PriceAlert, Product, ProductCategory
from app.modules.products.words import (
    BRANDS,
    COLORS,
    FILLER,
    NOT_BRANDS,
    SHADES,
    SHUTTLECOCK_FILLER,
    SYNONYMS,
)


@dataclass(frozen=True)
class Identity:
    model_key: str
    name: str
    weight_class: str | None
    grip_size: str | None
    pack: str | None
    color: str | None


@dataclass(frozen=True)
class _Reading:
    tokens: tuple[str, ...]
    words: tuple[str, ...]
    weights: frozenset[str]
    grip: str | None
    pack: str | None
    color: str | None


_WEIGHT = re.compile(r"(?<![0-9a-z])([2-8])u(?![a-z])", re.IGNORECASE)
_GRAMS = re.compile(
    r"\d{2,3}(?:\.\d)?(?:\s*[-~±]\s*\d{1,3}(?:\.\d)?)?\s*g(?![a-z0-9])", re.IGNORECASE
)
_GRIP = re.compile(r"(?<![0-9a-z])g([4-7])(?![0-9a-z])", re.IGNORECASE)
_YEAR = re.compile(r"(?:20)?2\d년(?:형|도)?|(?<![\w.])202\d(?![\w.])")
# Series that are sometimes written in two words.
_SPACED = re.compile(
    r"(?<=드라이브)\s+(?=x)|(?<=블레이드)\s+(?=x)|(?<=아우라)\s+(?=스피드)|(?<=제트)\s+(?=스피드)"
    r"|(?<=브레이브)\s+(?=소드)",
    re.IGNORECASE,
)
# "II 2세대" says it twice.
_ROMAN_GENERATION = re.compile(
    r"(?<![a-z])(?:(ii)\s*2|(iii)\s*3|(iv)\s*4|(v)\s*5|(vi)\s*6|(vii)\s*7)\s*세대", re.IGNORECASE
)
_BOX = re.compile(r"(\d+)\s*박스(?:\s*\(?(\d+)\s*타입?\)?)?")
_PIECES = re.compile(r"(?<![a-z0-9.\-])(\d+)\s*(?:개입|개|pcs|p)(?![a-z0-9가-힣])", re.IGNORECASE)
_TUBE = re.compile(r"(\d+)\s*(?:타|통|팩)(?![가-힣])")
_METERS = re.compile(r"(\d+(?:\.\d+)?)\s*(?:m|미터)(?![a-z0-9])", re.IGNORECASE)
_ROLL = re.compile(r"-?1\s*(?:롤|박스)(?![가-힣])")
_SET = re.compile(r"(\d+)\s*자루")
# Shuttlecocks come in a speed for each season: "#3 (온도 22~28도)".
_SPEED = re.compile(r"#(\d)\s*(?:\(온도[^)]*\))?")
# Li-Ning's order number, such as AXJT031-2, names the colour and the year, not the model.
_ORDER_NUMBER = re.compile(r"(?<![a-z0-9])a[xy][a-z]{2}\d{3}(?:-\w+)?", re.IGNORECASE)
_LIST_NUMBER = re.compile(r"^\s*\d{2}번_")
# "화이트 (A)" and "엠버(AM)": the maker's letter for a colour.
_COLOR_LETTER = re.compile(r"(?<=[가-힣])\s*\([A-Z]{1,2}\d?\)")
_TOKEN = re.compile(r"[a-z]+|\d+(?:\.\d+)?|[가-힣]+")
_SYNONYMS = sorted(SYNONYMS.items(), key=lambda pair: -len(pair[0]))
_KOREAN_COLORS = tuple(color for color in COLORS if not color.isascii())
# On rackets letters in brackets may be the model, so there they only count after a colour.
_COLOR_CODE = re.compile(rf"({'|'.join(_KOREAN_COLORS)})\s*\([A-Z]{{2,4}}\)")
_BRAND_CODES = {alias.casefold(): code for code, names in BRANDS.items() for alias in names}


def brand_code(label: str | None, title: str) -> str:
    """The brand's one name here. A brand that is not on the list keeps the shop's name."""
    if label and (code := _BRAND_CODES.get(label.strip().casefold())):
        return code
    first = title.strip().split(" ")[0].casefold()
    if code := _BRAND_CODES.get(first):
        return code
    if not label or label.strip() in NOT_BRANDS:
        label = first or "?"
    return label.strip().upper()[:60]


def brand_name(code: str) -> str:
    return BRANDS[code][0] if code in BRANDS else code


def identify(category: str, brand: str, title: str, labels: Sequence[str]) -> list[Identity]:
    """What each option of a listing is, in the order of `labels`."""
    base = _read(category, brand, title)
    options = [_read(category, brand, label) for label in labels]
    # Some pages sell several models. Then the option names the model and the title lists them all.
    several = len({option.tokens for option in options}) > 1
    if not several and options and set(options[0].tokens) > set(base.tokens):
        # "아크세이버 71" in the title, "아크세이버 71 라이트" in every option.
        base = replace(base, tokens=options[0].tokens, words=options[0].words)
    # When one option repeats the title, the others are full names as well.
    full_names = any(set(option.tokens) & set(base.tokens) for option in options)
    result = []
    for option in options:
        model = base
        if several and option.tokens:
            model = _within(base, option, full_names)
        weights = option.weights or base.weights
        result.append(
            Identity(
                model_key="".join(model.tokens)[:200],
                name=" ".join(model.words)[:150],
                weight_class=next(iter(weights)) if len(weights) == 1 else None,
                grip_size=option.grip or base.grip,
                pack=base.pack
                if option.pack == "1박스" and base.pack
                else option.pack or base.pack,
                color=option.color or base.color,
            )
        )
    return result


def _within(base: _Reading, option: _Reading, full_names: bool) -> _Reading:
    """The name of an option on a page with several models."""
    if not base.tokens:
        return option
    if not full_names:
        # "블레이드" says nothing without the title it belongs to.
        return replace(option, tokens=base.tokens + option.tokens, words=base.words + option.words)
    first = option.tokens[0]
    if not first.isascii() or (len(first) > 2 and not first[0].isdigit()):
        return option
    # "100ZZ VA" leaves out the series, which the title starts with.
    series = base.tokens[0]
    if series in option.tokens or series.isdigit():
        return option
    return replace(option, tokens=(series, *option.tokens), words=(base.words[0], *option.words))


def _read(category: str, brand: str, text: str) -> _Reading:
    text = _LIST_NUMBER.sub("", unicodedata.normalize("NFKC", text))
    weights: frozenset[str] = frozenset()
    grip = None
    shuttlecock = category == ProductCategory.SHUTTLECOCK
    colors: list[str] = []
    if category == ProductCategory.RACKET:
        weights = frozenset(f"{value}U" for value in _WEIGHT.findall(text))
        text = _GRAMS.sub(" ", _WEIGHT.sub(" ", text))
        if found := _GRIP.search(text):
            grip = f"G{found[1]}"
            text = _GRIP.sub(" ", text)
    text = _YEAR.sub(" ", text)
    text = _SPACED.sub("", text)
    text = _ROMAN_GENERATION.sub(lambda found: found[found.lastindex or 0], text)
    text = _ORDER_NUMBER.sub(" ", text)
    if category == ProductCategory.STRING:
        text = _COLOR_LETTER.sub(" ", text)
    text = _COLOR_CODE.sub(r"\1", text)
    if shuttlecock and (found := _SPEED.search(text)):
        colors.append(f"#{found[1]}")
        text = _SPEED.sub(" ", text)
    text, pack = _take_pack(category, text)
    words: list[str] = []
    before_color = False
    for word in reversed(re.split(r"[\s/,()\[\]+·~!※_:]+", text)):
        plain = word.casefold().strip("-.'\"*#")
        if not plain or plain in FILLER or (shuttlecock and plain in SHUTTLECOCK_FILLER):
            continue
        if _is_brand(plain, brand):
            continue
        # Shuttlecocks are named after colours, for example 블랙.
        if not shuttlecock and (_is_color(plain) or (before_color and _is_shade(category, plain))):
            colors.append(word)
            before_color = True
            continue
        before_color = False
        words.append(word)
    words.reverse()
    colors.reverse()
    tokens: list[str] = []
    for word in words:
        plain = word.casefold()
        for written, meant in _SYNONYMS:
            plain = plain.replace(written, f" {meant} ")
        # "지톤 9 G-TONE 9" says it twice.
        tokens.extend(
            t
            for t in dict.fromkeys(_TOKEN.findall(plain))
            if t not in tokens and not _is_brand(t, brand)
        )
    return _Reading(
        tuple(tokens), tuple(words), weights, grip, pack, " ".join(colors)[:100] or None
    )


def _is_brand(word: str, brand: str) -> bool:
    return _BRAND_CODES.get(word) == brand or word == brand.casefold()


def _is_color(word: str) -> bool:
    # Shops invent shades, such as 미네랄블루 and 그레이시화이트. The last part is a colour.
    # "h.pink" is short for hot pink.
    return word in COLORS or word.endswith(_KOREAN_COLORS) or word.partition(".")[2] in COLORS


def _is_shade(category: str, word: str) -> bool:
    # 라이트 is a word for a lighter racket too, and there it must keep products apart.
    return word in SHADES or (category == ProductCategory.STRING and word == "라이트")


def _take_pack(category: str, text: str) -> tuple[str, str | None]:
    """How much is sold at once, and the text without it."""
    if category == ProductCategory.RACKET:
        found = _SET.search(text)
        return _SET.sub(" ", text), f"{found[1]}자루" if found and found[1] != "1" else None
    pieces = _PIECES.search(text)
    if category == ProductCategory.STRING:
        length = _METERS.search(text)
        for pattern in (_METERS, _PIECES, _ROLL):
            text = pattern.sub(" ", text)
        if not length:
            return text, None
        several = f" {pieces[1]}개" if pieces and pieces[1] != "1" else ""
        return text, f"{length[1]}m{several}"
    box, tube = _BOX.search(text), _TUBE.search(text)
    for pattern in (_BOX, _PIECES, _TUBE):
        text = pattern.sub(" ", text)
    if box:
        return text, f"{int(box[1]) * int(box[2])}통" if box[2] else f"{box[1]}박스"
    # A tube is a dozen, however the shop words it.
    if pieces and pieces[1] != "12":
        return text, f"{pieces[1]}개입"
    if pieces or tube:
        return text, f"{tube[1] if tube else 1}통"
    return text, None


def read_query(text: str) -> tuple[str | None, str]:
    """The brand and the model key in what someone typed into the search."""
    brand = next(
        (_BRAND_CODES[word] for word in text.casefold().split() if word in _BRAND_CODES), None
    )
    return brand, "".join(_read(ProductCategory.RACKET, brand or "", text).tokens)


async def assign_products(
    session: AsyncSession, source_id: UUID, *, synthetic: bool = False
) -> None:
    """Connects every offer of a source to its product. Safe to repeat after the rules change."""
    # Two shops can bring the same product, so only one at a time adds and removes products.
    await session.execute(select(func.pg_advisory_xact_lock(func.hashtext("match-products"))))
    listings = await session.scalars(
        select(Listing)
        .where(Listing.source_id == source_id, Listing.observed_at.is_not(None))
        .options(selectinload(Listing.offers))
    )
    wanted: dict[tuple[str, str, str], str] = {}
    matched: list[tuple[Offer, tuple[str, str, str]]] = []
    for listing in listings:
        brand = brand_code(listing.brand_label, listing.title)
        offers = sorted(listing.offers, key=lambda offer: (offer.option_label, str(offer.strung)))
        labels = [offer.option_label for offer in offers]
        for offer, found in zip(
            offers, identify(listing.category, brand, listing.title, labels), strict=True
        ):
            # A name of nothing but sales talk is a product of its own.
            key = (listing.category, brand, found.model_key or f"listing:{listing.id}")
            wanted.setdefault(key, f"{brand_name(brand)} {found.name or listing.title}"[:200])
            matched.append((offer, key))
            offer.weight_class = found.weight_class
            offer.grip_size = found.grip_size
            offer.pack = found.pack
            offer.color = found.color
    products: dict[tuple[str, str, str], UUID] = {}
    for (category, brand, model_key), name in wanted.items():
        products[category, brand, model_key] = (
            await session.execute(
                insert(Product)
                .values(
                    category=category,
                    brand=brand,
                    model_key=model_key,
                    name=name,
                    is_synthetic=synthetic,
                )
                .on_conflict_do_update(
                    index_elements=["is_synthetic", "category", "brand", "model_key"],
                    set_={"model_key": model_key},
                )
                .returning(Product.id)
            )
        ).scalar_one()
    for offer, key in matched:
        offer.product_id = products[key]
    await session.flush()
    # A product someone waits for stays, so the alert can say that nobody sells it now.
    await session.execute(
        delete(Product).where(
            ~exists().where(Offer.product_id == Product.id),
            ~exists().where(PriceAlert.product_id == Product.id),
        )
    )
