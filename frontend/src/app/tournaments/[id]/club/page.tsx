import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { ClubSearch } from "@/components/draw-list";
import { MatchCard } from "@/components/match";
import { getClubMatches, getTournament } from "@/lib/api";

export const metadata: Metadata = { title: "클럽 경기" };

export default async function ClubPage({
  params,
  searchParams,
}: PageProps<"/tournaments/[id]/club">) {
  const { id } = await params;
  const value = [(await searchParams).club ?? ""].flat()[0] ?? "";
  const club = value.trim().slice(0, 50);
  const [tournament, found] = await Promise.all([
    getTournament(id),
    club ? getClubMatches(id, club) : null,
  ]);
  if (tournament === "not-found" || found === "not-found") notFound();
  const failed = tournament === "unavailable" || found === "unavailable";

  return (
    <div className="mx-auto max-w-5xl px-5 py-8">
      <Link href={`/tournaments/${id}#bracket`} className="font-bold text-court underline">
        {tournament === "unavailable" ? "대회로 돌아가기" : tournament.title}
      </Link>
      <h1 className="mt-4 mb-5 text-3xl font-extrabold">클럽 경기</h1>
      <ClubSearch tournamentId={id} club={club} />
      <div className="mt-8">
        {failed && <p role="alert">경기를 불러오지 못했어요. 잠시 후 새로고침해 주세요.</p>}
        {!failed && found && found.items.length === 0 && (
          <p>‘{club}’이 들어간 클럽의 경기를 찾지 못했어요. 이름을 짧게 줄여 보세요.</p>
        )}
        {!failed && found && found.items.length > 0 && (
          <>
            <p className="mb-4 text-muted">
              {found.truncated
                ? `경기가 많아서 앞의 ${found.items.length}개만 시간순으로 보여요. 클럽 이름을 더 자세히 적어 보세요.`
                : `${found.items.length}경기를 시간순으로 보여요.`}
            </p>
            <ol className="grid gap-4 lg:grid-cols-2">
              {found.items.map(({ draw_id, draw_label, match }) => (
                <li key={`${draw_id} ${match.position}`}>
                  <Link href={`/draws/${draw_id}`} className="font-bold text-court underline">
                    {draw_label}
                  </Link>
                  <div className="mt-1">
                    <MatchCard
                      match={match}
                      heading={[match.group_label, match.round_label].filter(Boolean).join(" ")}
                      venue
                    />
                  </div>
                </li>
              ))}
            </ol>
          </>
        )}
      </div>
    </div>
  );
}
