import "server-only";

import { ApiError, callApi } from "./api";
import type { TournamentStatus } from "./tournaments";

export type AdminSource = {
  code: string;
  name: string;
  policy_status: "NOT_CHECKED" | "REQUESTED" | "APPROVED" | "REJECTED" | "EXPIRED";
  enabled: boolean;
  can_collect: boolean;
  last_success_at: string | null;
};

export type CollectionRun = {
  id: string;
  source_name: string;
  status: "RUNNING" | "SUCCEEDED" | "PARTIAL" | "FAILED" | "SKIPPED";
  started_at: string;
  created: number;
  updated: number;
  unchanged: number;
  failed: number;
};

export type CandidateTournament = {
  id: string;
  title: string;
  region: string | null;
  venue: string | null;
  organizer: string | null;
  start_date: string;
  end_date: string;
  registration_open_on: string | null;
  registration_close_on: string | null;
  status_override: TournamentStatus | null;
  division_count: number;
  sources: string[];
};

export type MergeCandidate = {
  id: string;
  title_similarity: number;
  same_venue: boolean;
  tournaments: CandidateTournament[];
  merged_id: string | null;
};

export type AdminData = {
  sources: AdminSource[];
  runs: CollectionRun[];
  pending: MergeCandidate[];
  approved: MergeCandidate[];
  rejected: MergeCandidate[];
};

const HEADERS = { "X-ShuttleOne-Admin": "1" };

/** Returns null when management is switched off, which is the default. */
export async function getAdminData(): Promise<AdminData | null> {
  const get = async (path: string) => (await callApi(`/admin${path}`, { headers: HEADERS })).json();
  try {
    const [sources, runs, pending, approved, rejected] = await Promise.all([
      get("/sources"),
      get("/collection-runs"),
      get("/merge-candidates?status=PENDING"),
      get("/merge-candidates?status=APPROVED"),
      get("/merge-candidates?status=REJECTED"),
    ]);
    return { sources, runs, pending, approved, rejected };
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return null;
    throw error;
  }
}

/** Returns false when someone else changed the same item first. */
export async function postAdmin(path: string, body?: object): Promise<boolean> {
  try {
    await callApi(`/admin${path}`, {
      method: "POST",
      headers: { ...HEADERS, "Content-Type": "application/json" },
      body: body && JSON.stringify(body),
    });
    return true;
  } catch (error) {
    if (error instanceof ApiError && [404, 409].includes(error.status)) return false;
    throw error;
  }
}
