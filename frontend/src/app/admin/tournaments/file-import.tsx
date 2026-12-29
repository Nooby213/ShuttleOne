"use client";

import { type ChangeEvent, useState, useTransition } from "react";

import { formatRange } from "@/lib/dates";
import { countOutcomes, type ImportOutcome, type ImportResult } from "@/lib/manual-entry";

import { importFile } from "./actions";

const MAX_BYTES = 1_000_000;

const OUTCOMES: Record<ImportOutcome, string> = {
  created: "새로 등록",
  updated: "내용 바뀜",
  unchanged: "그대로",
  invalid: "고쳐야 해요",
};

function summary({ saved, rows }: ImportResult): string {
  const { created, updated, unchanged, invalid } = countOutcomes(rows);
  const parts = [
    created && `새 대회 ${created}개`,
    updated && `내용이 바뀐 대회 ${updated}개`,
    unchanged && `그대로인 대회 ${unchanged}개`,
    invalid && `${saved ? "저장하지 않은" : "고쳐야 하는"} 줄 ${invalid}개`,
  ].filter(Boolean);
  return `${saved ? "저장했어요." : "아직 저장하지 않았어요."} ${parts.join(", ")}`;
}

/** Shows what a file would change before anything is saved. */
export function FileImport() {
  const [chosen, setChosen] = useState<{ name: string; content: Blob } | null>(null);
  const [result, setResult] = useState<ImportResult | string | null>(null);
  const [pending, startTransition] = useTransition();

  function send(content: Blob, save: boolean) {
    const form = new FormData();
    form.set("file", content);
    startTransition(async () => {
      const answer = await importFile(form, save);
      startTransition(() => setResult(answer));
    });
  }

  async function choose(event: ChangeEvent<HTMLInputElement>) {
    const input = event.currentTarget;
    const file = input.files?.[0];
    if (!file) return;
    // Copied now, so that saving uses what was checked even if the file is edited in between.
    const content = file.size > MAX_BYTES ? null : new Blob([await file.arrayBuffer()]);
    input.value = ""; // choosing the corrected file again must count as a change
    setResult(content ? null : "파일은 1MB까지 올릴 수 있어요.");
    setChosen(content && { name: file.name, content });
    if (content) send(content, false);
  }

  const table = result && typeof result !== "string" ? result : null;
  const counts = table && countOutcomes(table.rows);
  const toSave = counts ? counts.created + counts.updated : 0;

  return (
    <div>
      <div className="flex flex-wrap gap-2">
        <label
          className={`cursor-pointer rounded-lg bg-navy px-4 py-2.5 font-bold text-white has-focus-visible:outline-3 has-focus-visible:outline-offset-2 has-focus-visible:outline-deadline ${pending ? "opacity-60" : ""}`}
        >
          파일 고르기
          <input
            type="file"
            accept=".xlsx,.csv"
            disabled={pending}
            onChange={choose}
            className="sr-only"
          />
        </label>
        <a
          href="/admin/tournaments/template"
          download
          className="rounded-lg border border-line bg-white px-4 py-2.5 font-bold hover:border-court"
        >
          엑셀 양식 받기
        </a>
      </div>

      <div role="status" className="mt-4 empty:hidden">
        {pending && <p>파일을 확인하고 있어요.</p>}
        {!pending && typeof result === "string" && <p className="font-bold">{result}</p>}
        {!pending && table && (
          <>
            <p className="font-bold">
              {chosen?.name}: {summary(table)}
            </p>
            {table.unused_columns.length > 0 && (
              <p className="mt-1 text-muted">
                쓰지 않은 열이 있어요: {table.unused_columns.join(", ")}
              </p>
            )}
          </>
        )}
      </div>

      {table && (
        <>
          <div className="mt-4 max-h-112 overflow-auto rounded-xl border border-line bg-white">
            <table className="w-full min-w-xl text-left">
              <thead className="text-sm text-muted">
                <tr>
                  {["줄", "대회", "날짜", "결과"].map((label) => (
                    <th key={label} scope="col" className="px-4 py-3 whitespace-nowrap">
                      {label}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {table.rows.map((row) => (
                  <tr key={row.row} className="border-t border-line align-top">
                    <td className="px-4 py-2.5 tabular-nums">{row.row}</td>
                    <td className="px-4 py-2.5">{row.title || "이름 없음"}</td>
                    <td className="px-4 py-2.5">
                      {row.start_date && row.end_date && formatRange(row.start_date, row.end_date)}
                    </td>
                    <td className="px-4 py-2.5">
                      <strong>{OUTCOMES[row.outcome]}</strong>
                      {row.problems.map((problem) => (
                        <span key={problem} className="block">
                          {problem}
                        </span>
                      ))}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {!table.saved && toSave > 0 && chosen && (
            <button
              type="button"
              disabled={pending}
              onClick={() => send(chosen.content, true)}
              className="mt-4 rounded-lg bg-navy px-5 py-2.5 font-bold text-white disabled:opacity-60"
            >
              {counts?.invalid ? `고칠 줄은 빼고 ${toSave}개 저장하기` : `${toSave}개 저장하기`}
            </button>
          )}
        </>
      )}
    </div>
  );
}
