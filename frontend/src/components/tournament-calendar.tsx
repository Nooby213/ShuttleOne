import Link from "next/link";

import { formatDay, formatMonth, monthWeeks, shiftMonth, weekday } from "@/lib/dates";
import {
  type Filters,
  filterHref,
  tournamentBadge,
  type TournamentSummary,
} from "@/lib/tournaments";

const MAX_PER_DAY = 2;

export function TournamentCalendar({
  tournaments,
  filters,
  month,
  today,
}: {
  tournaments: TournamentSummary[];
  filters: Filters;
  month: string;
  today: string;
}) {
  const weeks = monthWeeks(month);
  const dayHref = (day: string) => filterHref(filters, { view: "list", from: day, to: day });
  const monthLink =
    "rounded-lg border border-line bg-white px-4 py-2.5 font-bold hover:border-court";

  return (
    <>
      <div className="mb-4 flex items-center justify-between gap-2">
        <Link href={filterHref(filters, { month: shiftMonth(month, -1) })} className={monthLink}>
          이전 달
        </Link>
        <h2 className="text-xl font-bold">{formatMonth(month)}</h2>
        <Link href={filterHref(filters, { month: shiftMonth(month, 1) })} className={monthLink}>
          다음 달
        </Link>
      </div>
      <table className="w-full table-fixed border-collapse overflow-hidden rounded-xl bg-white">
        <caption className="sr-only">{formatMonth(month)} 대회 달력</caption>
        <thead>
          <tr>
            {weeks[0]?.map((day) => (
              <th key={day} scope="col" className="border border-line py-2 text-sm text-muted">
                {weekday(day)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {weeks.map((week) => (
            <tr key={week[0]}>
              {week.map((day) => {
                if (!day.startsWith(month)) {
                  return <td key={day} className="border border-line bg-canvas" />;
                }
                const held = tournaments.filter((t) => t.start_date <= day && day <= t.end_date);
                const number = (
                  <span
                    className={`inline-grid size-7 place-items-center rounded-full text-sm font-bold tabular-nums ${day === today ? "bg-navy text-white" : ""}`}
                  >
                    {Number(day.slice(8))}
                  </span>
                );
                return (
                  <td
                    key={day}
                    aria-current={day === today ? "date" : undefined}
                    className="h-16 border border-line p-0 align-top md:h-32"
                  >
                    {held.length === 0 ? (
                      <div className="p-1">{number}</div>
                    ) : (
                      <Link
                        href={dayHref(day)}
                        aria-label={`${formatDay(day)} 대회 ${held.length}개 보기`}
                        className="block h-full p-1 hover:bg-mint/15 md:h-auto"
                      >
                        {number}
                        <span className="block text-center text-sm font-bold text-court md:hidden">
                          {held.length}개
                        </span>
                      </Link>
                    )}
                    <ul className="hidden space-y-1 px-1 pb-1 md:block">
                      {held.slice(0, MAX_PER_DAY).map((tournament) => (
                        <li key={tournament.id}>
                          <Link
                            href={`/tournaments/${tournament.id}`}
                            title={tournament.title}
                            className="block rounded bg-canvas px-1.5 py-1 text-xs leading-snug hover:bg-mint/25"
                          >
                            <span className="block truncate font-bold">{tournament.title}</span>
                            <span className="block truncate text-muted">
                              {tournamentBadge(tournament, today).text}
                            </span>
                          </Link>
                        </li>
                      ))}
                      {held.length > MAX_PER_DAY && (
                        <li>
                          <Link
                            href={dayHref(day)}
                            className="block px-1.5 text-xs font-bold text-court underline"
                          >
                            {held.length - MAX_PER_DAY}개 더 보기
                          </Link>
                        </li>
                      )}
                    </ul>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
