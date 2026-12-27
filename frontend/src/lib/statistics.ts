export type StatisticsSource = {
  name: string;
  url: string;
  released_on: string;
  checked_at: string | null;
  stale: boolean;
};

type PersonCounts = { male_count: number; female_count: number; person_count: number };
export type DistrictCounts = PersonCounts & { label: string; club_count: number | null };
export type Snapshot = { observed_on: string; person_count: number; club_count: number | null };

export type RegistrationStatistics = {
  source: StatisticsSource;
  year: number;
  comparable_from: number | null;
  years: (PersonCounts & { year: number })[];
  regions: (PersonCounts & { region_label: string })[];
};

export type DistrictStatistics = {
  source: StatisticsSource;
  province: string | null;
  total: PersonCounts;
  club_count: number | null;
  ages: { age: number; person_count: number }[];
  provinces: DistrictCounts[];
  districts: DistrictCounts[];
  history: Snapshot[];
};

export type StatisticsQuery = { province: string; year: string };

type SearchParams = Record<string, string | string[] | undefined>;

const PATH = "/players/statistics";

export function parseStatisticsQuery(params: SearchParams): StatisticsQuery {
  const one = (value: string | string[] | undefined) =>
    (Array.isArray(value) ? value[0] : value)?.trim() ?? "";
  const year = one(params.year);
  return {
    province: one(params.province).slice(0, 20),
    year: /^(19|20)\d{2}$/.test(year) ? year : "",
  };
}

/** Keeps the other choice, and lands on the part of the page that changes. */
export function statisticsHref(
  query: StatisticsQuery,
  change: Partial<StatisticsQuery>,
  anchor: string,
): string {
  const next = { ...query, ...change };
  const params = new URLSearchParams();
  if (next.province) params.set("province", next.province);
  if (next.year) params.set("year", next.year);
  const search = params.toString();
  return `${PATH}${search && `?${search}`}#${anchor}`;
}

const number = new Intl.NumberFormat("ko-KR");

export const formatCount = (value: number) => number.format(value);

/** "+12", "-3" or "변화 없음". */
export function formatChange(value: number): string {
  if (value === 0) return "변화 없음";
  return `${value > 0 ? "+" : "-"}${formatCount(Math.abs(value))}`;
}

/** Years on both sides of a change in what was counted must not be compared. */
export function splitYears<T extends { year: number }>(
  years: T[],
  comparableFrom: number | null,
): { comparable: T[]; earlier: T[] } {
  if (comparableFrom === null) return { comparable: years, earlier: [] };
  return {
    comparable: years.filter((row) => row.year >= comparableFrom),
    earlier: years.filter((row) => row.year < comparableFrom),
  };
}
