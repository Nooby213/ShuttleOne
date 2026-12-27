import Link from "next/link";

import { formatMonth, formatRange, weekday } from "@/lib/dates";
import {
  type Badge,
  DISCIPLINES,
  GRADES,
  tournamentBadge,
  type TournamentSummary,
} from "@/lib/tournaments";

const TONES: Record<Badge["tone"], string> = {
  open: "bg-mint/25 text-court-deep",
  live: "bg-navy text-white",
  soon: "bg-deadline/25 text-navy",
  quiet: "bg-canvas text-muted",
};

export function StatusBadge({ badge }: { badge: Badge }) {
  return (
    <span
      className={`inline-block rounded-md px-2.5 py-1 text-sm font-bold whitespace-nowrap ${TONES[badge.tone]}`}
    >
      {badge.text}
    </span>
  );
}

function TournamentRow({ tournament, today }: { tournament: TournamentSummary; today: string }) {
  const { start_date: start, end_date: end, region } = tournament;
  const events = [
    tournament.disciplines.map((code) => DISCIPLINES[code]).join(", "),
    tournament.grades.map((code) => GRADES[code]).join(", "),
  ].filter(Boolean);

  return (
    <li className="relative grid grid-cols-[4.25rem_1fr] gap-x-4 px-4 py-4 hover:bg-canvas/60 sm:grid-cols-[4.25rem_1fr_auto] sm:px-5">
      <p className="text-center">
        <span className="sr-only">{formatRange(start, end)}</span>
        <span aria-hidden="true">
          <span className="block text-2xl leading-tight font-extrabold whitespace-nowrap tabular-nums">
            {Number(start.slice(5, 7))}.{Number(start.slice(8, 10))}
          </span>
          <span className="block text-sm text-muted">
            {start === end ? weekday(start) : `${weekday(start)}~${weekday(end)}`}
          </span>
        </span>
      </p>
      <div className="min-w-0">
        <h3 className="text-lg leading-snug font-bold">
          {/* The link covers the whole row, so the row is one large touch target. */}
          <Link href={`/tournaments/${tournament.id}`} className="after:absolute after:inset-0">
            {tournament.title}
          </Link>
        </h3>
        <p className="mt-1 text-muted">
          {region?.short_name ?? "지역 미확인"}, {tournament.venue ?? "장소 미확인"}
        </p>
        {events.map((line) => (
          <p key={line} className="text-sm text-muted">
            {line}
          </p>
        ))}
      </div>
      <div className="col-start-2 mt-2 sm:col-start-3 sm:mt-0">
        <StatusBadge badge={tournamentBadge(tournament, today)} />
      </div>
    </li>
  );
}

export function TournamentList({
  tournaments,
  today,
  empty,
  byMonth = false,
}: {
  tournaments: TournamentSummary[] | null;
  today: string;
  empty: string;
  byMonth?: boolean;
}) {
  if (tournaments === null) {
    return (
      <p role="alert" className="rounded-xl border border-line bg-white p-5">
        대회 정보를 불러오지 못했어요. 잠시 후 새로고침해 주세요.
      </p>
    );
  }
  if (tournaments.length === 0) {
    return <p className="rounded-xl border border-line bg-white p-5">{empty}</p>;
  }
  const groups = byMonth
    ? Map.groupBy(tournaments, (tournament) => tournament.start_date.slice(0, 7))
    : new Map([["", tournaments]]);
  return (
    <div className="space-y-8">
      {[...groups].map(([month, items]) => (
        <div key={month}>
          {month && <h2 className="mb-3 text-xl font-bold">{formatMonth(month)}</h2>}
          <ul className="divide-y divide-line overflow-hidden rounded-xl border border-line bg-white">
            {items.map((tournament) => (
              <TournamentRow key={tournament.id} tournament={tournament} today={today} />
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}
