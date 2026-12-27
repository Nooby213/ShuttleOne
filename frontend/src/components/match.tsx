import { type Match, MATCH_STATUSES, type MatchSide, matchPlace, sideName } from "@/lib/draws";

function Team({ match, side, won }: { match: Match; side: MatchSide; won: boolean }) {
  const known = side.name !== null;
  return (
    <div className="flex items-baseline justify-between gap-3">
      <span className={won ? "font-bold" : known ? "" : "text-muted"}>
        {sideName(side, match.status)}
        {won && <span className="ml-1.5 text-sm font-bold text-court">승</span>}
      </span>
      <span className={`shrink-0 tabular-nums ${won ? "font-bold" : ""}`}>
        {side.scores.join("  ")}
      </span>
    </div>
  );
}

/** One match. `heading` says what the surrounding page does not, such as the round. */
export function MatchCard({
  match,
  heading,
  venue,
}: {
  match: Match;
  heading?: string;
  venue?: boolean;
}) {
  const bye = match.status === "BYE";
  const undecided = match.status === "FINISHED" && match.winner === null;
  const place = matchPlace(match, { venue });
  return (
    <div className="rounded-lg border border-line bg-white px-3 py-2.5">
      <p className="mb-1.5 flex flex-wrap justify-between gap-x-3 text-sm text-muted">
        <span>{[heading, place].filter(Boolean).join(" · ") || (bye ? "" : "시간 미확인")}</span>
        {match.status !== "FINISHED" && <span>{MATCH_STATUSES[match.status]}</span>}
        {undecided && <span>승자 미확인</span>}
      </p>
      {(["a", "b"] as const).map((key) => {
        const side = match[key];
        // The empty side of a bye says nothing that the label does not.
        if (bye && !side.name && !side.placeholder) return null;
        return (
          <Team key={key} match={match} side={side} won={match.winner === key.toUpperCase()} />
        );
      })}
    </div>
  );
}
