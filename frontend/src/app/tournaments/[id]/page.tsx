import type { Metadata } from "next";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { cache, type ReactNode } from "react";

import { Draws } from "@/components/draw-list";
import { StatusBadge } from "@/components/tournament-list";
import { getDraws, getTournament } from "@/lib/api";
import { formatDateTime, formatFullDay, formatRange, kstToday } from "@/lib/dates";
import {
  type Division,
  type SourceConflict,
  REGISTRATION_STATUSES,
  TOURNAMENT_TYPES,
  tournamentBadge,
  type TournamentDetail,
} from "@/lib/tournaments";

const loadTournament = cache(getTournament);

export async function generateMetadata({
  params,
}: PageProps<"/tournaments/[id]">): Promise<Metadata> {
  const tournament = await loadTournament((await params).id);
  return { title: typeof tournament === "string" ? "대회" : tournament.title };
}

function registrationPeriod(tournament: TournamentDetail): string | null {
  const { registration_open_on: opens, registration_close_on: closes } = tournament;
  if (opens && closes) return formatRange(opens, closes);
  if (opens) return `${formatFullDay(opens)}부터, 마감일 미확인`;
  if (closes) return `${formatFullDay(closes)}까지, 시작일 미확인`;
  return null;
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-[6rem_1fr] gap-4 py-3">
      <dt className="text-muted">{label}</dt>
      <dd className="font-semibold">
        {children ?? <span className="font-normal text-muted">미확인</span>}
      </dd>
    </div>
  );
}

function ExternalLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className="font-bold text-court underline"
    >
      {children} (외부 사이트)
    </a>
  );
}

