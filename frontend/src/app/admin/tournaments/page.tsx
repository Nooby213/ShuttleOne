import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";

import { getManualTournaments, type ManualTournament } from "@/lib/admin";
import { getDataMode } from "@/lib/api";
import { formatRange, kstToday } from "@/lib/dates";

import { FileImport } from "./file-import";

export const metadata: Metadata = { title: "대회 직접 등록" };

function Entries({ items, live }: { items: ManualTournament[]; live: boolean }) {
  return (
    <ul className="divide-y divide-line rounded-xl border border-line bg-white">
      {items.map((item) => (
        <li key={item.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div>
            <strong>{item.title}</strong>
            <span className="block text-sm text-muted">
              {[
                formatRange(item.start_date, item.end_date),
                item.region,
                item.venue,
                item.cancelled && "취소됨",
              ]
                .filter(Boolean)
                .join(", ")}
            </span>
            {item.needs_review && (
              <Link
                href="/admin#candidates"
                className="block text-sm font-bold text-court underline"
              >
                다른 출처에도 비슷한 대회가 있어요. 같은 대회인지 확인하기
              </Link>
            )}
            {item.merged && (
              <span className="block text-sm text-muted">
                다른 출처의 대회와 합쳐져서 그쪽 정보가 보여요.
              </span>
            )}
          </div>
          <div className="flex gap-4 font-bold text-court underline">
            {live && (
              <Link href={`/tournaments/${item.id}`} aria-label={`${item.title} 보기`}>
                보기
              </Link>
            )}
            <Link href={`/admin/tournaments/${item.id}`} aria-label={`${item.title} 수정`}>
              수정
            </Link>
          </div>
        </li>
      ))}
    </ul>
  );
}

export default async function ManualTournamentsPage() {
  await connection();
  const [tournaments, dataMode] = await Promise.all([getManualTournaments(), getDataMode()]);
  if (!tournaments) notFound();
  const today = kstToday();
  const finished = tournaments.filter((item) => item.end_date < today).reverse();
  const upcoming = tournaments.filter((item) => item.end_date >= today);
  const live = dataMode === "live";

  return (
    <div className="mx-auto max-w-5xl space-y-12 px-5 py-8">
      <header>
        <Link href="/admin" className="font-bold text-court underline">
          관리
        </Link>
        <h1 className="mt-4 text-3xl font-extrabold">대회 직접 등록</h1>
        <p className="mt-2 text-muted">
          자동으로 가져오지 못하는 대회를 넣는 곳이에요. 여기서 등록한 대회는 자동 수집이 바꾸지
          않아요.
        </p>
        {!live && (
          <p role="note" className="mt-4 rounded-xl border-2 border-deadline bg-white p-4">
            지금은 가상 데이터를 보여 주는 설정이라, 등록한 대회가 대회 목록에는 나오지 않아요. 실제
            대회를 보려면 .env에서 SHUTTLEONE_DATA_MODE=live로 바꾸고 API를 다시 켜 주세요.
          </p>
        )}
        <Link
          href="/admin/tournaments/new"
          className="mt-5 inline-block rounded-lg bg-navy px-4 py-2.5 font-bold text-white"
        >
          대회 하나 등록하기
        </Link>
      </header>

      <section aria-labelledby="upload">
        <h2 id="upload" className="mb-2 text-2xl font-bold">
          파일로 여러 개 등록하기
        </h2>
        <p className="mb-4 text-muted">
          엑셀(.xlsx)이나 CSV 파일을 고르면 저장하기 전에 결과를 먼저 보여 줘요. 이름과 시작일이
          같은 대회는 내용만 바뀌고, 빈칸은 원래 내용을 그대로 둬요.
        </p>
        <FileImport />
      </section>

      <section aria-labelledby="entries">
        <h2 id="entries" className="mb-4 text-2xl font-bold">
          등록한 대회 ({tournaments.length})
        </h2>
        {tournaments.length === 0 && (
          <p className="rounded-xl border border-line bg-white p-5">아직 등록한 대회가 없어요.</p>
        )}
        {upcoming.length > 0 && <Entries items={upcoming} live={live} />}
        {finished.length > 0 && (
          <details className="mt-4">
            <summary className="mb-3 cursor-pointer font-bold">
              끝난 대회 {finished.length}개
            </summary>
            <Entries items={finished} live={live} />
          </details>
        )}
      </section>
    </div>
  );
}
