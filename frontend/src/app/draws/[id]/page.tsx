import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { cache } from "react";

import { MatchCard } from "@/components/match";
import { getDraw } from "@/lib/api";
import { formatDateTime } from "@/lib/dates";
import { type DrawDetail, drawName, type Group, type Standing, venues } from "@/lib/draws";

const loadDraw = cache(getDraw);

export async function generateMetadata({ params }: PageProps<"/draws/[id]">): Promise<Metadata> {
  const draw = await loadDraw((await params).id);
  if (typeof draw === "string") return { title: "대진표" };
  return { title: `${drawName(draw)} 대진표, ${draw.tournament_title}` };
}

const number = "py-2 pl-3 text-right whitespace-nowrap tabular-nums";

function Standings({ label, rows }: { label: string; rows: Standing[] }) {
  return (
    <table className="w-full">
      <caption className="sr-only">{label} 순위</caption>
      <thead>
        <tr className="border-b border-line text-sm text-muted">
          <th scope="col" className="py-2 pr-3 text-left font-normal whitespace-nowrap">
            순위
          </th>
          <th scope="col" className="py-2 text-left font-normal">
            클럽
          </th>
          <th scope="col" className={`${number} font-normal`}>
            승패
          </th>
          <th scope="col" className={`${number} font-normal`}>
            득실
          </th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => {
          const difference = row.points_for - row.points_against;
          return (
            <tr key={row.entry} className="border-b border-line">
              <td className="py-2 pr-3 tabular-nums">{row.rank ?? "-"}</td>
              <th scope="row" className="py-2 text-left font-semibold">
                {row.name}
                {row.advanced && (
                  <span className="ml-1.5 text-sm whitespace-nowrap text-court">본선 진출</span>
                )}
              </th>
              <td className={number}>
                {row.won}승 {row.lost}패
              </td>
              <td className={number}>{difference > 0 ? `+${difference}` : difference}</td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

function GroupSection({ group, venue }: { group: Group; venue: boolean }) {
  return (
    <section aria-label={group.label}>
      <h3 className="mb-1 text-lg font-bold">{group.label}</h3>
      {group.standings.length > 0 && <Standings label={group.label} rows={group.standings} />}
      {group.matches.length > 0 && (
        <details className="mt-3">
          <summary className="cursor-pointer font-bold text-court">
            경기 {group.matches.length}개 보기
          </summary>
          <ul className="mt-3 space-y-2">
            {group.matches.map((match) => (
              <li key={match.position}>
                <MatchCard match={match} heading={match.round_label} venue={venue} />
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}

function Bracket({ rounds, venue }: { rounds: DrawDetail["rounds"]; venue: boolean }) {
  return (
    // Focusable, so that a keyboard can scroll it too.
    <div tabIndex={0} role="region" aria-label="본선 대진표" className="overflow-x-auto pb-3">
      <ol className="flex min-w-max gap-5">
        {rounds.map((round) => (
          <li key={round.label} className="flex w-64 flex-col">
            <h3 className="mb-2 font-bold">{round.label}</h3>
            {/* Each match sits between the two that lead to it. */}
            <ul className="flex flex-1 flex-col justify-around gap-2">
              {round.matches.map((match) => (
                <li key={match.position}>
                  <MatchCard match={match} venue={venue} />
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ol>
    </div>
  );
}

export default async function DrawPage({ params }: PageProps<"/draws/[id]">) {
  const draw = await loadDraw((await params).id);
  if (draw === "not-found") notFound();
  if (draw === "unavailable") {
    return (
      <div role="alert" className="mx-auto max-w-5xl px-5 py-20">
        <h1 className="text-3xl font-bold">대진표를 불러오지 못했어요</h1>
        <p className="mt-3 text-muted">잠시 후 새로고침해 주세요.</p>
      </div>
    );
  }
  const matches = [
    ...draw.groups.flatMap((group) => group.matches),
    ...draw.rounds.flatMap((round) => round.matches),
  ];
  const places = venues(matches);
  const finals = draw.groups.filter((group) => group.is_final);
  const groups = draw.groups.filter((group) => !group.is_final);
  const severalVenues = places.length > 1;

  return (
    <article className="mx-auto max-w-5xl px-5 py-8">
      <Link
        href={`/tournaments/${draw.tournament_id}#bracket`}
        className="font-bold text-court underline"
      >
        {draw.tournament_title}
      </Link>
      <h1 className="mt-4 text-3xl font-extrabold sm:text-4xl">{drawName(draw)}</h1>
      <p className="mt-3">
        {[
          draw.team_count && `${draw.team_count}팀`,
          `${draw.match_count}경기 중 ${draw.finished_count}경기 종료`,
          places.length === 1 && places[0],
        ]
          .filter(Boolean)
          .join(" · ")}
      </p>
      <p className="mt-1 text-sm text-muted">
        {formatDateTime(draw.observed_at)}에 {draw.source_name}에서 확인했어요.
        {!draw.complete && " 지금 점수와 다를 수 있어요."}
      </p>
      <p className="mt-3 text-sm text-muted">
        선수 이름은 저장하지 않아요. 같은 클럽이 여러 팀이면 번호로 구분해요.{" "}
        {draw.origin_url && (
          <a
            href={draw.origin_url}
            target="_blank"
            rel="noopener noreferrer"
            className="font-bold text-court underline"
          >
            원본에서 선수 확인 (외부 사이트)
          </a>
        )}
      </p>

      {draw.placements.length > 0 && (
        <section aria-labelledby="placements" className="mt-8">
          <h2 id="placements" className="mb-3 text-xl font-bold">
            입상
          </h2>
          <ol className="flex flex-wrap gap-x-8 gap-y-2">
            {draw.placements.map((row, index) => (
              <li key={index}>
                <span className="mr-2 font-extrabold text-court">{row.placement}위</span>
                <span className="font-semibold">{row.name}</span>
              </li>
            ))}
          </ol>
        </section>
      )}

      {(draw.rounds.length > 0 || finals.length > 0) && (
        <section aria-labelledby="knockout" className="mt-10">
          <h2 id="knockout" className="mb-3 text-xl font-bold">
            본선
          </h2>
          {finals.map((group) => (
            <div key={group.label} className="mb-6 max-w-xl">
              <GroupSection group={group} venue={severalVenues} />
            </div>
          ))}
          {draw.rounds.length > 0 && <Bracket rounds={draw.rounds} venue={severalVenues} />}
        </section>
      )}

      {groups.length > 0 && (
        <section aria-labelledby="groups" className="mt-10">
          <h2 id="groups" className="mb-3 text-xl font-bold">
            조별 경기
          </h2>
          <div className="grid items-start gap-x-10 gap-y-8 lg:grid-cols-2">
            {groups.map((group) => (
              <GroupSection key={group.label} group={group} venue={severalVenues} />
            ))}
          </div>
        </section>
      )}
    </article>
  );
}
