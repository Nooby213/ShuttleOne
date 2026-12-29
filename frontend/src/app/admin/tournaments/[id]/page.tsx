import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { getManualEntry } from "@/lib/admin";
import { getRegions } from "@/lib/api";

import { EntryForm } from "../entry-form";

export const metadata: Metadata = { title: "대회 수정" };

export default async function EditTournamentPage({ params }: PageProps<"/admin/tournaments/[id]">) {
  const { id } = await params;
  const [entry, regions] = await Promise.all([getManualEntry(id), getRegions()]);
  if (!entry) notFound();
  // Without the list, saving would silently drop the region.
  if (!regions) throw new Error("regions are unavailable");
  return (
    <div className="mx-auto max-w-3xl px-5 py-8">
      <h1 className="mb-6 text-3xl font-extrabold">대회 수정</h1>
      <EntryForm id={id} entry={entry} regions={regions} />
    </div>
  );
}
