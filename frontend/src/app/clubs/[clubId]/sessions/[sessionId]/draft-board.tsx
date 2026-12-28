"use client";

import { useState, useTransition } from "react";

import type { PlannedRound, Player } from "@/lib/clubs";

/** The preview. Choosing two people of one round trades their places. */
export function DraftBoard({
  rounds,
  swap,
}: {
  rounds: PlannedRound[];
  swap: (round: number, firstId: string, secondId: string) => Promise<string | null>;
}) {
  const [chosen, setChosen] = useState<{ round: number; player: Player } | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();

  function choose(round: number, player: Player) {
    setMessage(null);
    if (chosen?.round !== round) return setChosen({ round, player });
    setChosen(null);
    if (chosen.player.id === player.id) return;
    startTransition(async () => {
      try {
        const refusal = await swap(round, chosen.player.id, player.id);
        setMessage(refusal ?? `${chosen.player.name}, ${player.name} 자리를 바꿨어요.`);
      } catch {
        setMessage("바꾸지 못했어요. 잠시 후 다시 시도해 주세요.");
      }
    });
  }

  const person = (round: number, player: Player) => {
    const pressed = chosen?.round === round && chosen.player.id === player.id;
    return (
      <button
        key={player.id}
        type="button"
        disabled={pending}
        aria-pressed={pressed}
        onClick={() => choose(round, player)}
        className="rounded-lg border border-line bg-white px-3 py-2 font-bold hover:border-court aria-pressed:border-navy aria-pressed:bg-navy aria-pressed:text-white"
      >
        {player.name}
      </button>
    );
  };

  return (
    <div>
      <p role="status" className="min-h-6 text-muted">
        {message ??
          (chosen
            ? `${chosen.round}라운드에서 ${chosen.player.name} 자리에 넣을 사람을 고르세요.`
            : "두 사람을 차례로 누르면 같은 라운드 안에서 자리를 바꿔요.")}
      </p>
      <ol className="mt-3 grid gap-4 lg:grid-cols-2">
        {rounds.map((round) => (
          <li key={round.round} className="rounded-xl border border-line bg-canvas p-4">
            <h3 className="font-bold">{round.round}라운드</h3>
            <ul className="mt-2 space-y-3">
              {round.matches.map((match) => (
                <li key={match.court}>
                  <p className="text-sm text-muted">
                    {match.court}코트,{" "}
                    {match.level_gap === null
                      ? "급수를 모르는 사람이 있어 실력 차를 알 수 없음"
                      : match.level_gap === 0
                        ? "실력 차 없음"
                        : `급수 합 차이 ${match.level_gap}`}
                  </p>
                  <div className="mt-1 flex flex-wrap items-center gap-2">
                    {match.a.map((player) => person(round.round, player))}
                    <span className="px-1 text-muted">대</span>
                    {match.b.map((player) => person(round.round, player))}
                  </div>
                </li>
              ))}
            </ul>
            {round.bench.length > 0 && (
              <div className="mt-3 border-t border-line pt-3">
                <p className="text-sm text-muted">쉬는 사람</p>
                <div className="mt-1 flex flex-wrap gap-2">
                  {round.bench.map((player) => person(round.round, player))}
                </div>
              </div>
            )}
          </li>
        ))}
      </ol>
    </div>
  );
}
