import { expect, test } from "@playwright/test";

const NAMES = ["하늘", "바다", "들", "산", "강", "숲", "별", "달", "해", "비", "눈", "바람"];

test("a club runs a meeting from its list to the standings", async ({ page, isMobile }) => {
  const name = `가상 클럽 ${isMobile ? "모바일" : "데스크톱"} ${Date.now()}`;
  await page.goto("/");
  await page.getByRole("link", { name: "동호회", exact: true }).click();
  await page.getByLabel("이름").fill(name);
  await page.getByRole("button", { name: "만들기" }).click();
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();

  // A refused list stays in the box.
  const list = page.getByRole("textbox", { name: /한 줄에 한 명/ });
  await list.fill("하늘 B\n하늘 C");
  await page.getByRole("button", { name: "추가", exact: true }).click();
  await expect(page.getByText("같은 이름의 회원이 이미 있어요")).toBeVisible();
  await expect(list).toHaveValue("하늘 B\n하늘 C");
  await list.fill(NAMES.map((person, index) => `${person} ${"ABCD"[index % 4]}`).join("\n"));
  await page.getByRole("button", { name: "추가", exact: true }).click();
  await expect(page.getByRole("heading", { name: "회원 12명" })).toBeVisible();

  await page.getByRole("button", { name: "모임 만들기" }).click();
  await expect(page.getByRole("heading", { level: 1, name: /모임$/ })).toBeVisible();
  await page.getByRole("button", { name: "대진 짜기" }).click();
  await expect(page.getByText("지금 출석은 0명이에요")).toBeVisible();
  await page.getByRole("button", { name: "모두 선택" }).click();
  await expect(page.getByRole("heading", { name: "나온 사람 12명" })).toBeVisible();
  await page.getByLabel("전체 라운드 수").fill("3");
  await page.getByRole("button", { name: "대진 짜기" }).click();
  await expect(page.getByText("한 사람이 2경기씩 해요")).toBeVisible();

  // Swap someone who plays in the first round with someone who rests.
  const draft = page.getByRole("region", { name: "대진 미리보기" });
  const first = draft.getByRole("listitem").filter({ hasText: "1라운드" }).first();
  const people = first.getByRole("button");
  const [playing, resting] = [await people.first().innerText(), await people.last().innerText()];
  await people.first().click();
  await people.last().click();
  await expect(draft.getByText(`${playing}, ${resting} 자리를 바꿨어요`)).toBeVisible();
  await expect(people.first()).toHaveText(resting);

  await draft.getByRole("button", { name: "이 대진으로 정하기" }).click();
  const board = page.getByRole("region", { name: "대진과 점수" });
  await expect(board.getByText("지금 차례")).toBeVisible();
  const court = board.getByRole("form", { name: "1코트 점수" }).first();
  await court.getByRole("textbox").first().fill("26");
  await court.getByRole("textbox").last().fill("24");
  await court.getByRole("button", { name: "점수 저장" }).click();
  await expect(court.getByText("점수 규칙(25점, 듀스 없음)에 맞지 않는")).toBeVisible();
  await court.getByRole("textbox").first().fill("25");
  await court.getByRole("button", { name: "점수 저장" }).click();
  const standings = page.getByRole("region", { name: "순위" });
  await expect(
    standings.getByRole("row", { name: new RegExp(`1 ${resting} 1승 0패`) }),
  ).toBeVisible();

  // Two go home. The scored round stays, the rest is planned for ten.
  await page.getByText("남은 라운드 다시 짜기").click();
  const plan = page.getByRole("form", { name: "대진 짜기" });
  await plan.getByRole("checkbox", { name: /^눈/ }).uncheck();
  await plan.getByRole("checkbox", { name: /^바람/ }).uncheck();
  await expect(plan.getByLabel("다시 짤 곳")).toHaveValue("2");
  await plan.getByRole("button", { name: "대진 짜기" }).click();
  await expect(draft.getByRole("button", { name: "눈", exact: true })).toHaveCount(0);
  await draft.getByRole("button", { name: "이 대진으로 정하기" }).click();
  await expect(draft).toBeHidden();
  await expect(standings.getByRole("row")).toHaveCount(5);

  const width = await page.evaluate(() => document.documentElement.scrollWidth);
  expect(width).toBeLessThanOrEqual(page.viewportSize()!.width);

  await page.getByRole("link", { name }).click();
  await expect(page.getByText("10명, 6경기 중 1경기 끝")).toBeVisible();
  await expect(
    page.getByRole("row", { name: new RegExp(`${resting}.*1승 0패 100%`) }),
  ).toBeVisible();
  await page.getByText("동호회 지우기").click();
  await page.getByRole("button", { name: `${name} 지우기` }).click();
  await expect(page).toHaveURL("/clubs");
  await expect(page.getByRole("link", { name })).toHaveCount(0);
});
