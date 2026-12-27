import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";

import { BarTable } from "@/components/bar-table";
import { getDistrictStatistics, getRegistrationStatistics } from "@/lib/api";
import { formatDateTime, formatFullDay } from "@/lib/dates";
import {
  type DistrictStatistics,
  formatChange,
  formatCount,
  parseStatisticsQuery,
  type RegistrationStatistics,
  type Snapshot,
  splitYears,
  statisticsHref,
  type StatisticsQuery,
  type StatisticsSource,
} from "@/lib/statistics";

export const metadata: Metadata = {
  title: "선수 등록 현황",
  description: "지역, 성별, 연령대별 배드민턴 등록 선수 수와 클럽 수를 확인하세요.",
};

const linkStyle = "font-bold text-court underline";
const HISTORY_ROWS = 10;

function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section aria-labelledby={id} className="mt-12 scroll-mt-4 first-of-type:mt-8">
      <h2 id={id} className="text-2xl font-bold">
        {title}
      </h2>
      {children}
    </section>
  );
}

function Missing({ result }: { result: "not-found" | "unavailable" }) {
  if (result === "unavailable") {
    return (
      <p role="alert" className="mt-4 rounded-xl border border-line bg-white p-5">
        통계를 불러오지 못했어요. 잠시 후 새로고침해 주세요.
      </p>
    );
  }
  return (
    <p className="mt-4 rounded-xl border border-line bg-white p-5">
      보여줄 통계가 없어요. 아직 수집하지 않았거나 고른 조건에 자료가 없어요.{" "}
      <Link href="/players/statistics" className={linkStyle}>
        처음 화면으로
      </Link>
    </p>
  );
}

function SourceNote({ source, dateLabel }: { source: StatisticsSource; dateLabel: string }) {
  return (
    <div className="mt-4 text-sm text-muted">
      {source.stale && (
        <p role="note" className="mb-2 font-bold text-navy">
          한동안 새로 확인하지 못했어요. 지금 값과 다를 수 있어요.
        </p>
      )}
      <p>
        출처{" "}
        <a href={source.url} target="_blank" rel="noreferrer" className="underline">
          {source.name}
          <span className="sr-only"> (새 창)</span>
        </a>
      </p>
      <p>
        {dateLabel} {formatFullDay(source.released_on)}
        {source.checked_at && `, 마지막 확인 ${formatDateTime(source.checked_at)}`}
      </p>
    </div>
  );
}

