import "server-only";

import { ApiError, callApi } from "./api";
import type { ClubDetail, ClubSummary, SessionDetail } from "./clubs";

const HEADERS = { "X-ShuttleOne-Admin": "1", "Content-Type": "application/json" };

/** "off" means there is no such club, or that local management is off, which is the default. */
async function get<T>(path: string): Promise<T | "off" | "unavailable"> {
  try {
    return (await (await callApi(`/clubs${path}`, { headers: HEADERS })).json()) as T;
  } catch (error) {
    // An ID in the address that is not a UUID is refused with 422.
    if (error instanceof ApiError && [404, 422].includes(error.status)) return "off";
    console.error("failed to load clubs", error);
    return "unavailable";
  }
}

const id = encodeURIComponent;

export async function getClubs(): Promise<ClubSummary[] | "off" | "unavailable"> {
  const body = await get<{ items: ClubSummary[] }>("");
  return typeof body === "string" ? body : body.items;
}

export const getClub = (clubId: string) => get<ClubDetail>(`/${id(clubId)}`);

export const getClubSession = (clubId: string, sessionId: string) =>
  get<SessionDetail>(`/${id(clubId)}/sessions/${id(sessionId)}`);

export type Change = { ok: true; id: string | null } | { ok: false; message: string };

/** Sends a change. A refusal comes back as a message for the person, an outage is thrown. */
export async function changeClubs(
  method: "POST" | "PUT" | "PATCH" | "DELETE",
  path: string[],
  body?: object,
): Promise<Change> {
  try {
    const response = await callApi(`/clubs${path.map((part) => `/${id(part)}`).join("")}`, {
      method,
      headers: HEADERS,
      body: body && JSON.stringify(body),
    });
    const created = response.status === 201 ? ((await response.json()) as { id: string }) : null;
    return { ok: true, id: created?.id ?? null };
  } catch (error) {
    if (!(error instanceof ApiError) || error.status >= 500) throw error;
    // The message of a validation error names fields, which means nothing on a page.
    const message =
      error.detail && error.detail.code !== "VALIDATION_ERROR"
        ? error.detail.message
        : "입력한 내용을 확인해 주세요.";
    return { ok: false, message };
  }
}
