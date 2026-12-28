import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";

import { ActionForm } from "@/components/action-form";
import { GradeSelect } from "@/components/grade-select";
import { type ClubDetail, GRADES, type Member } from "@/lib/clubs";
import { getClub } from "@/lib/clubs-api";
import { formatFullDay, kstToday } from "@/lib/dates";
import { danger, field, panel, primary, secondary, summary } from "@/lib/ui";

import { addMembers, createSession, deleteClub, editMember } from "../actions";

export const metadata: Metadata = { title: "동호회" };

function NewSession({ club }: { club: ClubDetail }) {
  return (
    <ActionForm
      action={createSession.bind(null, club.id)}
      label="새 모임"
      className="grid gap-4 sm:grid-cols-2"
    >
      <label>
        <span className="block font-bold">날짜</span>
        <input
          type="date"
          name="held_on"
          required
          defaultValue={kstToday()}
          className={`mt-1 w-full ${field}`}
        />
      </label>
      <label>
        <span className="block font-bold">장소 (선택)</span>
        <input
          name="venue"
          maxLength={100}
          defaultValue={club.sessions[0]?.venue ?? ""}
          autoComplete="off"
          className={`mt-1 w-full ${field}`}
        />
      </label>
      <label>
        <span className="block font-bold">목표 점수</span>
        <input
          name="target_points"
          inputMode="numeric"
          required
          defaultValue={25}
          className={`mt-1 w-full ${field}`}
        />
      </label>
      <label>
        <span className="block font-bold">듀스 상한 (비우면 듀스 없음)</span>
        <input
          name="point_cap"
          inputMode="numeric"
          placeholder="예: 30"
          className={`mt-1 w-full ${field}`}
        />
      </label>
      <div className="sm:col-span-2">
        <button className={primary}>모임 만들기</button>
      </div>
    </ActionForm>
  );
}

function MemberRow({ clubId, member }: { clubId: string; member: Member }) {
  const { record } = member;
  return (
    <tr className="border-t border-line align-top">
      <th
        scope="row"
        // A closed <details> gives the row no name of its own.
        aria-label={member.name}
        className="py-3 pr-3 pl-5 text-left font-normal"
      >
        <details>
          <summary className="cursor-pointer font-bold">
            {member.name}
            <span className="ml-2 text-sm font-normal text-muted">
              {member.grade ? GRADES[member.grade] : "급수 없음"}
            </span>
          </summary>
          <div className="mt-3">
            <ActionForm
              action={editMember.bind(null, clubId, member.id)}
              label={`${member.name} 고치기`}
              className="flex flex-wrap items-center gap-2"
            >
              <input
                aria-label="이름"
                name="name"
                required
                maxLength={20}
                defaultValue={member.name}
                autoComplete="off"
                className={`w-32 ${field}`}
              />
              <GradeSelect defaultValue={member.grade} />
              <button name="do" value="save" className={secondary}>
                저장
              </button>
              <button name="do" value="leave" className={secondary}>
                내보내기
              </button>
            </ActionForm>
          </div>
        </details>
      </th>
      <td className="px-3 py-3 text-right tabular-nums">{member.session_count}</td>
      <td className="px-3 py-3 text-right tabular-nums">{record.games}</td>
      <td className="px-3 py-3 text-right whitespace-nowrap tabular-nums">
        {record.wins}승 {record.losses}패
      </td>
      <td className="py-3 pr-5 pl-3 text-right tabular-nums">
        {record.games > 0 ? `${Math.round((record.wins / record.games) * 100)}%` : ""}
      </td>
    </tr>
  );
}

