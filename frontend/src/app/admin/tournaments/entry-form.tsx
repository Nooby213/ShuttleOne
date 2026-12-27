"use client";

import Link from "next/link";
import { type ReactNode, useState, useTransition } from "react";

import type { EntryText } from "@/lib/manual-entry";

import { deleteEntry, saveEntry } from "./actions";

const control =
  "mt-1.5 block w-full rounded-lg border border-line bg-white px-3 py-2.5 font-normal";

function Field({
  label,
  hint,
  name,
  children,
}: {
  label: string;
  hint?: string;
  name: keyof EntryText;
  children: (attributes: { id: string; name: string; "aria-describedby"?: string }) => ReactNode;
}) {
  const hintId = hint && `${name}-hint`;
  return (
    <div>
      <label htmlFor={name} className="font-bold">
        {label}
      </label>
      {children({ id: name, name, "aria-describedby": hintId })}
      {hint && (
        <p id={hintId} className="mt-1 text-sm text-muted">
          {hint}
        </p>
      )}
    </div>
  );
}

export function EntryForm({
  id,
  entry,
  regions,
}: {
  id: string | null;
  entry: EntryText;
  regions: { code: string; short_name: string }[];
}) {
  const [problem, setProblem] = useState("");
  const [pending, startTransition] = useTransition();

  function run(action: () => Promise<string>) {
    setProblem("");
    startTransition(async () => {
      const message = await action();
      startTransition(() => setProblem(message));
    });
  }

  return (
    <>
      {/* Not a form action: React would empty the form after a refused save. */}
      <form
        onSubmit={(event) => {
          event.preventDefault();
          const form = new FormData(event.currentTarget);
          run(() => saveEntry(id, form));
        }}
      >
        <fieldset disabled={pending} className="min-w-0 space-y-6 disabled:opacity-60">
          <Field label="대회 이름" name="title">
            {(attributes) => (
              <input
                {...attributes}
                required
                maxLength={200}
                defaultValue={entry.title}
                className={control}
              />
            )}
          </Field>
          <div className="grid gap-6 sm:grid-cols-2">
            <Field label="시작일" name="start_date">
              {(attributes) => (
                <input
                  {...attributes}
                  type="date"
                  required
                  defaultValue={entry.start_date}
                  className={control}
                />
              )}
            </Field>
            <Field label="종료일 (선택)" name="end_date" hint="하루만 열리면 비워 두세요.">
              {(attributes) => (
                <input
                  {...attributes}
                  type="date"
                  defaultValue={entry.end_date}
                  className={control}
                />
              )}
            </Field>
            <Field label="접수 시작일 (선택)" name="registration_open_on">
              {(attributes) => (
                <input
                  {...attributes}
                  type="date"
                  defaultValue={entry.registration_open_on}
                  className={control}
                />
              )}
            </Field>
            <Field label="접수 마감일 (선택)" name="registration_close_on">
              {(attributes) => (
                <input
                  {...attributes}
                  type="date"
                  defaultValue={entry.registration_close_on}
                  className={control}
                />
              )}
            </Field>
            <Field label="지역 (선택)" name="region">
              {(attributes) => (
                <select {...attributes} defaultValue={entry.region} className={control}>
                  <option value="">미확인</option>
                  {regions.map((region) => (
                    <option key={region.code} value={region.code}>
                      {region.short_name}
                    </option>
                  ))}
                </select>
              )}
            </Field>
            <Field label="구분 (선택)" name="tournament_type">
              {(attributes) => (
                <select {...attributes} defaultValue={entry.tournament_type} className={control}>
                  <option value="">미확인</option>
                  <option>생활체육</option>
                  <option>전문체육</option>
                </select>
              )}
            </Field>
            <Field label="장소 (선택)" name="venue">
              {(attributes) => (
                <input
                  {...attributes}
                  maxLength={200}
                  defaultValue={entry.venue}
                  className={control}
                />
              )}
            </Field>
            <Field label="주최 (선택)" name="organizer">
              {(attributes) => (
                <input
                  {...attributes}
                  maxLength={200}
                  defaultValue={entry.organizer}
                  className={control}
                />
              )}
            </Field>
          </div>
          <Field
            label="종목과 급수 (선택)"
            name="divisions"
            hint="한 줄에 한 종목씩 종목, 연령, 급수 순서로 적어요. 급수가 여러 개면 /로 나눠요."
          >
            {(attributes) => (
              <textarea
                {...attributes}
                rows={5}
                maxLength={10000}
                defaultValue={entry.divisions}
                placeholder={"남자복식 30대 A/B/C\n혼합복식 초심"}
                className={`${control} placeholder:text-muted`}
              />
            )}
          </Field>
          <Field
            label="원문 주소 (선택)"
            name="origin_url"
            hint="대회 공지나 요강이 있는 페이지예요. 대회 화면에서 바로 열 수 있어요."
          >
            {(attributes) => (
              <input
                {...attributes}
                type="url"
                maxLength={2000}
                defaultValue={entry.origin_url}
                placeholder="https://"
                className={`${control} placeholder:text-muted`}
              />
            )}
          </Field>
          <label className="flex items-center gap-3 font-bold">
            <input
              type="checkbox"
              name="cancelled"
              value="예"
              defaultChecked={entry.cancelled !== ""}
              className="size-5 accent-navy"
            />
            취소된 대회예요
          </label>
          <div className="flex flex-wrap gap-2">
            <button className="rounded-lg bg-navy px-5 py-2.5 font-bold text-white">
              {pending ? "저장하는 중" : "저장하기"}
            </button>
            <Link
              href="/admin/tournaments"
              className="rounded-lg border border-line bg-white px-5 py-2.5 font-bold hover:border-court"
            >
              목록으로
            </Link>
          </div>
        </fieldset>
      </form>
      <p role="alert" className="mt-4 font-bold">
        {problem}
      </p>
      {id && (
        <details className="mt-8 border-t border-line pt-6">
          <summary className="cursor-pointer font-bold">이 대회 삭제하기</summary>
          <p className="mt-3 text-muted">삭제하면 되돌릴 수 없어요.</p>
          <button
            type="button"
            disabled={pending}
            onClick={() => run(() => deleteEntry(id))}
            className="mt-3 rounded-lg border border-line bg-white px-5 py-2.5 font-bold hover:border-court disabled:opacity-60"
          >
            삭제하기
          </button>
        </details>
      )}
    </>
  );
}
