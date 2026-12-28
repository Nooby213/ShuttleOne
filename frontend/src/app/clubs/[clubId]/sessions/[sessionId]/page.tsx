import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";

import { ActionForm } from "@/components/action-form";
import { GradeSelect } from "@/components/grade-select";
import {
  type ClubMatch,
  currentRound,
  type Draft,
  drawText,
  replanRounds,
  type Round,
  scoreRule,
  type SessionDetail,
  type Standing,
  teamName,
} from "@/lib/clubs";
import { getClubSession } from "@/lib/clubs-api";
import { formatFullDay } from "@/lib/dates";
import { danger, field, panel, primary, secondary, summary } from "@/lib/ui";

import {
  addGuest,
  deleteSession,
  discardDraw,
  makeDraw,
  publishDraw,
  saveResult,
  swapPlayers,
} from "../../../actions";
import { CopyButton } from "./copy-button";
import { DraftBoard } from "./draft-board";
import { PlanForm } from "./plan-form";

export const metadata: Metadata = { title: "동호회 모임" };

function Plan({ session }: { session: SessionDetail }) {
  const published = session.rounds.length > 0;
  const replan = published ? replanRounds(session.rounds) : null;
  return (
    <>
      <PlanForm
        action={makeDraw.bind(null, session.club_id, session.id)}
        people={session.people}
        settings={session.settings}
        rounds={replan}
      />
      <details className="mt-4">
        <summary className={summary}>명단에 없는 게스트 추가</summary>
        <div className="mt-2">
          <ActionForm
            action={addGuest.bind(null, session.club_id, session.id)}
            className="flex flex-wrap items-center gap-2"
            label="게스트 추가"
            clear
          >
            <input
              aria-label="게스트 이름"
              name="name"
              required
              maxLength={20}
              placeholder="이름이나 별칭"
              autoComplete="off"
              className={`w-40 ${field}`}
            />
            <GradeSelect />
            <button className={secondary}>추가</button>
          </ActionForm>
        </div>
      </details>
    </>
  );
}

function DraftSection({ session, draft }: { session: SessionDetail; draft: Draft }) {
  const ref = {
    clubId: session.club_id,
    sessionId: session.id,
    drawId: draft.id,
    version: draft.version,
  };
  const { fewest_games: fewest, most_games: most } = draft;
  return (
    <section aria-labelledby="draft">
      <h2 id="draft" className="text-2xl font-bold">
        대진 미리보기
      </h2>
      {draft.outdated ? (
        <p role="alert" className="mt-2 font-bold">
          짠 뒤에 나온 사람이나 대진이 바뀌었어요. 다시 짜 주세요.
        </p>
      ) : (
        <p className="mt-2">
          한 사람이 {fewest === most ? `${most}경기씩` : `${fewest}~${most}경기`} 해요.{" "}
          {draft.repeated_partners === 0
            ? "같은 사람과 두 번 한 팀이 되는 일은 없어요."
            : `두 번 이상 한 팀이 되는 짝이 ${draft.repeated_partners}쌍 있어요.`}
        </p>
      )}
      <div className="mt-2">
        <DraftBoard rounds={draft.rounds} swap={swapPlayers.bind(null, ref)} />
      </div>
      <div className="mt-4 flex flex-wrap gap-3">
        {!draft.outdated && (
          <ActionForm action={publishDraw.bind(null, ref)}>
            <button className={primary}>이 대진으로 정하기</button>
          </ActionForm>
        )}
        <ActionForm action={discardDraw.bind(null, ref)}>
          <button className={secondary}>버리기</button>
        </ActionForm>
      </div>
    </section>
  );
}

