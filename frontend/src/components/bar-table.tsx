import Link from "next/link";
import type { ReactNode } from "react";

import { formatCount } from "@/lib/statistics";

export type BarRow = {
  label: string;
  value: number;
  href?: string;
  /** Marks the row that the rest of the page is about. */
  current?: boolean;
  male?: number;
  female?: number;
  /** Null means that the source did not say. */
  clubs?: number | null;
};

const number = "py-2.5 pl-3 text-right whitespace-nowrap tabular-nums";

/** Bars and their exact numbers in one table, so no value is hidden behind a chart. */
export function BarTable({
  caption,
  labelHead,
  valueHead,
  rows,
}: {
  caption: ReactNode;
  labelHead: string;
  valueHead: string;
  rows: BarRow[];
}) {
  const max = Math.max(1, ...rows.map((row) => row.value));
  const hasSexes = rows.some((row) => row.male !== undefined);
  // On a phone the columns of numbers need the room.
  const barCell = hasSexes ? "hidden sm:table-cell" : "";
  const hasClubs = rows.some((row) => row.clubs !== undefined);
  return (
    <table className="w-full">
      <caption className="mb-2 text-left text-lg font-bold">{caption}</caption>
      <thead>
        <tr className="border-b border-line text-sm text-muted">
          <th scope="col" className="py-2 text-left font-normal whitespace-nowrap">
            {labelHead}
          </th>
          <td className={barCell} />
          <th scope="col" className="py-2 pl-3 text-right font-normal whitespace-nowrap">
            {valueHead}
          </th>
          {hasSexes && (
            <>
              <th scope="col" className="py-2 pl-3 text-right font-normal whitespace-nowrap">
                남자
              </th>
              <th scope="col" className="py-2 pl-3 text-right font-normal whitespace-nowrap">
                여자
              </th>
            </>
          )}
          {hasClubs && (
            <th scope="col" className="py-2 pl-3 text-right font-normal whitespace-nowrap">
              클럽
            </th>
          )}
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.label} className={`border-b border-line ${row.current ? "bg-mint/15" : ""}`}>
            <th scope="row" className="py-2.5 text-left font-semibold whitespace-nowrap">
              {row.href ? (
                <Link
                  href={row.href}
                  aria-current={row.current ? "true" : undefined}
                  className="block text-court underline"
                >
                  {row.label}
                </Link>
              ) : (
                row.label
              )}
            </th>
            <td className={`${barCell} w-full py-2.5 pl-3`} aria-hidden="true">
              <div
                className="h-3 min-w-px rounded-r bg-court"
                style={{ width: `${(row.value / max) * 100}%` }}
              />
            </td>
            <td className={`${number} font-bold`}>{formatCount(row.value)}</td>
            {hasSexes && (
              <>
                <td className={number}>{formatCount(row.male ?? 0)}</td>
                <td className={number}>{formatCount(row.female ?? 0)}</td>
              </>
            )}
            {hasClubs && (
              <td className={number}>
                {typeof row.clubs === "number" ? formatCount(row.clubs) : "미확인"}
              </td>
            )}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
