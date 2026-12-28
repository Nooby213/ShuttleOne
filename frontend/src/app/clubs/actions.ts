"use server";

import { refresh } from "next/cache";
import { redirect } from "next/navigation";

import { parseMembers } from "@/lib/clubs";
import { changeClubs, getClubSession } from "@/lib/clubs-api";

const NOT_A_NUMBER = "숫자로 적어 주세요.";

const text = (form: FormData, name: string) => String(form.get(name) ?? "").trim();

function whole(form: FormData, name: string): number | null {
  const value = text(form, name);
  return /^\d{1,3}$/.test(value) ? Number(value) : null;
}

/** Shows the new state either way: a refusal often means that the page was out of date. */
async function change(...args: Parameters<typeof changeClubs>): Promise<string | null> {
  const result = await changeClubs(...args);
  refresh();
  return result.ok ? null : result.message;
}

export async function createClub(form: FormData): Promise<string | null> {
  const result = await changeClubs("POST", [], { name: text(form, "name") });
  if (!result.ok) return result.message;
  redirect(`/clubs/${result.id}`);
}

export async function deleteClub(clubId: string): Promise<string | null> {
  const result = await changeClubs("DELETE", [clubId]);
  if (!result.ok) return result.message;
  redirect("/clubs");
}

export async function addMembers(clubId: string, form: FormData): Promise<string | null> {
  const items = parseMembers(text(form, "members"));
  if (items.length === 0) return "이름을 한 줄에 한 명씩 적어 주세요.";
  if (items.some((item) => item.name.length > 20)) return "이름은 20자까지 적을 수 있어요.";
  return change("POST", [clubId, "members"], { items });
}

/** The button's value says what to do. */
export async function editMember(
  clubId: string,
  memberId: string,
  form: FormData,
): Promise<string | null> {
  const path = [clubId, "members", memberId];
  switch (form.get("do")) {
    case "save":
      return change("PATCH", path, {
        name: text(form, "name"),
        grade: text(form, "grade") || null,
      });
    case "leave":
      return change("PATCH", path, { active: false });
    case "return":
      return change("PATCH", path, { active: true });
    case "erase":
      return change("DELETE", path);
    default:
      return "알 수 없는 작업이에요.";
  }
}

export async function createSession(clubId: string, form: FormData): Promise<string | null> {
  const target = whole(form, "target_points");
  const cap = text(form, "point_cap") === "" ? null : whole(form, "point_cap");
  if (target === null || target < 5 || target > 50) return "목표 점수는 5점부터 50점까지예요.";
  if (text(form, "point_cap") !== "" && (cap === null || cap <= target || cap > 60)) {
    return "듀스 상한은 목표 점수보다 크고 60점 이하여야 해요.";
  }
  const result = await changeClubs("POST", [clubId, "sessions"], {
    held_on: text(form, "held_on"),
    venue: text(form, "venue") || null,
    target_points: target,
    point_cap: cap,
  });
  if (!result.ok) return result.message;
  redirect(`/clubs/${clubId}/sessions/${result.id}`);
}

export async function deleteSession(clubId: string, sessionId: string): Promise<string | null> {
  const result = await changeClubs("DELETE", [clubId, "sessions", sessionId]);
  if (!result.ok) return result.message;
  redirect(`/clubs/${clubId}`);
}

export async function addGuest(
  clubId: string,
  sessionId: string,
  form: FormData,
): Promise<string | null> {
  return change("POST", [clubId, "sessions", sessionId, "guests"], {
    name: text(form, "name"),
    grade: text(form, "grade") || null,
  });
}

/** Records who is there, then makes a preview for exactly those people. */
export async function makeDraw(
  clubId: string,
  sessionId: string,
  form: FormData,
): Promise<string | null> {
  const courts = whole(form, "court_count");
  const rounds = whole(form, "round_count");
  const from = whole(form, "from_round") ?? 1;
  if (courts === null || rounds === null) return NOT_A_NUMBER;
  if (courts < 1 || courts > 12) return "코트는 1개부터 12개까지예요.";
  if (rounds < 1 || rounds > 20) return "라운드는 1개부터 20개까지예요.";
  if (rounds < from) return `전체 라운드 수는 ${from} 이상이어야 해요.`;
  const path = [clubId, "sessions", sessionId];
  const attendance = await changeClubs("PUT", [...path, "attendance"], {
    member_ids: form.getAll("member"),
    guest_ids: form.getAll("guest"),
  });
  if (!attendance.ok) {
    refresh();
    return attendance.message;
  }
  const session = await getClubSession(clubId, sessionId);
  if (typeof session === "string") return "모임을 불러오지 못했어요. 새로고침해 주세요.";
  return change("POST", [...path, "draws"], {
    court_count: courts,
    round_count: rounds,
    balanced: form.get("balanced") !== null,
    from_round: from,
    expected_version: session.version,
  });
}

type DraftRef = { clubId: string; sessionId: string; drawId: string; version: number };

const draftPath = ({ clubId, sessionId, drawId }: DraftRef) => [
  clubId,
  "sessions",
  sessionId,
  "draws",
  drawId,
];

export async function swapPlayers(
  draft: DraftRef,
  round: number,
  firstId: string,
  secondId: string,
): Promise<string | null> {
  return change("POST", [...draftPath(draft), "swap"], {
    round,
    first_id: firstId,
    second_id: secondId,
    expected_version: draft.version,
  });
}

export async function publishDraw(draft: DraftRef): Promise<string | null> {
  return change("POST", [...draftPath(draft), "publish"], { expected_version: draft.version });
}

export async function discardDraw(draft: DraftRef): Promise<string | null> {
  return change("DELETE", draftPath(draft));
}

export async function saveResult(
  match: { clubId: string; sessionId: string; matchId: string; version: number },
  form: FormData,
): Promise<string | null> {
  const status = String(form.get("do"));
  const scores: { score_a?: number; score_b?: number } = {};
  if (status === "FINISHED") {
    const a = whole(form, "score_a");
    const b = whole(form, "score_b");
    if (a === null || b === null) return "두 팀의 점수를 모두 숫자로 적어 주세요.";
    Object.assign(scores, { score_a: a, score_b: b });
  }
  return change(
    "POST",
    [match.clubId, "sessions", match.sessionId, "matches", match.matchId, "result"],
    {
      status,
      ...scores,
      reason: text(form, "reason") || null,
      expected_version: match.version,
    },
  );
}
