import { expect, test } from "vitest";

import { formatChange, parseStatisticsQuery, splitYears, statisticsHref } from "./statistics";

test("reads only a usable province and year from the URL", () => {
  expect(parseStatisticsQuery({ province: " 부산 ", year: "2025" })).toEqual({
    province: "부산",
    year: "2025",
  });
  expect(parseStatisticsQuery({ province: ["서울", "부산"], year: "20x5" })).toEqual({
    province: "서울",
    year: "",
  });
  expect(parseStatisticsQuery({})).toEqual({ province: "", year: "" });
});

test("a link changes one choice and keeps the other", () => {
  const query = { province: "부산", year: "2025" };
  expect(statisticsHref(query, { province: "" }, "members")).toBe(
    "/players/statistics?year=2025#members",
  );
  expect(statisticsHref(query, { year: "2024" }, "registrations")).toBe(
    `/players/statistics?province=${encodeURIComponent("부산")}&year=2024#registrations`,
  );
  expect(statisticsHref({ province: "", year: "" }, {}, "members")).toBe(
    "/players/statistics#members",
  );
});

test("never puts years from before a counting change next to later ones", () => {
  const years = [{ year: 2022 }, { year: 2023 }, { year: 2024 }];
  expect(splitYears(years, 2023)).toEqual({
    comparable: [{ year: 2023 }, { year: 2024 }],
    earlier: [{ year: 2022 }],
  });
  expect(splitYears(years, null)).toEqual({ comparable: years, earlier: [] });
});

test("writes changes with a sign", () => {
  expect([1234, -5, 0].map(formatChange)).toEqual(["+1,234", "-5", "변화 없음"]);
});
