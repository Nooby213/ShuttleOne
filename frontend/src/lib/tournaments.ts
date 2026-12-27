import { addDays, daysBetween, formatDay, isDay, isMonth, shiftMonth } from "./dates";

export const DISCIPLINES = {
  MS: "남자단식",
  WS: "여자단식",
  MD: "남자복식",
  WD: "여자복식",
  XD: "혼합복식",
} as const;

export const GRADES = {
  S: "S조",
  A: "A조",
  B: "B조",
  C: "C조",
  D: "D조",
  BEGINNER: "초심",
} as const;

export const REGISTRATION_STATUSES = {
  OPEN: "접수 중",
  NOT_OPEN: "접수 전",
  CLOSED: "접수 마감",
  UNKNOWN: "접수 기간 미확인",
} as const;

export const TOURNAMENT_TYPES = { AMATEUR: "생활체육", ELITE: "전문체육" } as const;

export type Discipline = keyof typeof DISCIPLINES;
export type Grade = keyof typeof GRADES;
export type RegistrationStatus = keyof typeof REGISTRATION_STATUSES;
export type TournamentStatus = "UPCOMING" | "ONGOING" | "FINISHED" | "CANCELLED" | "UNKNOWN";

export type TournamentSummary = {
  id: string;
  title: string;
  data_mode: "DEMO" | "LIVE";
  tournament_type: keyof typeof TOURNAMENT_TYPES | null;
  region: { code: string; name: string; short_name: string } | null;
  venue: string | null;
  start_date: string;
  end_date: string;
  registration_open_on: string | null;
  registration_close_on: string | null;
  status: TournamentStatus;
  registration_status: RegistrationStatus;
  disciplines: Discipline[];
  grades: Grade[];
};

export type Division = {
  id: string;
  discipline: Discipline | null;
  discipline_label: string;
  age_group: string | null;
  grade: Grade | null;
  grade_label: string | null;
  eligibility_text: string | null;
};

export type SourceConflict = {
  field: "start_date" | "end_date" | "registration_open_on" | "registration_close_on" | "status";
  source: string;
  value: string;
};

export type TournamentDetail = TournamentSummary & {
  organizer: string | null;
  rules_url: string | null;
  canonical_url: string | null;
  capabilities: string[];
  divisions: Division[];
  sources: { name: string; origin_url: string | null; observed_at: string }[];
  conflicts: SourceConflict[];
};

export type TournamentPage = {
  items: TournamentSummary[];
  total: number;
  next_cursor: string | null;
};

/** What the /tournaments URL holds. Every field survives a reload, a share and a view change. */
export type Filters = {
  q: string;
  region: string[];
  from: string;
  to: string;
  registration_status: RegistrationStatus[];
  discipline: Discipline[];
  grade: Grade[];
  view: "list" | "calendar";
  month: string;
  cursor: string;
};

type RawParams = Record<string, string | string[] | undefined>;

const many = (value: string | string[] | undefined) => [...new Set([value ?? []].flat())];
const one = (value: string | string[] | undefined) => many(value)[0] ?? "";

function known<K extends string>(value: string | string[] | undefined, options: Record<K, string>) {
  return many(value).filter((item): item is K => Object.hasOwn(options, item));
}

/** Reads the URL. Values that cannot be valid are dropped, because people edit and shorten URLs. */
export function parseFilters(params: RawParams): Filters {
  let from = isDay(one(params.from)) ? one(params.from) : "";
  let to = isDay(one(params.to)) ? one(params.to) : "";
  if (from && to && from > to) [from, to] = [to, from];
  return {
    q: one(params.q).trim().slice(0, 50),
    region: many(params.region)
      .filter((code) => /^[a-z-]{1,40}$/.test(code))
      .slice(0, 20),
    from,
    to,
    registration_status: known(params.registration_status, REGISTRATION_STATUSES),
    discipline: known(params.discipline, DISCIPLINES),
    grade: known(params.grade, GRADES),
    view: one(params.view) === "calendar" ? "calendar" : "list",
    month: isMonth(one(params.month)) ? one(params.month) : "",
    cursor: one(params.cursor).slice(0, 200),
  };
}

function append(params: URLSearchParams, values: Record<string, string | readonly string[]>) {
  for (const [key, value] of Object.entries(values)) {
    for (const item of [value].flat()) if (item) params.append(key, item);
  }
  return params;
}

/** A link to the list with some filters changed. It returns to the first page unless told not to. */
export function filterHref(filters: Filters, changes: Partial<Filters> = {}): string {
  const next = { ...filters, cursor: "", ...changes };
  const params = append(new URLSearchParams(), {
    ...next,
    view: next.view === "calendar" ? "calendar" : "",
  });
  return params.size ? `/tournaments?${params}` : "/tournaments";
}

export function activeFilterCount(filters: Filters): number {
  return (
    filters.region.length +
    filters.registration_status.length +
    filters.discipline.length +
    filters.grade.length +
    (filters.from || filters.to ? 1 : 0)
  );
}

/** With only open registrations selected, the useful order is which one closes first. */
export function sortsByDeadline(filters: Filters): boolean {
  return filters.registration_status.length === 1 && filters.registration_status[0] === "OPEN";
}

function sharedQuery(filters: Filters) {
  return {
    q: filters.q,
    region: filters.region,
    registration_status: filters.registration_status,
    discipline: filters.discipline,
    grade: filters.grade,
  };
}

/** Without dates the list starts today, so finished tournaments appear only when asked for. */
export function listQuery(filters: Filters, today: string): URLSearchParams {
  return append(new URLSearchParams(), {
    ...sharedQuery(filters),
    from: filters.from || (filters.to ? "" : today),
    to: filters.to,
    sort: sortsByDeadline(filters) ? "registration_close" : "",
    cursor: filters.cursor,
  });
}

export function monthQuery(filters: Filters, month: string): URLSearchParams {
  return append(new URLSearchParams(), {
    ...sharedQuery(filters),
    from: `${month}-01`,
    to: addDays(`${shiftMonth(month, 1)}-01`, -1),
    limit: "100",
  });
}

export type Badge = { text: string; tone: "open" | "live" | "soon" | "quiet" };

/** The one thing to know about a tournament right now. */
export function tournamentBadge(tournament: TournamentSummary, today: string): Badge {
  if (tournament.status === "CANCELLED") return { text: "대회 취소", tone: "quiet" };
  if (tournament.status === "ONGOING") return { text: "대회 진행 중", tone: "live" };
  if (tournament.status === "FINISHED") return { text: "대회 종료", tone: "quiet" };
  const { registration_open_on: opens, registration_close_on: closes } = tournament;
  switch (tournament.registration_status) {
    case "OPEN": {
      if (!closes) return { text: "접수 중", tone: "open" };
      const left = daysBetween(today, closes);
      if (left < 0) return { text: "접수 중", tone: "open" };
      if (left === 0) return { text: "오늘 접수 마감", tone: "soon" };
      return { text: `접수 마감 ${left}일 전`, tone: left <= 7 ? "soon" : "open" };
    }
    case "NOT_OPEN":
      return {
        text: opens && opens > today ? `${formatDay(opens)} 접수 시작` : "접수 전",
        tone: "quiet",
      };
    default:
      return { text: REGISTRATION_STATUSES[tournament.registration_status], tone: "quiet" };
  }
}
