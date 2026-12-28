import { describe, expect, it } from "vitest";

import { type ClubMatch, drawText, type MatchStatus, parseMembers, replanRounds } from "./clubs";

function match(status: MatchStatus, court = 1): ClubMatch {
  const player = (name: string) => ({ id: name, name });
  const done = status === "FINISHED";
  return {
    id: `${court}`,
    court,
    status,
    a: [player("가"), player("나")],
    b: [player("다"), player("라")],
    score_a: done ? 25 : null,
    score_b: done ? 20 : null,
    version: 1,
    corrections: 0,
  };
}

const rounds = (...statuses: MatchStatus[][]) =>
  statuses.map((matches, index) => ({
    round: index + 1,
    matches: matches.map((status, court) => match(status, court + 1)),
    bench: [],
  }));

describe("parseMembers", () => {
  it("reads names with and without a grade from a pasted list", () => {
    const text = "김하늘 B\n\n2. 이바다, 초심\n- 박들\r\n 최산/a조 \n정 강(D급)\nS";
    expect(parseMembers(text)).toEqual([
      { name: "김하늘", grade: "B" },
      { name: "이바다", grade: "BEGINNER" },
      { name: "박들", grade: null },
      { name: "최산", grade: "A" },
      { name: "정 강", grade: "D" },
      { name: "S", grade: null },
    ]);
  });
});

describe("replanRounds", () => {
  it("keeps rounds with a score, and by default the round on court", () => {
    const played = rounds(["FINISHED"], ["SCHEDULED"], ["SCHEDULED"]);
    expect(replanRounds(played)).toEqual({ choices: [2, 3, 4], suggested: 3 });
    // One court of round 1 is still playing.
    const half = rounds(["FINISHED", "SCHEDULED"], ["SCHEDULED"]);
    expect(replanRounds(half)).toEqual({ choices: [2, 3], suggested: 2 });
  });

  it("starts over when nothing was played, and adds rounds when all were", () => {
    expect(replanRounds(rounds(["SCHEDULED"], ["SCHEDULED"])).suggested).toBe(1);
    expect(replanRounds(rounds(["FINISHED"], ["FINISHED"]))).toEqual({
      choices: [3],
      suggested: 3,
    });
  });
});

describe("drawText", () => {
  it("writes courts, scores and who rests, without cancelled matches", () => {
    const [round] = rounds(["FINISHED", "CANCELLED", "SCHEDULED"]);
    expect(drawText("모임", [{ ...round!, bench: [{ id: "마", name: "마" }] }])).toBe(
      "모임\n\n1라운드\n1코트 가 · 나 vs 다 · 라 (25:20)\n3코트 가 · 나 vs 다 · 라\n휴식 마",
    );
  });
});
