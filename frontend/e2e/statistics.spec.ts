import { expect, test } from "@playwright/test";

test("statistics lead from the country to one province and one year", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "선수", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name: "선수 등록 현황" })).toBeVisible();
  await expect(page.getByText("셔틀원 가상 지역 통계")).toBeVisible();

  await page
    .getByRole("table", { name: "시도별", exact: true })
    .getByRole("link", { name: "부산" })
    .click();
  await expect(page.getByText("부산 등록 선수")).toBeVisible();
  await expect(page.getByRole("table", { name: "부산 시군구별" })).toContainText("가상1구");

  await page
    .getByRole("table", { name: "연도별 전국" })
    .getByRole("link", { name: "2024년" })
    .click();
  await expect(page.getByRole("table", { name: "2024년 시도별" })).toBeVisible();
  await expect(page.getByText("부산 등록 선수")).toBeVisible();

  // Years before the break are shown apart from the later ones.
  await expect(page.getByRole("table", { name: "2022년까지 전국" })).toBeHidden();
  await page.getByText("2022년까지 보기").click();
  await expect(page.getByRole("table", { name: "2022년까지 전국" })).toBeVisible();

  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
});

test("an unknown province is explained", async ({ page }) => {
  await page.goto("/players/statistics?province=%EC%97%86%EC%9D%8C");
  await expect(page.getByText("보여줄 통계가 없어요")).toBeVisible();
  await expect(page.getByRole("table", { name: "연도별 전국" })).toBeVisible();
});