function MatchForm({ session, match }: { session: SessionDetail; match: ClubMatch }) {
  const finished = match.status === "FINISHED";
  return (
    <ActionForm
      action={saveResult.bind(null, {
        clubId: session.club_id,
        sessionId: session.id,
        matchId: match.id,
        version: match.version,
      })}
      label={`${match.court}코트 점수`}
      className="space-y-3"
    >
      {(["a", "b"] as const).map((side) => (
        <label key={side} className="flex items-center justify-between gap-3">
          <span className="font-bold">{teamName(match[side])}</span>
          <input
            name={`score_${side}`}
            inputMode="numeric"
            maxLength={2}
            autoComplete="off"
            defaultValue={match[`score_${side}`] ?? ""}
            className={`w-16 text-center text-lg font-bold tabular-nums ${field}`}
          />
        </label>
      ))}
      {finished && (
        <input
          aria-label="고치는 이유 (선택)"
          name="reason"
          maxLength={200}
          placeholder="고치는 이유 (선택)"
          className={`w-full ${field}`}
        />
      )}
      <div className="flex flex-wrap gap-2">
        <button name="do" value="FINISHED" className={secondary}>
          점수 저장
        </button>
        {finished ? (
          <button name="do" value="SCHEDULED" className={secondary}>
            점수 지우기
          </button>
        ) : (
          <button name="do" value="CANCELLED" className="px-2 py-2.5 text-muted underline">
            경기 취소
          </button>
        )}
      </div>
    </ActionForm>
  );
}

function MatchResult({ match }: { match: ClubMatch }) {
  const aWon = (match.score_a ?? 0) > (match.score_b ?? 0);
  return (
    <>
      {(["a", "b"] as const).map((side) => {
        const won = aWon === (side === "a");
        return (
          <p key={side} className="flex items-baseline justify-between gap-3 text-lg">
            <span className={won ? "font-bold" : ""}>
              {teamName(match[side])}
              {won && <span className="ml-1.5 text-sm font-bold text-court">승</span>}
            </span>
            <span className={`tabular-nums ${won ? "font-extrabold" : ""}`}>
              {match[`score_${side}`]}
            </span>
          </p>
        );
      })}
    </>
  );
}

function MatchBox({ session, match }: { session: SessionDetail; match: ClubMatch }) {
  return (
    <li className="rounded-lg border border-line bg-white p-4">
      <p className="mb-2 flex justify-between text-sm text-muted">
        <span>{match.court}코트</span>
        {match.corrections > 0 && <span>고친 기록 {match.corrections}번</span>}
      </p>
      {match.status === "SCHEDULED" && (
        <MatchForm key={match.version} session={session} match={match} />
      )}
      {match.status === "FINISHED" && (
        <>
          <MatchResult match={match} />
          <details key={match.version} className="mt-2">
            <summary className={summary}>고치기</summary>
            <div className="mt-2">
              <MatchForm session={session} match={match} />
            </div>
          </details>
        </>
      )}
      {match.status === "CANCELLED" && (
        <>
          <p className="text-muted">
            <span className="font-bold">취소</span> {teamName(match.a)} 대 {teamName(match.b)}
          </p>
          <ActionForm
            action={saveResult.bind(null, {
              clubId: session.club_id,
              sessionId: session.id,
              matchId: match.id,
              version: match.version,
            })}
          >
            <button name="do" value="SCHEDULED" className={`mt-2 ${secondary}`}>
              취소 되돌리기
            </button>
          </ActionForm>
        </>
      )}
    </li>
  );
}

function RoundBody({ session, round }: { session: SessionDetail; round: Round }) {
  return (
    <>
      <ul className="mt-3 grid gap-3 sm:grid-cols-2">
        {round.matches.map((match) => (
          <MatchBox key={match.id} session={session} match={match} />
        ))}
      </ul>
      {round.bench.length > 0 && (
        <p className="mt-3">
          <span className="font-bold">쉬는 사람</span>{" "}
          {round.bench.map((player) => player.name).join(", ")}
        </p>
      )}
    </>
  );
}

function Rounds({ session }: { session: SessionDetail }) {
  const current = currentRound(session.rounds);
  const day = formatFullDay(session.held_on);
  return (
    <section aria-labelledby="rounds">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="rounds" className="text-2xl font-bold">
          대진과 점수
        </h2>
        <CopyButton text={drawText(`${session.club_name} ${day}`, session.rounds)}>
          글자로 복사
        </CopyButton>
      </div>
      <p className="mt-1 text-muted">
        {scoreRule(session)}. 셔틀원 동호회 경기이며 공식 대회 결과가 아니에요.
      </p>
      <ol className="mt-4 space-y-4">
        {session.rounds.map((round) => {
          const done = round.matches.every((match) => match.status !== "SCHEDULED");
          const now = round.round === current;
          return (
            <li
              key={round.round}
              className={`rounded-xl border p-4 ${now ? "border-2 border-court bg-mint/15" : "border-line"}`}
            >
              {done ? (
                <details>
                  <summary className="cursor-pointer text-lg font-bold">
                    {round.round}라운드 <span className="text-sm text-muted">끝</span>
                  </summary>
                  <RoundBody session={session} round={round} />
                </details>
              ) : (
                <>
                  <h3 className="text-lg font-bold">
                    {round.round}라운드{" "}
                    {now && <span className="text-sm text-court-deep">지금 차례</span>}
                  </h3>
                  <RoundBody session={session} round={round} />
                </>
              )}
            </li>
          );
        })}
      </ol>
    </section>
  );
}

