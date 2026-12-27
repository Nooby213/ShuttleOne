"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState, useTransition } from "react";

import {
  activeFilterCount,
  DISCIPLINES,
  type Filters,
  filterHref,
  GRADES,
  parseFilters,
  REGISTRATION_STATUSES,
} from "@/lib/tournaments";

type Option = readonly [value: string, label: string];

function Choices({
  legend,
  name,
  options,
  selected,
}: {
  legend: string;
  name: string;
  options: Option[];
  selected: readonly string[];
}) {
  return (
    <fieldset className="lg:grid lg:grid-cols-[5rem_1fr]">
      <legend className="mb-2 font-bold lg:float-left lg:mb-0 lg:py-1.5">{legend}</legend>
      <div className="flex flex-wrap gap-2">
        {options.map(([value, label]) => (
          <label
            key={value}
            className="cursor-pointer rounded-lg border border-line px-3 py-2 text-sm font-semibold select-none hover:border-court has-checked:border-navy has-checked:bg-navy has-checked:text-white has-focus-visible:outline-3 has-focus-visible:outline-offset-2 has-focus-visible:outline-deadline lg:py-1.5"
          >
            <input
              type="checkbox"
              name={name}
              value={value}
              defaultChecked={selected.includes(value)}
              className="sr-only"
            />
            {label}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

const field = "rounded-lg border border-line bg-white px-3 py-2.5";

/** A plain GET form, so it also works before the script loads. The script only tidies the URL. */
export function TournamentFilters({ filters, regions }: { filters: Filters; regions: Option[] }) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [pending, startTransition] = useTransition();
  const count = activeFilterCount(filters);
  const calendar = filters.view === "calendar";

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const params: Record<string, string[]> = {};
    for (const [key, value] of new FormData(event.currentTarget)) {
      (params[key] ??= []).push(String(value));
    }
    setOpen(false);
    startTransition(() => router.push(filterHref(parseFilters(params))));
  }

  return (
    <form
      action="/tournaments"
      onSubmit={submit}
      role="search"
      aria-label="대회 조건"
      className="rounded-xl border border-line bg-white p-4 sm:p-5"
    >
      {calendar && <input type="hidden" name="view" value="calendar" />}
      {filters.month && <input type="hidden" name="month" value={filters.month} />}
      <div className="flex flex-wrap gap-2">
        <input
          type="search"
          name="q"
          defaultValue={filters.q}
          maxLength={50}
          aria-label="검색어"
          placeholder="대회 이름, 장소, 주최"
          className={`${field} w-full placeholder:text-muted sm:w-auto sm:flex-1`}
        />
        <button
          type="button"
          aria-expanded={open}
          aria-controls="tournament-conditions"
          onClick={() => setOpen(!open)}
          className="flex-1 rounded-lg border border-line px-4 py-2.5 font-bold sm:flex-none lg:hidden"
        >
          조건{count > 0 && ` ${count}`}
        </button>
        <button
          type="submit"
          disabled={pending}
          className="flex-1 rounded-lg bg-navy px-5 py-2.5 font-bold text-white disabled:opacity-60 sm:flex-none"
        >
          {pending ? "찾는 중" : "대회 찾기"}
        </button>
      </div>
      <div
        id="tournament-conditions"
        className={`mt-5 space-y-5 lg:block lg:space-y-3 ${open ? "" : "hidden"}`}
      >
        <Choices
          legend="접수"
          name="registration_status"
          options={Object.entries(REGISTRATION_STATUSES)}
          selected={filters.registration_status}
        />
        <Choices
          legend="종목"
          name="discipline"
          options={Object.entries(DISCIPLINES)}
          selected={filters.discipline}
        />
        <Choices
          legend="급수"
          name="grade"
          options={Object.entries(GRADES)}
          selected={filters.grade}
        />
        {regions.length > 0 && (
          <Choices legend="지역" name="region" options={regions} selected={filters.region} />
        )}
        {calendar ? (
          <>
            <input type="hidden" name="from" value={filters.from} />
            <input type="hidden" name="to" value={filters.to} />
          </>
        ) : (
          <fieldset className="lg:grid lg:grid-cols-[5rem_1fr]">
            <legend className="mb-2 font-bold lg:float-left lg:mb-0 lg:py-2.5">대회 날짜</legend>
            <div className="flex flex-wrap items-center gap-2">
              <input
                type="date"
                name="from"
                defaultValue={filters.from}
                aria-label="시작 날짜"
                className={field}
              />
              <span aria-hidden="true">~</span>
              <input
                type="date"
                name="to"
                defaultValue={filters.to}
                aria-label="종료 날짜"
                className={field}
              />
            </div>
          </fieldset>
        )}
      </div>
    </form>
  );
}
