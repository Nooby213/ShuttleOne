import { connection } from "next/server";

import { RegionList } from "@/components/region-list";
import { getRegions } from "@/lib/api";

const UPCOMING = [
  { title: "전국 대회", body: "지역, 날짜, 급수로 대회를 찾고 접수 기간을 확인해요." },
  { title: "대진표와 결과", body: "조별리그부터 결승까지 경기 순서와 점수를 봐요." },
  { title: "동호회 경기", body: "출석한 사람과 코트 수에 맞춰 복식 조를 자동으로 짜요." },
  { title: "용품 비교", body: "같은 모델과 옵션끼리 배송비까지 더해 비교해요." },
];

export default async function HomePage() {
  await connection();
  const regions = await getRegions();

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
            전국 대회와 우리 동호회 경기를 한곳에서 볼 수 있게 만들고 있어요.
          </p>
        </div>
      </section>

      <div className="mx-auto max-w-5xl space-y-14 px-5 py-12">
        <section aria-labelledby="upcoming">
          <h2 id="upcoming" className="text-2xl font-bold">
            준비 중인 기능
          </h2>
          <ol className="mt-5 divide-y divide-line border-y border-line">
            {UPCOMING.map((item) => (
              <li key={item.title} className="grid gap-1 py-4 sm:grid-cols-[12rem_1fr]">
                <h3 className="font-bold text-court">{item.title}</h3>
                <p className="text-muted">{item.body}</p>
              </li>
            ))}
          </ol>
        </section>

        <section aria-labelledby="regions">
          <h2 id="regions" className="text-2xl font-bold">
            대회를 찾을 수 있게 될 지역
          </h2>
          <div className="mt-5">
            <RegionList regions={regions} />
          </div>
        </section>
      </div>
    </>
  );
}