function History({ history }: { history: Snapshot[] }) {
  const [latest] = history;
  if (!latest) return null;
  if (history.length === 1) {
    return (
      <div>
        <h3 className="text-lg font-bold">등록 인원 변화</h3>
        <p className="mt-2 text-muted">
          {formatFullDay(latest.observed_on)}부터 기록하고 있어요. 숫자가 바뀌면 여기에 쌓여요.
        </p>
      </div>
    );
  }
  return (
    <table className="w-full">
      <caption className="mb-2 text-left text-lg font-bold">등록 인원 변화</caption>
      <thead>
        <tr className="border-b border-line text-sm text-muted">
          <th scope="col" className="py-2 text-left font-normal">
            바뀐 날
          </th>
          <th scope="col" className="py-2 text-right font-normal">
            선수
          </th>
          <th scope="col" className="py-2 text-right font-normal">
            이전보다
          </th>
        </tr>
      </thead>
      <tbody>
        {history.slice(0, HISTORY_ROWS).map((row, index) => {
          const before = history[index + 1];
          return (
            <tr key={row.observed_on} className="border-b border-line tabular-nums">
              <th scope="row" className="py-2.5 text-left font-semibold">
                {formatFullDay(row.observed_on)}
              </th>
              <td className="py-2.5 text-right font-bold">{formatCount(row.person_count)}</td>
              <td className="py-2.5 text-right">
                {before ? formatChange(row.person_count - before.person_count) : "첫 기록"}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

function Members({ data, query }: { data: DistrictStatistics; query: StatisticsQuery }) {
  const { total, province } = data;
  const facts = [
    ["남자", `${formatCount(total.male_count)}명`],
    ["여자", `${formatCount(total.female_count)}명`],
    ["클럽", data.club_count === null ? "미확인" : `${formatCount(data.club_count)}곳`],
  ];
  const rows = (province ? data.districts : data.provinces).map((row) => ({
    label: row.label,
    value: row.person_count,
    male: row.male_count,
    female: row.female_count,
    clubs: row.club_count,
    href: province ? undefined : statisticsHref(query, { province: row.label }, "members"),
  }));
  return (
    <>
      {province && (
        <nav aria-label="시도 고르기" className="mt-4 flex flex-wrap gap-2">
          {[{ label: "" }, ...data.provinces].map(({ label }) => (
            <Link
              key={label}
              href={statisticsHref(query, { province: label }, "members")}
              aria-current={label === province ? "true" : undefined}
              className="rounded-lg border border-line bg-white px-3 py-2 text-sm font-semibold hover:border-court aria-current:border-navy aria-current:bg-navy aria-current:text-white"
            >
              {label || "전국"}
            </Link>
          ))}
        </nav>
      )}
      <div className="mt-5 rounded-xl border border-line bg-white p-5">
        <p className="font-bold">{province ?? "전국"} 등록 선수</p>
        <p className="text-5xl leading-tight font-extrabold">
          {formatCount(total.person_count)}
          <span className="text-2xl">명</span>
        </p>
        <dl className="mt-3 flex flex-wrap gap-x-8 gap-y-2">
          {facts.map(([label, value]) => (
            <div key={label} className="flex gap-2">
              <dt className="text-muted">{label}</dt>
              <dd className="font-bold">{value}</dd>
            </div>
          ))}
        </dl>
        <SourceNote source={data.source} dateLabel="기준일(수집한 날)" />
        <p className="mt-2 text-sm text-muted">
          이 출처에 등록된 사람만 센 숫자예요. 지역의 전체 동호인 수와는 달라요.
        </p>
      </div>
      <div className="mt-8 grid gap-x-10 gap-y-10 lg:grid-cols-[3fr_2fr]">
        <BarTable
          caption={province ? `${province} 시군구별` : "시도별"}
          labelHead="지역"
          valueHead="선수"
          rows={rows}
        />
        <div className="space-y-10">
          <BarTable
            caption="연령대별"
            labelHead="연령대"
            valueHead="선수"
            rows={data.ages.map((row) => ({ label: `${row.age}대`, value: row.person_count }))}
          />
          <History history={data.history} />
        </div>
      </div>
    </>
  );
}

function Registrations({ data, query }: { data: RegistrationStatistics; query: StatisticsQuery }) {
  const { comparable, earlier } = splitYears(data.years, data.comparable_from);
  const yearRows = (years: typeof data.years) =>
    years.toReversed().map((row) => ({
      label: `${row.year}년`,
      value: row.person_count,
      male: row.male_count,
      female: row.female_count,
      current: row.year === data.year,
      href: statisticsHref(query, { year: String(row.year) }, "registrations"),
    }));
  return (
    <>
      <p className="mt-3 max-w-2xl text-muted">
        위 통계와 세는 기준이 달라서 두 숫자를 더하거나 비교할 수 없어요. 가장 최근 연도는 한 해가
        끝나기 전에 나온 숫자일 수 있어요.
      </p>
      <SourceNote source={data.source} dateLabel="파일 수정일" />
      <div className="mt-8 grid gap-x-10 gap-y-10 lg:grid-cols-2">
        <div>
          <BarTable
            caption="연도별 전국"
            labelHead="연도"
            valueHead="선수"
            rows={yearRows(comparable)}
          />
          {data.comparable_from !== null && earlier.length > 0 && (
            <details className="mt-6" open={data.year < data.comparable_from}>
              <summary className="cursor-pointer font-bold text-court">
                {data.comparable_from - 1}년까지 보기
              </summary>
              <p className="my-3 text-muted">
                {data.comparable_from}년에 숫자가 크게 늘어 집계 범위가 바뀐 것으로 보여요. 출처에
                설명이 없어서 따로 보여드려요.
              </p>
              <BarTable
                caption={`${data.comparable_from - 1}년까지 전국`}
                labelHead="연도"
                valueHead="선수"
                rows={yearRows(earlier)}
              />
            </details>
          )}
        </div>
        <BarTable
          caption={`${data.year}년 시도별`}
          labelHead="지역"
          valueHead="선수"
          rows={data.regions.map((row) => ({
            label: row.region_label,
            value: row.person_count,
            male: row.male_count,
            female: row.female_count,
          }))}
        />
      </div>
    </>
  );
}

export default async function StatisticsPage({ searchParams }: PageProps<"/players/statistics">) {
  const query = parseStatisticsQuery(await searchParams);
  const [members, registrations] = await Promise.all([
    getDistrictStatistics(query.province),
    getRegistrationStatistics(query.year),
  ]);
  return (
    <div className="mx-auto max-w-5xl px-5 py-8">
      <h1 className="text-3xl font-extrabold">선수 등록 현황</h1>
      <Section id="members" title="지역별 선수와 클럽">
        {typeof members === "string" ? (
          <Missing result={members} />
        ) : (
          <Members data={members} query={query} />
        )}
      </Section>
      <Section id="registrations" title="대한체육회 경기인 등록">
        {typeof registrations === "string" ? (
          <Missing result={registrations} />
        ) : (
          <Registrations data={registrations} query={query} />
        )}
      </Section>
    </div>
  );
}
