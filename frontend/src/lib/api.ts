import "server-only";

import type { ClubMatches, DrawDetail, DrawList } from "./draws";
import type { PriceSeries, ProductDetail, ProductPage } from "./products";
import type { DistrictStatistics, RegistrationStatistics } from "./statistics";
import type { TournamentDetail, TournamentPage, TournamentSummary } from "./tournaments";

export type Region = { code: string; name: string; short_name: string };
export type DataMode = "demo" | "live";

const TIMEOUT_MS = 3000;
const MAX_CALENDAR_PAGES = 5;
const UUID = /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;

export class ApiError extends Error {
  constructor(
    path: string,
    readonly status: number,
    /** What went wrong, in words for the person using the site. */
    readonly detail: string | null = null,
  ) {
    super(`API ${path} responded ${status}`);
  }
}

export async function callApi(path: string, init: RequestInit = {}): Promise<Response> {
  const baseUrl = process.env.API_BASE_URL ?? "http://localhost:8000";
  const response = await fetch(`${baseUrl}/api/v1${path}`, {
    ...init,
    cache: "no-store",
    signal: init.signal ?? AbortSignal.timeout(TIMEOUT_MS),
  });
  if (!response.ok) throw new ApiError(path, response.status, await errorMessage(response));
  return response;
}

async function errorMessage(response: Response): Promise<string | null> {
  try {
    const body = (await response.json()) as { error?: { message?: unknown } };
    return typeof body.error?.message === "string" ? body.error.message : null;
  } catch {
    return null; // not our API's error format
  }
}

async function getJson(path: string): Promise<unknown> {
  return (await callApi(path)).json();
}

/** Returns null when the API is unavailable, so a page can say so instead of failing. */
export async function getRegions(): Promise<Region[] | null> {
  try {
    const body = (await getJson("/regions")) as { items: Region[] };
    return body.items;
  } catch (error) {
    console.error("failed to load regions", error);
    return null;
  }
}

/** Falls back to "demo", so the demo label can never disappear because of an outage. */
export async function getDataMode(): Promise<DataMode> {
  try {
    const body = (await getJson("/meta")) as { data_mode?: unknown };
    return body.data_mode === "live" ? "live" : "demo";
  } catch (error) {
    console.error("failed to load data mode", error);
    return "demo";
  }
}

/** Returns null when the API is unavailable or refuses the query. */
export async function getTournaments(query: URLSearchParams): Promise<TournamentPage | null> {
  try {
    return (await getJson(`/tournaments?${query}`)) as TournamentPage;
  } catch (error) {
    console.error("failed to load tournaments", error);
    return null;
  }
}

/** Follows the pages of one month. `complete` is false when a month has more than fits. */
export async function getAllTournaments(
  query: URLSearchParams,
): Promise<{ items: TournamentSummary[]; complete: boolean } | null> {
  const items: TournamentSummary[] = [];
  const params = new URLSearchParams(query);
  for (let page = 0; page < MAX_CALENDAR_PAGES; page++) {
    const body = await getTournaments(params);
    if (!body) return null;
    items.push(...body.items);
    if (!body.next_cursor) return { items, complete: true };
    params.set("cursor", body.next_cursor);
  }
  return { items, complete: false };
}

/** Tells a tournament that does not exist apart from an API that cannot answer. */
export async function getTournament(
  id: string,
): Promise<TournamentDetail | "not-found" | "unavailable"> {
  if (!UUID.test(id)) return "not-found";
  return getOne<TournamentDetail>(`/tournaments/${id}`);
}

/** Returns null when the API cannot answer, so the rest of the tournament page still shows. */
export async function getDraws(tournamentId: string): Promise<DrawList | null> {
  const draws = await getOne<DrawList>(`/tournaments/${tournamentId}/draws`);
  return typeof draws === "string" ? null : draws;
}

export async function getDraw(id: string): Promise<DrawDetail | "not-found" | "unavailable"> {
  if (!UUID.test(id)) return "not-found";
  return getOne<DrawDetail>(`/draws/${id}`);
}

export async function getClubMatches(
  tournamentId: string,
  club: string,
): Promise<ClubMatches | "not-found" | "unavailable"> {
  if (!UUID.test(tournamentId)) return "not-found";
  const query = new URLSearchParams({ club });
  return getOne<ClubMatches>(`/tournaments/${tournamentId}/club-matches?${query}`);
}

async function getOne<T>(path: string): Promise<T | "not-found" | "unavailable"> {
  try {
    return (await getJson(path)) as T;
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return "not-found";
    console.error("failed to load", path, error);
    return "unavailable";
  }
}

/** Returns null when the API is unavailable or refuses the query. */
export async function getProducts(query: URLSearchParams): Promise<ProductPage | null> {
  try {
    return (await getJson(`/products?${query}`)) as ProductPage;
  } catch (error) {
    console.error("failed to load products", error);
    return null;
  }
}

export async function getProduct(id: string): Promise<ProductDetail | "not-found" | "unavailable"> {
  if (!UUID.test(id)) return "not-found";
  return getOne<ProductDetail>(`/products/${id}`);
}

export async function getPriceHistory(id: string): Promise<PriceSeries[] | null> {
  try {
    return ((await getJson(`/products/${id}/prices`)) as { items: PriceSeries[] }).items;
  } catch (error) {
    console.error("failed to load prices", error);
    return null;
  }
}

/** An empty province means the whole country. */
export function getDistrictStatistics(province: string) {
  const query = province && `?${new URLSearchParams({ province })}`;
  return getOne<DistrictStatistics>(`/players/statistics/districts${query}`);
}

/** An empty year means the latest one. */
export function getRegistrationStatistics(year: string) {
  const query = year && `?${new URLSearchParams({ year })}`;
  return getOne<RegistrationStatistics>(`/players/statistics${query}`);
}
