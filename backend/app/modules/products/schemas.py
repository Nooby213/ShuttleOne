from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.modules.products.models import ProductCategory

Sort = Literal["shops", "price", "name"]


class ProductFilter(BaseModel):
    model_config = {"extra": "forbid"}

    q: str | None = Field(default=None, max_length=50, description="상품명 또는 모델명")
    category: ProductCategory | None = None
    brand: str | None = Field(default=None, max_length=60)
    min_shops: Annotated[int, Field(ge=1, le=10)] = Field(
        default=1, description="재고가 있는 쇼핑몰 수"
    )
    sort: Sort = "shops"
    page: Annotated[int, Field(ge=1, le=500)] = 1
    limit: Annotated[int, Field(ge=1, le=100)] = 24


class ProductSummary(BaseModel):
    id: UUID
    name: str
    category: ProductCategory
    data_mode: Literal["DEMO", "LIVE"]
    shop_count: int = Field(description="지금 살 수 있는 쇼핑몰 수")
    lowest_total: int | None = Field(
        description="배송비를 더한 가장 낮은 가격. 옵션이 다를 수 있다. 살 수 있는 곳이 없거나 "
        "배송비를 모르면 비어 있다"
    )


class BrandCount(BaseModel):
    code: str
    name: str
    count: int


class ProductPageRead(BaseModel):
    items: list[ProductSummary]
    total: int
    brands: list[BrandCount] = Field(description="브랜드를 뺀 나머지 조건에 맞는 상품 수")


class OfferRead(BaseModel):
    id: UUID
    shop: str
    title: str
    url: str
    option_label: str
    color: str | None
    price: int
    list_price: int | None
    shipping_fee: int | None = Field(description="이 가격에 붙는 배송비. 모르면 비어 있다")
    total: int | None = Field(description="배송비를 더한 가격. 배송비를 모르면 비어 있다")
    in_stock: bool
    stale: bool = Field(description="확인한 지 오래되어 최저가에서 뺀 가격")
    lowest: bool = Field(description="같은 옵션 묶음에서 두 곳 이상을 비교해 가장 낮은 가격")
    observed_at: datetime


class VariantRead(BaseModel):
    """Offers with the same stated options. Null means that the shop does not state it."""

    weight_class: str | None
    grip_size: str | None = Field(description="같은 무게에 그립이 둘 이상일 때만 나눈다")
    pack: str | None
    strung: bool | None
    offers: list[OfferRead]


class ProductDetail(BaseModel):
    id: UUID
    name: str
    category: ProductCategory
    data_mode: Literal["DEMO", "LIVE"]
    variants: list[VariantRead]


class PricePointRead(BaseModel):
    observed_at: datetime
    price: int
    in_stock: bool


class PriceSeries(BaseModel):
    offer_id: UUID
    last_observed_at: datetime
    points: list[PricePointRead] = Field(description="가격이나 재고가 바뀐 시점만 담는다")


class PriceHistory(BaseModel):
    items: list[PriceSeries]


class VariantKey(BaseModel):
    """The options of a variant, exactly as GET /products/{id} returned them."""

    weight_class: str | None = Field(default=None, max_length=10)
    grip_size: str | None = Field(default=None, max_length=10)
    pack: str | None = Field(default=None, max_length=40)
    strung: bool | None = None


class PriceAlertWrite(VariantKey):
    model_config = {"extra": "forbid"}

    product_id: UUID
    target_price: Annotated[int, Field(gt=0, le=10_000_000, description="배송비를 더한 가격")]


class PriceAlertHitRead(BaseModel):
    id: UUID
    total: int
    shop: str
    url: str
    option_label: str
    reached_at: datetime


class PriceAlertRead(VariantKey):
    id: UUID
    product_id: UUID
    product_name: str
    category: ProductCategory
    target_price: int
    sold: bool = Field(description="이 옵션을 내놓은 쇼핑몰이 지금 있는지. 품절도 포함한다")
    best: OfferRead | None = Field(
        description="지금 살 수 있는 가장 낮은 가격. 배송비를 모르거나 오래된 가격은 뺀다"
    )
    hit: PriceAlertHitRead | None = Field(description="아직 확인하지 않은 가장 최근 알림")


class PriceAlertList(BaseModel):
    items: list[PriceAlertRead]


class UnseenCount(BaseModel):
    count: int = Field(description="확인하지 않은 알림이 있는 목표 가격 수")
