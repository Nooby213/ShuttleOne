import { expect, test } from "vitest";

import {
  filterHref,
  listQuery,
  monthQuery,
  parseFilters,
  tournamentBadge,
  type TournamentSummary,
} from "./tournaments";

const TODAY = "2027-03-10";

test("filters survive a round trip through the URL", () => {
  const href =
    "/tournaments?q=%EB%B4%84&region=busan&region=gyeongnam&from=2027-04-01&to=2027-04-30&registration_status=OPEN&discipline=MD&grade=D&view=calendar&month=2027-04";
  const params = new URL(href, "http://x").searchParams;
  const raw = Object.fromEntries([...params.keys()].map((key) => [key, params.getAll(key)]));
  expect(filterHref(parseFilters(raw))).toBe(href);
});

test("drops values the API would refuse", () => {
  const filters = parseFilters({
    grade: ["D", "Z", "toString"],
    region: "../x",
    from: "2027-02-30",
    month: "2027-99",
    view: "map",
  });
  expect(filters.grade).toEqual(["D"]);
  expect(filterHref(filters)).toBe("/tournaments?grade=D");
});

test("a reversed date range is put in order", () => {
  expect(parseFilters({ from: "2027-05-01", to: "2027-04-01" })).toMatchObject({
    from: "2027-04-01",
    to: "2027-05-01",
  });
});

test("changing a filter returns to the first page", () => {
  const filters = parseFilters({ cursor: "abc", grade: "D" });
  expect(filterHref(filters, { grade: ["A"] })).toBe("/tournaments?grade=A");
});

test("the list starts today only when no date is chosen", () => {
  expect(listQuery(parseFilters({}), TODAY).get("from")).toBe(TODAY);
  const past = listQuery(parseFilters({ to: "2027-01-31" }), TODAY);
  expect(past.has("from")).toBe(false);
  expect(past.get("to")).toBe("2027-01-31");
});

test("the calendar asks for the whole month and ignores the list dates", () => {
  const query = monthQuery(parseFilters({ from: "2020-01-01", grade: "D" }), "2028-02");
  expect([query.get("from"), query.get("to")]).toEqual(["2028-02-01", "2028-02-29"]);
  expect(query.get("grade")).toBe("D");
});

const base: TournamentSummary = {
  id: "1",
  title: "[데모] 대회",
  data_mode: "DEMO",
  tournament_type: null,
  region: null,
  venue: null,
  start_date: "2027-04-03",
  end_date: "2027-04-04",
  registration_open_on: "2027-03-01",
  registration_close_on: "2027-03-20",
  status: "UPCOMING",
  registration_status: "OPEN",
  disciplines: [],
  grades: [],
};

test.each<[string, Partial<TournamentSummary>, string]>([
  ["open", {}, "접수 마감 10일 전"],
  ["last day", { registration_close_on: TODAY }, "오늘 접수 마감"],
  ["open past its date", { registration_close_on: "2027-03-01" }, "접수 중"],
  [
    "not open",
    { registration_status: "NOT_OPEN", registration_open_on: "2027-03-12" },
    "3월 12일(금) 접수 시작",
  ],
  ["unknown", { registration_status: "UNKNOWN" }, "접수 기간 미확인"],
  ["cancelled while open", { status: "CANCELLED" }, "대회 취소"],
  ["ongoing", { status: "ONGOING" }, "대회 진행 중"],
])("badge for %s", (_, changes, text) => {
  expect(tournamentBadge({ ...base, ...changes }, TODAY).text).toBe(text);
});
