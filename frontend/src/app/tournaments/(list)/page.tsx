import type { Metadata } from "next";
import Link from "next/link";

import { TournamentCalendar } from "@/components/tournament-calendar";
import { TournamentFilters } from "@/components/tournament-filters";
import { TournamentList } from "@/components/tournament-list";
import { getAllTournaments, getRegions, getTournaments } from "@/lib/api";
import { formatRange, formatFullDay, kstToday } from "@/lib/dates";
import {
  activeFilterCount,
  type Filters,
  filterHref,
  listQuery,
  monthQuery,
  parseFilters,
  sortsByDeadline,
} from "@/lib/tournaments";

export const metadata: Metadata = {
  title: "전국 대회",
  description: "지역, 날짜, 종목과 급수로 전국 배드민턴 대회를 찾아보세요.",
};

const linkStyle = "font-bold text-court underline";

function periodText({ from, to }: Filters): string {
  if (from && to) return formatRange(from, to);
  if (from) return `${formatFullDay(from)}부터`;
  if (to) return `${formatFullDay(to)}까지`;
  return "오늘부터";
}

async function ListView({ filters, today }: { filters: Filters; today: string }) {
  const page = await getTournaments(listQuery(filters, today));
  const byDeadline = sortsByDeadline(filters);
  return (
    <>
      {page && (
        <p className="mb-4 text-muted">
          {periodText(filters)} <strong className="text-navy">{page.total}개</strong>
          {byDeadline && ", 접수 마감이 가까운 순"}
        </p>
      )}
      <TournamentList
        tournaments={page && page.items}
        today={today}
        empty="조건에 맞는 대회가 없어요. 날짜나 지역을 넓혀 보세요."
        byMonth={!byDeadline}
      />
      <div className="mt-6 flex justify-center gap-6">
        {filters.cursor && (
          <Link href={filterHref(filters)} className={linkStyle}>
            처음으로
          </Link>
        )}
        {page?.next_cursor && (
          <Link href={filterHref(filters, { cursor: page.next_cursor })} className={linkStyle}>
            다음 대회 보기
          </Link>
        )}
      </div>
    </>
  );
}

async function CalendarView({ filters, today }: { filters: Filters; today: string }) {
  const month = filters.month || today.slice(0, 7);
  const result = await getAllTournaments(monthQuery(filters, month));
  if (!result) return <TournamentList tournaments={null} today={today} empty="" />;
  return (
    <>
      <TournamentCalendar
        tournaments={result.items}
        filters={filters}
        month={month}
        today={today}
      />
      {result.items.length === 0 && (
        <p className="mt-4 text-center text-muted">이 달에는 조건에 맞는 대회가 없어요.</p>
      )}
      {!result.complete && (
        <p role="note" className="mt-4 text-center text-muted">
          대회가 많아 일부만 표시했어요. 지역이나 급수로 좁혀 보세요.
        </p>
      )}
    </>
  );
}

export default async function TournamentsPage({ searchParams }: PageProps<"/tournaments">) {
  const filters = parseFilters(await searchParams);
  const today = kstToday();
  const regions = (await getRegions()) ?? [];
  const calendar = filters.view === "calendar";
  const View = calendar ? CalendarView : ListView;
  const tab = (active: boolean) =>
    `rounded-md px-4 py-2 font-bold ${active ? "bg-navy text-white" : "text-muted hover:text-navy"}`;

  return (
    <div className="mx-auto max-w-5xl px-5 py-8">
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-3xl font-extrabold">전국 대회</h1>
        <nav aria-label="보기 방식" className="flex rounded-lg border border-line bg-white p-1">
          <Link
            href={filterHref(filters, { view: "list" })}
            aria-current={calendar ? undefined : "page"}
            className={tab(!calendar)}
          >
            목록
          </Link>
          <Link
            href={filterHref(filters, { view: "calendar" })}
            aria-current={calendar ? "page" : undefined}
            className={tab(calendar)}
          >
            달력
          </Link>
        </nav>
      </div>
      {/* The key resets the inputs when the URL changes through a link or the back button. */}
      <TournamentFilters
        key={filterHref(filters)}
        filters={filters}
        regions={regions.map((region) => [region.code, region.short_name] as const)}
      />
      <p className="mt-3 mb-8 min-h-6 text-right">
        {(activeFilterCount(filters) > 0 || filters.q) && (
          <Link
            href={calendar ? "/tournaments?view=calendar" : "/tournaments"}
            className={linkStyle}
          >
            조건 모두 지우기
          </Link>
        )}
      </p>
      <View filters={filters} today={today} />
    </div>
  );
}
