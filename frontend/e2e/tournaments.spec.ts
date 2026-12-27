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

test("a tournament leads to its draws, a bracket and the matches of one club", async ({ page }) => {
  await page.goto("/");
  await page
    .getByRole("region", { name: "진행 중인 대회" })
    .getByRole("link", { name: /^\[데모\]/ })
    .first()
    .click();
  const draws = page.getByRole("region", { name: "대진표와 결과" });
  await expect(draws.getByText("출처에서 확인한 내용이에요")).toBeVisible();
  await draws.getByRole("listitem").filter({ hasText: "1위" }).getByRole("link").first().click();
  await expect(page.getByRole("heading", { name: "입상" })).toBeVisible();
  await expect(page.getByRole("region", { name: "본선 대진표" })).toContainText("결승");
  await page.getByText("경기 3개 보기").first().click();
  await expect(page.getByText(/^1R · /).first()).toBeVisible();

  await page.getByRole("link", { name: /^\[데모\]/ }).click();
  await page.getByRole("searchbox", { name: "클럽 이름" }).fill("매화");
  await page.getByRole("button", { name: "클럽 경기 찾기" }).click();
  await expect(page).toHaveURL(/\/club\?club=/);
  await expect(page.getByText(/경기를 시간순으로 보여요/)).toBeVisible();
  await expect(page.getByText(/가상매화/).first()).toBeVisible();
});
