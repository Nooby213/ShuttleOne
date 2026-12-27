import Link from "next/link";

import { formatDateTime } from "@/lib/dates";
import { disciplineName, type DrawList, drawProgress } from "@/lib/draws";

export function ClubSearch({ tournamentId, club = "" }: { tournamentId: string; club?: string }) {
  return (
    <form
      action={`/tournaments/${tournamentId}/club`}
      role="search"
      className="flex max-w-md gap-2"
    >
      <input
        type="search"
        name="club"
        required
        maxLength={50}
        defaultValue={club}
        aria-label="클럽 이름"
        placeholder="클럽 이름"
        className="min-w-0 flex-1 rounded-lg border border-line bg-white px-4 py-2.5 placeholder:text-muted"
      />
      <button type="submit" className="rounded-lg bg-navy px-5 py-2.5 font-bold text-white">
        클럽 경기 찾기
      </button>
    </form>
  );
}

/** The draws of a tournament, grouped by discipline. */
export function Draws({ tournamentId, draws }: { tournamentId: string; draws: DrawList | null }) {
  if (draws === null) {
    return <p role="alert">대진표를 불러오지 못했어요. 잠시 후 새로고침해 주세요.</p>;
  }
  if (draws.items.length === 0 || draws.observed_at === null) {
    return <p className="text-muted">출처에서 확인한 대진표가 아직 없어요.</p>;
  }
  const groups = Map.groupBy(draws.items, disciplineName);
  return (
    <>
      <p className="mb-4 text-sm text-muted">
        {formatDateTime(draws.observed_at)} 이후에 출처에서 확인한 내용이에요. 지금 진행 상황과 다를
        수 있어요.
      </p>
      <ClubSearch tournamentId={tournamentId} />
      <div className="mt-6 grid items-start gap-x-10 gap-y-6 lg:grid-cols-2">
        {[...groups].map(([discipline, items]) => (
          <section key={discipline} aria-label={discipline}>
            <h3 className="mb-1 font-bold">{discipline}</h3>
            <ul className="divide-y divide-line border-y border-line">
              {items.map((draw) => (
                <li key={draw.id} className="grid grid-cols-[7rem_1fr] gap-4 py-2.5">
                  <Link href={`/draws/${draw.id}`} className="font-bold text-court underline">
                    {draw.label || discipline}
                  </Link>
                  <span className={draw.placements.length > 0 ? "" : "text-muted"}>
                    {drawProgress(draw)}
                  </span>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </>
  );
}