export default async function ClubPage({ params }: { params: Promise<{ clubId: string }> }) {
  await connection();
  const club = await getClub((await params).clubId);
  if (club === "off") notFound();
  if (club === "unavailable") {
    return (
      <p role="alert" className="mx-auto max-w-5xl px-5 py-8">
        동호회를 불러오지 못했어요. 잠시 후 새로고침해 주세요.
      </p>
    );
  }
  const active = club.members.filter((member) => member.active);
  const former = club.members.filter((member) => !member.active);
  return (
    <div className="mx-auto max-w-5xl space-y-10 px-5 py-8">
      <div>
        <Link href="/clubs" className="font-bold text-court underline">
          동호회
        </Link>
        <h1 className="mt-1 text-3xl font-extrabold">{club.name}</h1>
      </div>

      {active.length > 0 && (
        <section aria-labelledby="sessions">
          <h2 id="sessions" className="text-2xl font-bold">
            모임
          </h2>
          {club.sessions.length > 0 && (
            <ul className="mt-4 divide-y divide-line rounded-xl border border-line bg-white">
              {club.sessions.map((session) => (
                <li key={session.id} className="relative px-5 py-4 hover:bg-canvas/60">
                  <h3 className="font-bold">
                    <Link
                      href={`/clubs/${club.id}/sessions/${session.id}`}
                      className="after:absolute after:inset-0"
                    >
                      {formatFullDay(session.held_on)}
                      {session.venue && `, ${session.venue}`}
                    </Link>
                  </h3>
                  <p className="text-muted">
                    {session.match_count === 0
                      ? "아직 대진이 없어요"
                      : `${session.present_count}명, ${session.match_count}경기 중 ${session.finished_count}경기 끝`}
                  </p>
                </li>
              ))}
            </ul>
          )}
          <details open={club.sessions.length === 0} className={`mt-4 ${panel}`}>
            <summary className={summary}>새 모임</summary>
            <div className="mt-3">
              <NewSession club={club} />
            </div>
          </details>
        </section>
      )}

      <section aria-labelledby="members">
        <h2 id="members" className="text-2xl font-bold">
          회원 {active.length}명
        </h2>
        {active.length > 0 && (
          <div className="mt-4 overflow-x-auto rounded-xl border border-line bg-white">
            <table className="w-full">
              <thead className="text-sm whitespace-nowrap text-muted">
                <tr>
                  <th scope="col" className="py-3 pr-3 pl-5 text-left">
                    이름
                  </th>
                  <th scope="col" className="px-3 py-3 text-right">
                    모임
                  </th>
                  <th scope="col" className="px-3 py-3 text-right">
                    경기
                  </th>
                  <th scope="col" className="px-3 py-3 text-right">
                    승패
                  </th>
                  <th scope="col" className="py-3 pr-5 pl-3 text-right">
                    승률
                  </th>
                </tr>
              </thead>
              <tbody>
                {active.map((member) => (
                  <MemberRow key={member.id} clubId={club.id} member={member} />
                ))}
              </tbody>
            </table>
          </div>
        )}
        <details open={active.length === 0} className={`mt-4 ${panel}`}>
          <summary className={summary}>회원 추가</summary>
          <div className="mt-3">
            <ActionForm action={addMembers.bind(null, club.id)} label="회원 추가" clear>
              <label>
                <span className="font-bold">한 줄에 한 명, 급수는 이름 뒤에</span>
                <span className="block text-sm text-muted">
                  단체방의 명단을 그대로 붙여 넣어도 돼요. 급수는 S, A, B, C, D, 초심 중 하나이고
                  비워도 돼요.
                </span>
                <textarea
                  name="members"
                  required
                  rows={6}
                  placeholder={"김하늘 B\n이바다 초심\n박들"}
                  className={`mt-2 w-full max-w-md ${field}`}
                />
              </label>
              <button className={`mt-3 block ${primary}`}>추가</button>
            </ActionForm>
          </div>
        </details>
        {former.length > 0 && (
          <details className={`mt-4 ${panel}`}>
            <summary className={summary}>나간 회원 {former.length}명</summary>
            <p className="mt-2 text-sm text-muted">
              이름을 지우면 지난 대진에는 &lsquo;탈퇴 회원&rsquo;으로 남고, 되돌릴 수 없어요.
            </p>
            <ul className="mt-3 space-y-3">
              {former.map((member) => (
                <li key={member.id}>
                  <ActionForm
                    action={editMember.bind(null, club.id, member.id)}
                    label={member.name}
                    className="flex flex-wrap items-center gap-2"
                  >
                    <span className="mr-2 font-bold">{member.name}</span>
                    <button name="do" value="return" className={secondary}>
                      다시 들이기
                    </button>
                    <button name="do" value="erase" className={danger}>
                      이름 지우기
                    </button>
                  </ActionForm>
                </li>
              ))}
            </ul>
          </details>
        )}
      </section>

      <details>
        <summary className={summary}>동호회 지우기</summary>
        <p className="mt-2">회원, 모임, 경기 기록이 모두 지워지고 되돌릴 수 없어요.</p>
        <div className="mt-3">
          <ActionForm action={deleteClub.bind(null, club.id)}>
            <button className={danger}>{club.name} 지우기</button>
          </ActionForm>
        </div>
      </details>
    </div>
  );
}
