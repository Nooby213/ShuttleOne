"use client";

import { useId, useState } from "react";

import { ActionForm, type FormAction } from "@/components/action-form";
import { type DrawSettings, GRADES, type Person } from "@/lib/clubs";
import { field, primary, secondary } from "@/lib/ui";

/** Who is there and how to play. One button does both, so a changed list is never forgotten. */
export function PlanForm({
  action,
  people,
  settings,
  rounds,
}: {
  action: FormAction;
  people: Person[];
  settings: DrawSettings;
  /** Null for the first plan. Later ones say which round they start from. */
  rounds: { choices: number[]; suggested: number } | null;
}) {
  // Only what was changed here, so that a guest added meanwhile arrives checked.
  const [changed, setChanged] = useState<Record<string, boolean>>({});
  const attendance = useId();

  const list = people.map((person) => {
    const id = person.member_id ?? person.participant_id ?? "";
    return { ...person, id, there: changed[id] ?? person.present };
  });
  const count = list.filter((person) => person.there).length;
  const all = list.length > 0 && count === list.length;

  return (
    <ActionForm action={action} className="space-y-5" label="대진 짜기">
      <div role="group" aria-labelledby={attendance}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 id={attendance} className="font-bold">
            나온 사람 <span aria-live="polite">{count}명</span>
          </h3>
          <button
            type="button"
            className={secondary}
            onClick={() => setChanged(Object.fromEntries(list.map((person) => [person.id, !all])))}
          >
            {all ? "모두 빼기" : "모두 선택"}
          </button>
        </div>
        <div className="mt-3 flex flex-wrap gap-2">
          {list.map((person) => (
            <label
              key={person.id}
              className="flex cursor-pointer items-center gap-2 rounded-lg border border-line px-3 py-2.5 has-checked:border-court has-checked:bg-mint/25"
            >
              <input
                type="checkbox"
                name={person.member_id ? "member" : "guest"}
                value={person.id}
                checked={person.there}
                onChange={(event) => setChanged({ ...changed, [person.id]: event.target.checked })}
                className="size-5 accent-court"
              />
              <span className="font-bold">{person.name}</span>
              <span className="text-sm text-muted">
                {[person.grade && GRADES[person.grade], !person.member_id && "게스트"]
                  .filter(Boolean)
                  .join(", ")}
              </span>
            </label>
          ))}
        </div>
      </div>

      <div className="flex flex-wrap items-end gap-4">
        <label>
          <span className="block font-bold">코트 수</span>
          <input
            name="court_count"
            inputMode="numeric"
            required
            defaultValue={settings.court_count}
            className={`mt-1 w-24 ${field}`}
          />
        </label>
        {rounds && (
          <label>
            <span className="block font-bold">다시 짤 곳</span>
            <select name="from_round" defaultValue={rounds.suggested} className={`mt-1 ${field}`}>
              {rounds.choices.map((round) => (
                <option key={round} value={round}>
                  {round}라운드부터
                </option>
              ))}
            </select>
          </label>
        )}
        <label>
          <span className="block font-bold">전체 라운드 수</span>
          <input
            key={rounds?.suggested}
            name="round_count"
            inputMode="numeric"
            required
            defaultValue={Math.max(settings.round_count, rounds?.suggested ?? 1)}
            className={`mt-1 w-32 ${field}`}
          />
        </label>
        <label className="flex items-center gap-2 py-2.5">
          <input
            type="checkbox"
            name="balanced"
            defaultChecked={settings.balanced}
            className="size-5 accent-court"
          />
          <span className="font-bold">급수를 섞어 두 팀 실력 맞추기</span>
        </label>
      </div>
      <button className={primary}>대진 짜기</button>
    </ActionForm>
  );
}
