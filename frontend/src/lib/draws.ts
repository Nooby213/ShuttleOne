import { type Discipline, DISCIPLINES } from "./tournaments";

export type MatchStatus = "SCHEDULED" | "IN_PROGRESS" | "FINISHED" | "BYE";
export type Side = "A" | "B";

export type MatchSide = {
  entry: number | null;
  name: string | null;
  placeholder: string | null;
  scores: number[];
};

export type Match = {
  position: number;
  stage: "GROUP" | "KNOCKOUT";
  group_label: string | null;
  round_label: string;
  status: MatchStatus;
  winner: Side | null;
  a: MatchSide;
  b: MatchSide;
  scheduled_at: string | null;
  venue: string | null;
  court_label: string | null;
};

export type Placement = { placement: number; name: string };

export type DrawSummary = {
  id: string;
  discipline: Discipline | null;
  discipline_label: string;
  label: string;
  team_count: number | null;
  match_count: number;
  finished_count: number;
  complete: boolean;
  placements: Placement[];
};

export type DrawList = { items: DrawSummary[]; observed_at: string | null };

export type Standing = {
  entry: number;
  name: string;
  rank: number | null;
  won: number;
  lost: number;
  points_for: number;
  points_against: number;
  advanced: boolean;
};

export type Group = { label: string; is_final: boolean; standings: Standing[]; matches: Match[] };

export type DrawDetail = DrawSummary & {
  tournament_id: string;
  tournament_title: string;
  source_name: string;
  origin_url: string | null;
  observed_at: string;
  groups: Group[];
  rounds: { label: string; matches: Match[] }[];
};

export type ClubMatches = {
  items: { draw_id: string; draw_label: string; match: Match }[];
  truncated: boolean;
};

/** Sources shorten the names, such as "혼복". A name that is not known stays as it is. */
export function disciplineName(draw: Pick<DrawSummary, "discipline" | "discipline_label">): string {
  return draw.discipline ? DISCIPLINES[draw.discipline] : draw.discipline_label;
}

export function drawName(draw: Pick<DrawSummary, "discipline" | "discipline_label" | "label">) {
  return `${disciplineName(draw)} ${draw.label}`.trim();
}

/** What a list says about a draw: who won, or how far it is. */
export function drawProgress(draw: DrawSummary): string {
  if (draw.placements.length > 0) {
    return draw.placements.map(({ placement, name }) => `${placement}위 ${name}`).join(", ");
  }
  if (draw.match_count === 0) return "경기 정보 없음";
  if (draw.finished_count === 0) return `${draw.match_count}경기 예정`;
  if (draw.finished_count === draw.match_count) return `${draw.match_count}경기 모두 종료`;
  return `${draw.match_count}경기 중 ${draw.finished_count}경기 종료`;
}

export function sideName(side: MatchSide, status: MatchStatus): string {
  return side.name ?? side.placeholder ?? (status === "BYE" ? "부전승" : "미정");
}

/** The state when the source was read. It is never called live, because it can be hours old. */
export const MATCH_STATUSES: Record<MatchStatus, string> = {
  SCHEDULED: "예정",
  IN_PROGRESS: "확인 당시 경기 중",
  FINISHED: "종료",
  BYE: "부전승",
};

const kstTime = new Intl.DateTimeFormat("ko-KR", {
  timeZone: "Asia/Seoul",
  month: "numeric",
  day: "numeric",
  weekday: "short",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
});

/** "12/27(일) 09:30" */
export function matchTime(instant: string): string {
  const parts = Object.fromEntries(
    kstTime.formatToParts(new Date(instant)).map(({ type, value }) => [type, value]),
  );
  const hour = parts.hour === "24" ? "00" : parts.hour;
  return `${parts.month}/${parts.day}(${parts.weekday}) ${hour}:${parts.minute}`;
}

/** When and where, without what the source did not say. */
export function matchPlace(match: Match, { venue = false } = {}): string {
  return [
    match.scheduled_at && matchTime(match.scheduled_at),
    venue && match.venue,
    match.court_label,
  ]
    .filter(Boolean)
    .join(" · ");
}

export function venues(matches: Match[]): string[] {
  return [...new Set(matches.flatMap((match) => match.venue ?? []))];
}
