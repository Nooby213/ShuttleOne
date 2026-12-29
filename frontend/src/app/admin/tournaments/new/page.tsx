import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { connection } from "next/server";

import { getManualTournaments } from "@/lib/admin";
import { getRegions } from "@/lib/api";
import { EMPTY_ENTRY } from "@/lib/manual-entry";

import { EntryForm } from "../entry-form";

export const metadata: Metadata = { title: "대회 등록" };

export default async function NewTournamentPage() {
  await connection();
  const [enabled, regions] = await Promise.all([getManualTournaments(), getRegions()]);
  if (!enabled) notFound();
  return (
    <div className="mx-auto max-w-3xl px-5 py-8">
      <h1 className="mb-6 text-3xl font-extrabold">대회 등록</h1>
      <EntryForm id={null} entry={EMPTY_ENTRY} regions={regions ?? []} />
    </div>
  );
}
