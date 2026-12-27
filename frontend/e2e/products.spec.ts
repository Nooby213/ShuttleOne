import { expect, test } from "@playwright/test";

test("a product is found and compared by option", async ({ page }) => {
  await page.goto("/products");
  await page.getByRole("searchbox", { name: "상품 검색어" }).fill("스매시 88 pro");
  await page.getByRole("checkbox", { name: "두 곳 이상 파는 상품만" }).check();
  await page.getByRole("button", { name: "상품 찾기" }).click();
  await expect(page.getByText("상품 1개")).toBeVisible();
  await page.getByRole("link", { name: "[데모] 스매시 88 프로" }).click();

  const variant = page.getByRole("region", { name: "4U, 스트링 없음" });
  const cheapest = variant.getByRole("listitem").filter({ hasText: "최저가" });
  await expect(cheapest).toHaveCount(1);
  await expect(cheapest).toContainText("가상 쇼핑몰 나");
  await expect(cheapest).toContainText("205,000원");
  // The other weight has its own lowest price.
  await expect(
    page.getByRole("region", { name: "3U, 스트링 없음" }).getByText("최저가"),
  ).toHaveCount(1);
});

test("the price graph can be read with the keyboard and as a table", async ({ page }) => {
  await page.goto("/products?q=스매시 88 pro");
  await page.getByRole("link", { name: "[데모] 스매시 88 프로" }).click();
  const variant = page.getByRole("region", { name: "4U, 스트링 없음" });
  const chart = variant.getByRole("img", { name: /가격 변동 그래프/ });
  await chart.focus();
  await chart.press("ArrowLeft");
  await expect(variant.getByRole("status")).toContainText("가상 쇼핑몰 가");
  await variant.getByText("표로 보기").click();
  await expect(variant.getByRole("table")).toContainText("201,000원");
});

test("a missing product is a 404 and an empty search is explained", async ({ page }) => {
  const response = await page.goto("/products/00000000-0000-4000-8000-000000000000");
  expect(response?.status()).toBe(404);
  await page.goto("/products?q=없는상품");
  await expect(page.getByText("조건에 맞는 상품이 없어요")).toBeVisible();
});