/** Divisions that differ only by grade share a row. */
function DivisionTable({ divisions }: { divisions: Division[] }) {
  if (divisions.length === 0) return <p className="text-muted">종목 정보가 아직 없어요.</p>;
  const rows = Map.groupBy(divisions, (division) =>
    JSON.stringify([division.discipline_label, division.age_group, division.eligibility_text]),
  );
  return (
    <table className="w-full border-collapse overflow-hidden rounded-xl bg-white text-left">
      <thead className="text-sm text-muted">
        <tr className="border-b border-line">
          <th scope="col" className="px-4 py-3">
            종목
          </th>
          <th scope="col" className="px-4 py-3">
            연령
          </th>
          <th scope="col" className="px-4 py-3">
            급수
          </th>
        </tr>
      </thead>
      <tbody className="divide-y divide-line">
        {[...rows].map(([key, group]) => {
          const first = group[0]!;
          const grades = group.flatMap((division) => division.grade_label ?? []);
          return (
            <tr key={key}>
              <th scope="row" className="px-4 py-3 align-top">
                {first.discipline_label}
                {first.eligibility_text && (
                  <span className="block text-sm font-normal text-muted">
                    {first.eligibility_text}
                  </span>
                )}
              </th>
              <td className="px-4 py-3 align-top">{first.age_group ?? "미확인"}</td>
              <td className="px-4 py-3 align-top">{grades.join(", ") || "미확인"}</td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

const CONFLICT_LABELS: Record<SourceConflict["field"], string> = {
  start_date: "대회 시작일",
  end_date: "대회 종료일",
  registration_open_on: "접수 시작일",
  registration_close_on: "접수 마감일",
  status: "대회 상태",
};

const STATUS_VALUES: Record<string, string> = {
  UPCOMING: "예정",
  ONGOING: "진행 중",
  FINISHED: "종료",
  CANCELLED: "취소",
  UNKNOWN: "미확인",
};

function Conflicts({ conflicts }: { conflicts: SourceConflict[] }) {
  if (conflicts.length === 0) return null;
  return (
    <div role="note" className="mt-6 rounded-xl border-2 border-deadline bg-white p-4">
      <p className="font-bold">출처마다 다른 정보가 있어요. 주최 측에 확인해 주세요.</p>
      <ul className="mt-2 space-y-1">
        {conflicts.map(({ field, source, value }) => (
          <li key={`${source} ${field}`}>
            {CONFLICT_LABELS[field]}:{" "}
            {field === "status" ? STATUS_VALUES[value] : formatFullDay(value)} ({source})
          </li>
        ))}
      </ul>
    </div>
  );
}

export default async function TournamentPage({ params }: PageProps<"/tournaments/[id]">) {
  const { id } = await params;
  const tournament = await loadTournament(id);
  if (tournament === "not-found") notFound();
  if (tournament === "unavailable") {
    return (
      <div role="alert" className="mx-auto max-w-5xl px-5 py-20">
        <h1 className="text-3xl font-bold">대회 정보를 불러오지 못했어요</h1>
        <p className="mt-3 text-muted">잠시 후 새로고침해 주세요.</p>
      </div>
    );
  }
  // A duplicate answers with the tournament it was merged into. The merge can be undone, so the
  // redirect is temporary.
  if (tournament.id !== id.toLowerCase()) redirect(`/tournaments/${tournament.id}`);
  const draws = await getDraws(tournament.id);
  const demo = tournament.data_mode === "DEMO";

  return (
    <article className="mx-auto max-w-5xl px-5 py-8">
      <Link href="/tournaments" className="font-bold text-court underline">
        대회 목록
      </Link>
      <header className="mt-6">
        <StatusBadge badge={tournamentBadge(tournament, kstToday())} />
        <h1 className="mt-3 text-3xl leading-tight font-extrabold sm:text-4xl">
          {tournament.title}
        </h1>
        <p className="mt-3 text-lg">{formatRange(tournament.start_date, tournament.end_date)}</p>
      </header>
      <Conflicts conflicts={tournament.conflicts} />

      <div className="mt-8 grid items-start gap-10 lg:grid-cols-2">
        <section aria-labelledby="overview">
          <h2 id="overview" className="mb-3 text-xl font-bold">
            대회 정보
          </h2>
          <dl className="divide-y divide-line border-y border-line">
            <Fact label="지역">{tournament.region?.name}</Fact>
            <Fact label="장소">{tournament.venue}</Fact>
            <Fact label="주최">{tournament.organizer}</Fact>
            <Fact label="구분">
              {tournament.tournament_type && TOURNAMENT_TYPES[tournament.tournament_type]}
            </Fact>
            <Fact label="접수 상태">
              {tournament.registration_status === "UNKNOWN"
                ? null
                : REGISTRATION_STATUSES[tournament.registration_status]}
            </Fact>
            <Fact label="접수 기간">{registrationPeriod(tournament)}</Fact>
            <Fact label="요강">
              {tournament.rules_url && (
                <ExternalLink href={tournament.rules_url}>요강 보기</ExternalLink>
              )}
            </Fact>
          </dl>
          {tournament.canonical_url && (
            <p className="mt-4">
              <ExternalLink href={tournament.canonical_url}>
                주최 측 페이지에서 접수 확인
              </ExternalLink>
            </p>
          )}
        </section>

        <section aria-labelledby="divisions">
          <h2 id="divisions" className="mb-3 text-xl font-bold">
            종목과 급수
          </h2>
          <DivisionTable divisions={tournament.divisions} />
        </section>
      </div>

      <section aria-labelledby="bracket" className="mt-10">
        <h2 id="bracket" className="mb-2 text-xl font-bold">
          대진표와 결과
        </h2>
        <Draws tournamentId={tournament.id} draws={draws} />
      </section>

      <section aria-labelledby="sources" className="mt-10 border-t border-line pt-6">
        <h2 id="sources" className="mb-2 text-xl font-bold">
          출처
        </h2>
        {tournament.sources.length === 0 && <p className="text-muted">출처 미확인</p>}
        <ul className="space-y-3">
          {tournament.sources.map((source) => (
            <li key={`${source.name} ${source.origin_url}`}>
              <strong>{source.name}</strong>
              <span className="block text-sm text-muted">
                {formatDateTime(source.observed_at)}에 확인한 정보예요.
              </span>
              {source.origin_url && <ExternalLink href={source.origin_url}>원본 보기</ExternalLink>}
            </li>
          ))}
        </ul>
        {demo && (
          <p className="mt-3 text-sm text-muted">
            지어낸 대회라서 원본 페이지가 없고 참가할 수도 없어요.
          </p>
        )}
      </section>
    </article>
  );
}
