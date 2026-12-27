import { expect, test } from "@playwright/test";

test("filters stay in the URL through reload, calendar, detail and back", async ({
  page,
  isMobile,
}) => {
  await page.goto("/tournaments");
  await expect(page.getByText("모두 가상 데이터예요")).toBeVisible();

  if (isMobile) await page.getByRole("button", { name: "조건" }).click();
  // The checkbox itself is visually hidden, so click the label a person sees.
  await page.getByText("접수 중", { exact: true }).click();
  await page.getByText("남자복식", { exact: true }).first().click();
  await page.getByRole("button", { name: "대회 찾기" }).click();
  await expect(page).toHaveURL("/tournaments?registration_status=OPEN&discipline=MD");
  await expect(page.getByText("접수 마감이 가까운 순")).toBeVisible();

  await page.reload();
  await expect(page.locator("input[name=discipline][value=MD]")).toBeChecked();

  await page.getByRole("link", { name: "달력" }).click();
  await expect(page).toHaveURL(/registration_status=OPEN&discipline=MD&view=calendar/);
  await expect(page.getByRole("table")).toBeVisible();
  await page.getByRole("link", { name: "다음 달" }).click();
  await expect(page).toHaveURL(/month=\d{4}-\d{2}/);

  await page.getByRole("link", { name: "목록", exact: true }).click();
  await expect(page.getByText("접수 마감이 가까운 순")).toBeVisible();
  const first = page
    .getByRole("listitem")
    .getByRole("link", { name: /^\[데모\]/ })
    .first();
  const title = await first.innerText();
  await first.click();
  await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
  await expect(page.getByText("셔틀원 가상 데이터")).toBeVisible();

  await page.goBack();
  await expect(page.locator("input[name=discipline][value=MD]")).toBeChecked();
});

test("home search leads to matching tournaments, and no match is explained", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("searchbox", { name: "대회 검색" }).fill("제주");
  await page.getByRole("button", { name: "검색" }).click();
  await expect(page).toHaveURL(/\/tournaments\?q=/);
  await expect(page.getByRole("link", { name: /제주/ }).first()).toBeVisible();

  await page.goto("/tournaments?q=%EC%97%86%EB%8A%94%EB%8C%80%ED%9A%8C");
  await expect(page.getByText("조건에 맞는 대회가 없어요")).toBeVisible();
});

test("the next page shows different tournaments", async ({ page }) => {
  await page.goto("/tournaments");
  const links = page.getByRole("listitem").getByRole("link", { name: /^\[데모\]/ });
  const before = await links.first().getAttribute("href");
  await page.getByRole("link", { name: "다음 대회 보기" }).click();
  await expect(page.getByRole("link", { name: "처음으로" })).toBeVisible();
  expect(await links.first().getAttribute("href")).not.toBe(before);
});

test("an unknown tournament is a 404", async ({ page }) => {
  const response = await page.goto("/tournaments/00000000-0000-4000-8000-000000000000");
  expect(response?.status()).toBe(404);
});
