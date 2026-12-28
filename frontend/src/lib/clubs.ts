export const GRADES = {
  S: "S",
  A: "A",
  B: "B",
  C: "C",
  D: "D",
  BEGINNER: "초심",
} as const;

export type Grade = keyof typeof GRADES;
export type MatchStatus = "SCHEDULED" | "FINISHED" | "CANCELLED";
export type Player = { id: string; name: string };

export type PlayRecord = {
  games: number;
  wins: number;
  losses: number;
  points_for: number;
  points_against: number;
};

export type ClubSummary = {
  id: string;
  name: string;
  member_count: number;
  session_count: number;
};

export type Member = {
  id: string;
  name: string;
  grade: Grade | null;
  active: boolean;
  session_count: number;
  record: PlayRecord;
};

export type SessionSummary = {
  id: string;
  held_on: string;
  venue: string | null;
  present_count: number;
  match_count: number;
  finished_count: number;
};

export type ClubDetail = {
  id: string;
  name: string;
  members: Member[];
  sessions: SessionSummary[];
};

export type Person = {
  participant_id: string | null;
  member_id: string | null;
  name: string;
  grade: Grade | null;
  present: boolean;
};

export type DrawSettings = { court_count: number; round_count: number; balanced: boolean };

export type PlannedMatch = { court: number; a: Player[]; b: Player[]; level_gap: number | null };
export type PlannedRound = { round: number; matches: PlannedMatch[]; bench: Player[] };

export type Draft = {
  id: string;
  version: number;
  outdated: boolean;
  from_round: number;
  settings: DrawSettings;
  rounds: PlannedRound[];
  fewest_games: number;
  most_games: number;
  repeated_partners: number;
};

export type ClubMatch = {
  id: string;
  court: number;
  status: MatchStatus;
  a: Player[];
  b: Player[];
  score_a: number | null;
  score_b: number | null;
  version: number;
  corrections: number;
};

export type Round = { round: number; matches: ClubMatch[]; bench: Player[] };
export type Standing = { rank: number; player: Player; record: PlayRecord };

export type SessionDetail = {
  id: string;
  club_id: string;
  club_name: string;
  held_on: string;
  venue: string | null;
  target_points: number;
  point_cap: number | null;
  version: number;
  people: Person[];
  settings: DrawSettings;
  draft: Draft | null;
  rounds: Round[];
  standings: Standing[];
};

const GRADE_WORDS: Record<string, Grade> = {
  S: "S",
  A: "A",
  B: "B",
  C: "C",
  D: "D",
  초심: "BEGINNER",
  초급: "BEGINNER",
  왕초심: "BEGINNER",
};

export function parseGrade(value: string): Grade | null {
  return GRADE_WORDS[value.toUpperCase().replace(/[조급]$/, "")] ?? GRADE_WORDS[value] ?? null;
}

/**
 * Reads a pasted list with one person per line, such as "김하늘 B", "2. 이바다, 초심" or "박들".
 * A last word that is not a grade belongs to the name.
 */
export function parseMembers(text: string): { name: string; grade: Grade | null }[] {
  return text.split("\n").flatMap((line) => {
    const words = line
      .replace(/^\s*(\d+\s*[.)]|[-*•])\s*/, "")
      .split(/[\s,/()]+/)
      .filter(Boolean);
    if (words.length === 0) return [];
    const grade = words.length > 1 ? parseGrade(words.at(-1) ?? "") : null;
    return [{ name: (grade ? words.slice(0, -1) : words).join(" "), grade }];
  });
}

export const teamName = (players: Player[]) => players.map((player) => player.name).join(" · ");

export function scoreRule(session: { target_points: number; point_cap: number | null }): string {
  const { target_points, point_cap } = session;
  return point_cap === null
    ? `${target_points}점, 듀스 없음`
    : `${target_points}점, 듀스는 ${point_cap}점까지`;
}

/** The round being played: the first one with a match that has no result yet. */
export function currentRound(rounds: Round[]): number | null {
  return (
    rounds.find((round) => round.matches.some((match) => match.status === "SCHEDULED"))?.round ??
    null
  );
}

/**
 * The rounds a new plan may start from. Rounds with a score stay. The last choice adds rounds after
 * the published ones. By default the round being played stays too, because people are on court.
 */
export function replanRounds(rounds: Round[]): { choices: number[]; suggested: number } {
  const last = rounds.at(-1)?.round ?? 0;
  const scored = rounds.findLast((round) =>
    round.matches.some((match) => match.status === "FINISHED"),
  );
  const first = (scored?.round ?? 0) + 1;
  const choices = Array.from({ length: last + 2 - first }, (_, index) => first + index);
  const current = currentRound(rounds);
  const suggested =
    scored === undefined ? first : Math.min(Math.max((current ?? last) + 1, first), last + 1);
  return { choices, suggested };
}

/** The plan as a message for the club's chat room. */
export function drawText(title: string, rounds: Pick<Round, "round" | "matches" | "bench">[]) {
  const blocks = rounds.map((round) =>
    [
      `${round.round}라운드`,
      ...round.matches
        .filter((match) => match.status !== "CANCELLED")
        .map((match) => {
          const score = match.status === "FINISHED" ? ` (${match.score_a}:${match.score_b})` : "";
          return `${match.court}코트 ${teamName(match.a)} vs ${teamName(match.b)}${score}`;
        }),
      ...(round.bench.length > 0 ? [`휴식 ${round.bench.map((p) => p.name).join(", ")}`] : []),
    ].join("\n"),
  );
  return [title, ...blocks].join("\n\n");
}
