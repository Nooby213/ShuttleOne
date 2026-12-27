"use server";

import { refresh } from "next/cache";
import { redirect } from "next/navigation";

import { sendEntry, sendFile } from "@/lib/admin";
import { type ImportResult, readEntry } from "@/lib/manual-entry";

/** Goes back to the list, or returns what has to be corrected. */
export async function saveEntry(id: string | null, form: FormData): Promise<string> {
  const problem = await sendEntry(id ? "PUT" : "POST", id, readEntry(form));
  if (problem) return problem;
  redirect("/admin/tournaments");
}

export async function deleteEntry(id: string): Promise<string> {
  const problem = await sendEntry("DELETE", id);
  if (problem) return problem;
  redirect("/admin/tournaments");
}

/** Without `save` nothing is stored. A text is the reason why the file cannot be used. */
export async function importFile(form: FormData, save: boolean): Promise<ImportResult | string> {
  const file = form.get("file");
  if (!(file instanceof Blob)) return "파일을 골라 주세요.";
  const result = await sendFile(file, save);
  if (save) refresh();
  return result;
}
