import { expect, test } from "@playwright/test";

// The decision is shared state, so one browser is enough.
test("a reviewer merges two reports of one tournament and undoes it", async ({
  page,
  isMobile,
}) => {
  test.skip(isMobile, "changes data that the desktop run also uses");
  const search = "/tournaments?q=%EA%B0%88%EB%A7%A4%EA%B8%B0&from=2027-05-01";
  const results = page.getByRole("listitem").getByRole("link", { name: /갈매기/ });

  await page.goto("/admin");
  for (const source of ["가상 출처 가", "가상 출처 나"]) {
    await page.getByRole("button", { name: `${source} 다시 가져오기` }).click();
    await expect(page.getByRole("row", { name: new RegExp(source) }).first()).toBeVisible();
  }
  await page.goto(search);
  await expect(results).toHaveCount(2);

  await page.goto("/admin");
  const card = page.getByRole("listitem").filter({ hasText: "갈매기" });
  await card.getByRole("button", { name: "합치고 가상 출처 가 정보 보여주기" }).click();
  await expect(card.getByText("합쳤어요")).toBeVisible();

  await page.goto(search);
  await expect(results).toHaveCount(1);
  await results.click();
  await expect(page.getByText("출처마다 다른 정보가 있어요")).toBeVisible();
  await expect(page.getByText("2027년 4월 18일(일)")).toBeVisible();

  await page.goto("/admin");
  await card.getByRole("button", { name: "되돌리기" }).click();
  await expect(card.getByRole("button", { name: "서로 다른 대회예요" })).toBeVisible();
  await page.goto(search);
  await expect(results).toHaveCount(2);
});
