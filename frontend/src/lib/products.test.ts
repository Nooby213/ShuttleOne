import { describe, expect, it } from "vitest";

import { priceTicks } from "@/components/price-chart";

import {
  groupOffers,
  type Offer,
  parseProductFilters,
  parseWon,
  priceAt,
  type PriceSeries,
  productsHref,
  sameOptions,
  shopLines,
  type Variant,
  variantLabel,
} from "./products";

const offer = (id: string, shop: string) => ({ id, shop }) as Offer;
const day = (n: number) => `2026-12-${String(n).padStart(2, "0")}T00:00:00Z`;
const series = (
  id: string,
  last: number,
  ...points: [day: number, price: number, inStock?: boolean][]
): PriceSeries => ({
  offer_id: id,
  last_observed_at: day(last),
  points: points.map(([at, price, in_stock = true]) => ({ observed_at: day(at), price, in_stock })),
});

describe("product filters", () => {
  it("drops values that cannot be valid", () => {
    expect(parseProductFilters({ category: "CAR", sort: "x", page: "-3", q: " a " })).toEqual({
      q: "a",
      category: "",
      brand: "",
      compare: false,
      sort: "shops",
      page: 1,
    });
  });

  it("returns to the first page when a filter changes", () => {
    const filters = parseProductFilters({ page: "4", compare: "1", brand: "yonex" });
    expect(productsHref(filters, { category: "RACKET" })).toBe(
      "/products?category=RACKET&brand=yonex&compare=1",
    );
    expect(productsHref(filters, { page: 5 })).toContain("page=5");
  });
});

describe("variant label", () => {
  const variant: Variant = {
    weight_class: null,
    grip_size: null,
    pack: null,
    strung: false,
    offers: [],
  };
  it("says what is unknown", () => {
    expect(variantLabel(variant, "RACKET")).toBe("무게 미확인, 스트링 없음");
    expect(variantLabel({ ...variant, strung: null }, "STRING")).toBe("수량 미확인");
    expect(variantLabel({ ...variant, strung: null, pack: "1통" }, "SHUTTLECOCK")).toBe(
      "1통(12개입)",
    );
  });
});

describe("offer groups", () => {
  it("joins colours that cost the same and keeps a sold out one apart", () => {
    const row = (id: string, option_label: string, in_stock: boolean, url = "https://a.example") =>
      ({ id, url, price: 100, option_label, in_stock }) as Offer;
    const groups = groupOffers([
      row("a", "블랙", true),
      row("b", "화이트", true),
      row("c", "핑크", false),
      row("d", "블랙", true, "https://b.example"),
    ]);
    expect(groups.map((group) => group.options)).toEqual([["블랙", "화이트"], ["핑크"], ["블랙"]]);
  });
});

describe("shop lines", () => {
  it("follows the lowest price in stock and leaves gaps where there is none", () => {
    const [line] = shopLines(
      [offer("a", "가"), offer("b", "가")],
      [
        series("a", 9, [1, 100], [5, 100, false]),
        series("b", 9, [1, 120], [3, 90], [4, 120], [7, 120, false]),
      ],
    );
    expect(line!.steps.map((step) => step.price)).toEqual([100, 90, 100, 120, null]);
    expect(priceAt(line!, Date.parse(day(6)))).toBe(120);
    expect(priceAt(line!, Date.parse(day(8)))).toBeNull();
    // Nobody looked after the 9th, so there is no price to show.
    expect(priceAt(line!, Date.parse(day(10)))).toBeNull();
  });

  it("keeps shops in the same order, whatever they cost", () => {
    const lines = shopLines(
      [offer("b", "나"), offer("a", "가")],
      [series("a", 2, [1, 200]), series("b", 2, [1, 100])],
    );
    expect(lines.map((line) => line.shop)).toEqual(["가", "나"]);
  });
});

describe("price ticks", () => {
  it.each([
    [205_000, 236_000],
    [100, 100],
    [59_000, 59_000],
    [8_000, 500_000],
  ])("covers %d to %d with a few round steps", (low, high) => {
    const ticks = priceTicks(low, high);
    expect(ticks[0]).toBeLessThanOrEqual(low);
    expect(ticks.at(-1)).toBeGreaterThanOrEqual(high);
    expect(ticks.length).toBeGreaterThan(1);
    expect(ticks.length).toBeLessThan(8);
  });
});

it("target prices are read the way people write them", () => {
  expect(["150,000", "150000원", " 150 000 "].map(parseWon)).toEqual([150_000, 150_000, 150_000]);
  expect(["", "0", "-5", "15만", "1.5", "10000001", "원"].map(parseWon)).toEqual(
    Array(7).fill(null),
  );
});

it("an option that is not stated differs from one that is", () => {
  const options = { weight_class: "4U", grip_size: null, pack: null, strung: false };
  expect(sameOptions(options, { ...options })).toBe(true);
  expect(sameOptions(options, { ...options, strung: null })).toBe(false);
  expect(sameOptions(options, { ...options, weight_class: null })).toBe(false);
});
