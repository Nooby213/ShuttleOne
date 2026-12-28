export const CATEGORIES = {
  RACKET: "라켓",
  STRING: "스트링",
  SHUTTLECOCK: "셔틀콕",
} as const;

export const SORTS = {
  shops: "여러 곳에서 파는 순",
  price: "낮은 가격순",
  name: "이름순",
} as const;

export type Category = keyof typeof CATEGORIES;
export type ProductSort = keyof typeof SORTS;

export type ProductSummary = {
  id: string;
  name: string;
  category: Category;
  data_mode: "DEMO" | "LIVE";
  shop_count: number;
  lowest_total: number | null;
};

export type ProductPage = {
  items: ProductSummary[];
  total: number;
  brands: { code: string; name: string; count: number }[];
};

export type Offer = {
  id: string;
  shop: string;
  title: string;
  url: string;
  option_label: string;
  color: string | null;
  price: number;
  list_price: number | null;
  shipping_fee: number | null;
  total: number | null;
  in_stock: boolean;
  stale: boolean;
  lowest: boolean;
  observed_at: string;
};

/** What sets one variant of a product apart. Null means that the shop does not state it. */
export type VariantOptions = {
  weight_class: string | null;
  grip_size: string | null;
  pack: string | null;
  strung: boolean | null;
};

export type Variant = VariantOptions & { offers: Offer[] };

export type ProductDetail = {
  id: string;
  name: string;
  category: Category;
  data_mode: "DEMO" | "LIVE";
  variants: Variant[];
};

export type PriceSeries = {
  offer_id: string;
  last_observed_at: string;
  points: { observed_at: string; price: number; in_stock: boolean }[];
};

export const PAGE_SIZE = 24;

/** What the /products URL holds. */
export type ProductFilters = {
  q: string;
  category: Category | "";
  brand: string;
  compare: boolean;
  sort: ProductSort;
  page: number;
};

type RawParams = Record<string, string | string[] | undefined>;

export function parseProductFilters(params: RawParams): ProductFilters {
  const one = (key: string) => [params[key] ?? []].flat()[0] ?? "";
  const page = Number(one("page"));
  return {
    q: one("q").trim().slice(0, 50),
    category: Object.hasOwn(CATEGORIES, one("category")) ? (one("category") as Category) : "",
    brand: one("brand").slice(0, 60),
    compare: one("compare") === "1",
    sort: Object.hasOwn(SORTS, one("sort")) ? (one("sort") as ProductSort) : "shops",
    page: Number.isInteger(page) && page >= 1 && page <= 500 ? page : 1,
  };
}

/** A link to the list with some filters changed. It returns to the first page unless told not to. */
export function productsHref(
  filters: ProductFilters,
  changes: Partial<ProductFilters> = {},
): string {
  const next = { ...filters, page: 1, ...changes };
  const params = new URLSearchParams();
  if (next.q) params.set("q", next.q);
  if (next.category) params.set("category", next.category);
  if (next.brand) params.set("brand", next.brand);
  if (next.compare) params.set("compare", "1");
  if (next.sort !== "shops") params.set("sort", next.sort);
  if (next.page > 1) params.set("page", String(next.page));
  return params.size ? `/products?${params}` : "/products";
}

export function productsQuery(filters: ProductFilters): URLSearchParams {
  const params = new URLSearchParams({
    sort: filters.sort,
    page: String(filters.page),
    limit: String(PAGE_SIZE),
  });
  if (filters.q) params.set("q", filters.q);
  if (filters.category) params.set("category", filters.category);
  if (filters.brand) params.set("brand", filters.brand);
  if (filters.compare) params.set("min_shops", "2");
  return params;
}

const wonFormat = new Intl.NumberFormat("ko-KR");

export function formatWon(value: number): string {
  return `${wonFormat.format(value)}원`;
}

/** Reads "150,000", "150000원" or "150000". Null for anything else, and for more than the API takes. */
export function parseWon(text: string): number | null {
  const digits = text.replace(/[\s,]|원$/g, "");
  const value = /^\d{1,8}$/.test(digits) ? Number(digits) : 0;
  return value >= 1 && value <= 10_000_000 ? value : null;
}

export function sameOptions(a: VariantOptions, b: VariantOptions): boolean {
  return (
    a.weight_class === b.weight_class &&
    a.grip_size === b.grip_size &&
    a.pack === b.pack &&
    a.strung === b.strung
  );
}

/** "4U, G5, 스트링 없음". What the shop does not state is said to be unknown, never guessed. */
export function variantLabel(variant: VariantOptions, category: Category): string {
  const parts = [];
  if (category === "RACKET") {
    parts.push(variant.weight_class ?? "무게 미확인");
    if (variant.grip_size) parts.push(`그립 ${variant.grip_size}`);
  }
  if (variant.pack) parts.push(variant.pack.replace("통", "통(12개입)"));
  else if (category !== "RACKET") parts.push("수량 미확인");
  if (variant.strung !== null) parts.push(variant.strung ? "스트링 작업 포함" : "스트링 없음");
  return parts.join(", ");
}

/** Options of one page that differ in nothing but their name, such as twelve colours, as one row. */
export function groupOffers(offers: Offer[]): { offer: Offer; options: string[] }[] {
  const groups = Map.groupBy(offers, (offer) =>
    [
      offer.url,
      offer.price,
      offer.list_price,
      offer.shipping_fee,
      offer.in_stock,
      offer.stale,
    ].join(),
  );
  return [...groups.values()].map((group) => ({
    offer: group[0]!,
    options: [...new Set(group.map((offer) => offer.option_label).filter(Boolean))],
  }));
}

export type ShopLine = {
  shop: string;
  /** Each value holds until the next step. A null price means nothing was in stock. */
  steps: { time: number; price: number | null }[];
  end: number;
};

/** The lowest price of each shop over time, from what was really seen. Shipping is not included. */
export function shopLines(offers: Offer[], history: PriceSeries[]): ShopLine[] {
  const byOffer = new Map(history.map((series) => [series.offer_id, series]));
  const lines = [];
  for (const [shop, group] of Map.groupBy(offers, (offer) => offer.shop)) {
    const series = group.flatMap((offer) => byOffer.get(offer.id) ?? []);
    const points = series.map((item) =>
      item.points.map((point) => ({ ...point, time: Date.parse(point.observed_at) })),
    );
    const times = [...new Set(points.flat().map((point) => point.time))].sort((a, b) => a - b);
    const steps: ShopLine["steps"] = [];
    for (const time of times) {
      const prices = points.flatMap((item) => {
        const current = item.findLast((point) => point.time <= time);
        return current?.in_stock ? [current.price] : [];
      });
      const price = prices.length ? Math.min(...prices) : null;
      if (steps.at(-1)?.price !== price || steps.length === 0) steps.push({ time, price });
    }
    if (steps.length === 0) continue;
    const end = Math.max(...series.map((item) => Date.parse(item.last_observed_at)));
    lines.push({ shop, steps, end });
  }
  return lines.sort((a, b) => a.shop.localeCompare(b.shop, "ko"));
}

export function priceAt(line: ShopLine, time: number): number | null {
  if (time > line.end) return null;
  return line.steps.findLast((step) => step.time <= time)?.price ?? null;
}