function Standings({ standings }: { standings: Standing[] }) {
  return (
    <section aria-labelledby="standings">
      <h2 id="standings" className="text-2xl font-bold">
        순위
      </h2>
      <p className="mt-1 text-muted">
        이긴 경기, 득실차, 득점 순서로 정하고 모두 같으면 공동 순위예요.
      </p>
      <div className="mt-4 overflow-x-auto rounded-xl border border-line bg-white">
        <table className="w-full">
          <thead className="text-sm whitespace-nowrap text-muted">
            <tr>
              <th scope="col" className="py-3 pr-2 pl-4 text-left">
                순위
              </th>
              <th scope="col" className="px-2 py-3 text-left">
                이름
              </th>
              <th scope="col" className="px-2 py-3 text-right">
                승패
              </th>
              <th scope="col" className="py-3 pr-4 pl-2 text-right">
                득실
              </th>
            </tr>
          </thead>
          <tbody className="tabular-nums">
            {standings.map(({ rank, player, record }) => {
              const difference = record.points_for - record.points_against;
              return (
                <tr key={player.id} className="border-t border-line">
                  <td className="py-3 pr-2 pl-4 font-bold">{rank}</td>
                  <th scope="row" className="px-2 py-3 text-left">
                    {player.name}
                  </th>
                  <td className="px-2 py-3 text-right whitespace-nowrap">
                    {record.wins}승 {record.losses}패
                  </td>
                  <td className="py-3 pr-4 pl-2 text-right">
                    {difference > 0 ? `+${difference}` : difference}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export default async function SessionPage({
  params,
}: {
  params: Promise<{ clubId: string; sessionId: string }>;
}) {
  await connection();
  const { clubId, sessionId } = await params;
  const session = await getClubSession(clubId, sessionId);
  if (session === "off") notFound();
  if (session === "unavailable") {
    return (
      <p role="alert" className="mx-auto max-w-5xl px-5 py-8">
        모임을 불러오지 못했어요. 잠시 후 새로고침해 주세요.
      </p>
    );
  }
  const published = session.rounds.length > 0;
  return (
    <div className="mx-auto max-w-5xl space-y-10 px-5 py-8">
      <div>
        <Link href={`/clubs/${session.club_id}`} className="font-bold text-court underline">
          {session.club_name}
        </Link>
        <h1 className="mt-1 text-3xl font-extrabold">{formatFullDay(session.held_on)} 모임</h1>
        {session.venue && <p className="mt-1 text-muted">{session.venue}</p>}
      </div>

      {!published && (
        <section aria-label="나온 사람과 편성 조건" className={panel}>
          <Plan session={session} />
        </section>
      )}
      {session.draft && <DraftSection session={session} draft={session.draft} />}
      {published && (
        <details className={panel}>
          <summary className={summary}>사람이 바뀌었을 때 남은 라운드 다시 짜기</summary>
          <p className="mt-2 text-muted">
            앞 라운드의 대진과 점수는 그대로 두고, 그때까지 뛴 경기 수를 이어서 계산해요.
          </p>
          <div className="mt-4">
            <Plan session={session} />
          </div>
        </details>
      )}
      {published && <Rounds session={session} />}
      {session.standings.length > 0 && <Standings standings={session.standings} />}

      <details>
        <summary className={summary}>모임 지우기</summary>
        <p className="mt-2">이 모임의 대진과 점수가 모두 지워지고 되돌릴 수 없어요.</p>
        <div className="mt-3">
          <ActionForm action={deleteSession.bind(null, session.club_id, session.id)}>
            <button className={danger}>이 모임 지우기</button>
          </ActionForm>
        </div>
      </details>
    </div>
  );
}
