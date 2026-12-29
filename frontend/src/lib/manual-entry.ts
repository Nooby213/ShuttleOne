/** What the entry form holds. Every value is text, and the API explains what it cannot read. */
export const EMPTY_ENTRY = {
  title: "",
  start_date: "",
  end_date: "",
  registration_open_on: "",
  registration_close_on: "",
  region: "",
  venue: "",
  organizer: "",
  tournament_type: "",
  divisions: "",
  origin_url: "",
  cancelled: "",
};

export type EntryText = typeof EMPTY_ENTRY;

export type ImportOutcome = "created" | "updated" | "unchanged" | "invalid";

export type ImportRow = {
  row: number;
  title: string;
  start_date: string | null;
  end_date: string | null;
  outcome: ImportOutcome;
  problems: string[];
};

export type ImportResult = { saved: boolean; rows: ImportRow[]; unused_columns: string[] };

export function readEntry(form: FormData): EntryText {
  const entry = { ...EMPTY_ENTRY };
  for (const name of Object.keys(entry) as (keyof EntryText)[]) {
    entry[name] = String(form.get(name) ?? "");
  }
  return entry;
}

export function countOutcomes(rows: ImportRow[]): Record<ImportOutcome, number> {
  const counts = { created: 0, updated: 0, unchanged: 0, invalid: 0 };
  for (const row of rows) counts[row.outcome] += 1;
  return counts;
}
