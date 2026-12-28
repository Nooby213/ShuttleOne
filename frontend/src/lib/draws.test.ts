import { describe, expect, it } from "vitest";

import {
  type DrawSummary,
  drawName,
  drawProgress,
  type Match,
  matchPlace,
  matchTime,
  sideName,
} from "./draws";

const draw: DrawSummary = {
  id: "1",
  discipline: "XD",
  discipline_label: "혼복",
  label: "40대 A",
  team_count: 6,
  match_count: 9,
  finished_count: 0,
  complete: false,
  placements: [],
};

const side = { entry: null, name: null, placeholder: null, scores: [] };
const match: Match = {
  position: 0,
  stage: "GROUP",
  group_label: "1조",
  round_label: "1R",
  status: "SCHEDULED",
  winner: null,
  a: side,
  b: side,
  scheduled_at: "2026-12-26T15:05:00Z",
  venue: "가상관",
  court_label: "3코트",
};

describe("draws", () => {
  it("spells out known disciplines and keeps unknown ones", () => {
    expect(drawName(draw)).toBe("혼합복식 40대 A");
    expect(drawName({ ...draw, discipline: null, discipline_label: "단체전" })).toBe(
      "단체전 40대 A",
    );
  });

  it("says who won, or how far the draw is", () => {
    expect(drawProgress(draw)).toBe("9경기 예정");
    expect(drawProgress({ ...draw, finished_count: 4 })).toBe("9경기 중 4경기 종료");
    expect(drawProgress({ ...draw, finished_count: 9 })).toBe("9경기 모두 종료");
    expect(drawProgress({ ...draw, match_count: 0 })).toBe("경기 정보 없음");
    const placements = [{ placement: 1, name: "가상매화 (2)" }];
    expect(drawProgress({ ...draw, placements })).toBe("1위 가상매화 (2)");
  });

  it("shows Korean time, midnight included", () => {
    expect(matchTime("2026-12-26T15:05:00Z")).toBe("12/27(일) 00:05");
    expect(matchPlace(match)).toBe("12/27(일) 00:05 · 3코트");
    expect(matchPlace({ ...match, scheduled_at: null }, { venue: true })).toBe("가상관 · 3코트");
  });

  it("names a side that is not known yet", () => {
    expect(sideName(side, "SCHEDULED")).toBe("미정");
    expect(sideName(side, "BYE")).toBe("부전승");
    expect(sideName({ ...side, placeholder: "1조 1위" }, "SCHEDULED")).toBe("1조 1위");
  });
});
