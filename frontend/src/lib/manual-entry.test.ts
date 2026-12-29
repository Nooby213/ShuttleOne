import { expect, test } from "vitest";

import { countOutcomes, EMPTY_ENTRY, type ImportRow, readEntry } from "./manual-entry";

test("reads only the known fields, and an unchecked box is empty", () => {
  const form = new FormData();
  form.set("title", "시험용 대회");
  form.set("unknown", "x");
  expect(readEntry(form)).toEqual({ ...EMPTY_ENTRY, title: "시험용 대회" });
});

test("counts every outcome", () => {
  const row = { row: 2, title: "", start_date: null, end_date: null, problems: [] };
  const rows: ImportRow[] = [
    { ...row, outcome: "created" },
    { ...row, outcome: "created" },
    { ...row, outcome: "invalid" },
  ];
  expect(countOutcomes(rows)).toEqual({ created: 2, updated: 0, unchanged: 0, invalid: 1 });
});
