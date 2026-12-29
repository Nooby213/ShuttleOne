import { readFile } from "node:fs/promises";

import { expect, test } from "@playwright/test";

// Entries are real data, so the demo's own list never shows them. The admin list does.
test("a tournament is entered, corrected by a file and deleted", async ({ page, isMobile }) => {
  test.skip(isMobile, "changes data that the desktop run also uses");
  const entries = page.getByRole("region", { name: /등록한 대회/ });

  await page.goto("/admin/tournaments");
  await page.getByRole("link", { name: "대회 하나 등록하기" }).click();
  await page.getByLabel("대회 이름").fill("시험용 등록 대회");
  await page.getByLabel("시작일", { exact: true }).fill("2099-05-08");
  await page.getByLabel("종료일").fill("2099-05-01");
  await page.getByLabel("지역").selectOption("부산");
  await page.getByLabel("종목과 급수").fill("남자복식 30대 A/B");
  await page.getByRole("button", { name: "저장하기" }).click();
  await expect(page.getByText("종료일이 시작일보다 빨라요.")).toBeVisible();
  // A refused save keeps what was typed.
  await expect(page.getByLabel("지역")).toHaveValue("busan");
  await page.getByLabel("종료일").fill("2099-05-09");
  await page.getByRole("button", { name: "저장하기" }).click();
  await expect(entries.getByText("시험용 등록 대회")).toBeVisible();

  const rows = [
    "대회명,시작일,장소",
    "시험용 등록 대회,2099-05-08,시험체육관",
    "시험용 잘못된 대회,내년,",
  ];
  await page.getByLabel("파일 고르기").setInputFiles({
    name: "tournaments.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(rows.join("\n")),
  });
  await expect(page.getByRole("row", { name: /3 시험용 잘못된 대회.*고쳐야 해요/ })).toBeVisible();
  await expect(entries.getByText("시험체육관")).toHaveCount(0);
  await page.getByRole("button", { name: "고칠 줄은 빼고 1개 저장하기" }).click();
  await expect(entries.getByText("시험체육관")).toBeVisible();

  await page.getByRole("link", { name: "시험용 등록 대회 수정" }).click();
  await expect(page.getByLabel("종목과 급수")).toHaveValue("남자복식 30대 A/B");
  await page.getByText("이 대회 삭제하기").click();
  await page.getByRole("button", { name: "삭제하기" }).click();
  await expect(page.getByRole("heading", { name: "대회 직접 등록" })).toBeVisible();
  await expect(entries.getByText("시험용 등록 대회")).toHaveCount(0);
});

test("the template downloads as an Excel file", async ({ page }) => {
  await page.goto("/admin/tournaments");
  const download = page.waitForEvent("download");
  await page.getByRole("link", { name: "엑셀 양식 받기" }).click();
  // Not the file name: a browser without a Korean locale cannot show it.
  const content = await readFile(await (await download).path());
  expect(content.subarray(0, 2).toString()).toBe("PK");
});
