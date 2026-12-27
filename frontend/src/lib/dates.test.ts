import { expect, test } from "vitest";

import { formatRange, isDay, isMonth, kstToday, monthWeeks, shiftMonth } from "./dates";

test("today follows Korean time, not UTC", () => {
  expect(kstToday(new Date("2026-12-31T14:59:59Z"))).toBe("2026-12-31");
  expect(kstToday(new Date("2026-12-31T15:00:00Z"))).toBe("2027-01-01");
});

test("rejects dates that do not exist", () => {
  expect(isDay("2028-02-29")).toBe(true);
  expect(isDay("2027-02-29")).toBe(false);
  expect(isDay("2027-2-1")).toBe(false);
  expect(isMonth("2027-13")).toBe(false);
});

test("a range repeats the year only when it changes", () => {
  expect(formatRange("2027-01-16", "2027-01-16")).toBe("2027년 1월 16일(토)");
  expect(formatRange("2027-01-16", "2027-01-17")).toBe("2027년 1월 16일(토) ~ 1월 17일(일)");
  expect(formatRange("2026-12-31", "2027-01-01")).toBe("2026년 12월 31일(목) ~ 2027년 1월 1일(금)");
});

test("months cross year ends", () => {
  expect(shiftMonth("2026-12", 1)).toBe("2027-01");
  expect(shiftMonth("2027-01", -1)).toBe("2026-12");
});

test("weeks start on Sunday and cover the whole month", () => {
  const weeks = monthWeeks("2027-01"); // starts on a Friday, ends on a Sunday
  expect(weeks).toHaveLength(6);
  expect(weeks[0]?.[0]).toBe("2026-12-27");
  expect(weeks[5]?.[0]).toBe("2027-01-31");
  expect(monthWeeks("2026-02")).toHaveLength(4); // exactly four weeks
});
