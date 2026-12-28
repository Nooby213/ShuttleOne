import Link from "next/link";
import { connection } from "next/server";

import { RegionList } from "@/components/region-list";
import { TournamentList } from "@/components/tournament-list";
import { getRegions, getTournaments } from "@/lib/api";
import { getClubs } from "@/lib/clubs-api";
import { kstToday } from "@/lib/dates";

export default async function HomePage() {
  await connection();
  const today = kstToday();
  const [regions, closing, ongoing, clubs] = await Promise.all([
    getRegions(),
    getTournaments(
      new URLSearchParams({ registration_status: "OPEN", sort: "registration_close", limit: "4" }),
    ),
    getTournaments(new URLSearchParams({ status: "ONGOING", limit: "4" })),
    getClubs(),
  ]);

  return (
    <>
      <section className="relative overflow-hidden bg-navy text-white">
        <svg
          viewBox="0 0 400 300"
          className="absolute -right-24 bottom-0 h-full opacity-25 sm:right-0"
          fill="none"
          stroke="var(--color-mint)"
          strokeWidth="2"
          aria-hidden="true"
        >
          <path d="M120 20 H300 L390 290 H30 Z M210 20 V110 M210 170 V290 M90 110 H330 M70 170 H350" />
        </svg>
        <div className="relative mx-auto max-w-5xl px-5 py-16 sm:py-24">
          <h1 className="text-4xl leading-tight font-extrabold tracking-tight sm:text-6xl">
            배드민턴의 모든 것,
            <br />
            <span className="text-mint">하나로.</span>
          </h1>
          <p className="mt-5 max-w-md text-lg leading-relaxed text-white/80">
            지역과 급수에 맞는 대회를 찾고 접수 기간을 확인하세요.
          </p>
          <form action="/tournaments" role="search" className="mt-8 flex max-w-md gap-2">
            <input
              type="search"
              name="q"
              maxLength={50}
              aria-label="대회 검색"
              placeholder="대회 이름, 장소, 주최"
              className="min-w-0 flex-1 rounded-lg bg-white px-4 py-3 text-navy placeholder:text-muted"
            />
            <button type="submit" className="rounded-lg bg-mint px-5 py-3 font-bold text-navy">
              검색
            </button>
          </form>
        </div>
      </section>

      <div className="mx-auto max-w-5xl space-y-14 px-5 py-12">
        <section aria-labelledby="closing">
          <div className="flex items-baseline justify-between gap-4">
            <h2 id="closing" className="text-2xl font-bold">
              접수 마감이 가까운 대회
            </h2>
            <Link
              href="/tournaments?registration_status=OPEN"
              className="shrink-0 font-bold text-court underline"
            >
              접수 중 전체
            </Link>
          </div>
          <div className="mt-5">
            <TournamentList
              tournaments={closing?.items ?? null}
              today={today}
              empty="지금 접수 중인 대회가 없어요."
            />
          </div>
        </section>

        <section aria-labelledby="ongoing">
          <h2 id="ongoing" className="text-2xl font-bold">
            진행 중인 대회
          </h2>
          <div className="mt-5">
            <TournamentList
              tournaments={ongoing?.items ?? null}
              today={today}
              empty="오늘 열리는 대회가 없어요."
            />
          </div>
        </section>

        <section aria-labelledby="regions">
          <h2 id="regions" className="text-2xl font-bold">
            지역별 대회
          </h2>
          <div className="mt-5">
            <RegionList regions={regions} />
          </div>
        </section>

        {clubs !== "off" && (
          <section aria-labelledby="clubs">
            <h2 id="clubs" className="text-2xl font-bold">
              동호회 경기
            </h2>
            <p className="mt-2 text-muted">
              나온 사람과 코트 수에 맞춰 복식 대진을 짜고, 점수를 적으면 순위가 나와요.
            </p>
            <Link href="/clubs" className="mt-3 inline-block font-bold text-court underline">
              동호회 열기
            </Link>
          </section>
        )}
      </div>
    </>
  );
}
