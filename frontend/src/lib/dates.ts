/** Calendar dates are "YYYY-MM-DD" strings in Korean time. The arithmetic runs in UTC on purpose. */

const DAY_MS = 86_400_000;
const WEEKDAYS = ["일", "월", "화", "수", "목", "금", "토"];

const kstDate = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Seoul" });
const kstDateTime = new Intl.DateTimeFormat("ko-KR", {
  timeZone: "Asia/Seoul",
  dateStyle: "long",
  timeStyle: "short",
});

const toTime = (day: string) => Date.parse(`${day}T00:00:00Z`);

export function kstToday(now = new Date()): string {
  return kstDate.format(now);
}

export function isDay(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const time = toTime(value);
  return !Number.isNaN(time) && new Date(time).toISOString().startsWith(value);
}

export function isMonth(value: string): boolean {
  return isDay(`${value}-01`);
}

export function addDays(day: string, count: number): string {
  return new Date(toTime(day) + count * DAY_MS).toISOString().slice(0, 10);
}

export function daysBetween(from: string, to: string): number {
  return (toTime(to) - toTime(from)) / DAY_MS;
}

export function weekday(day: string): string {
  return WEEKDAYS[new Date(toTime(day)).getUTCDay()] ?? "";
}

/** "1월 16일(토)" */
export function formatDay(day: string): string {
  return `${Number(day.slice(5, 7))}월 ${Number(day.slice(8, 10))}일(${weekday(day)})`;
}

/** "2027년 1월 16일(토)" */
export function formatFullDay(day: string): string {
  return `${Number(day.slice(0, 4))}년 ${formatDay(day)}`;
}

/** "2027년 1월" for a month or any day in it. */
export function formatMonth(value: string): string {
  return `${Number(value.slice(0, 4))}년 ${Number(value.slice(5, 7))}월`;
}

export function formatRange(start: string, end: string): string {
  if (start === end) return formatFullDay(start);
  const sameYear = start.slice(0, 4) === end.slice(0, 4);
  return `${formatFullDay(start)} ~ ${sameYear ? formatDay(end) : formatFullDay(end)}`;
}

export function formatDateTime(instant: string): string {
  return kstDateTime.format(new Date(instant));
}

export function shiftMonth(month: string, count: number): string {
  const date = new Date(toTime(`${month}-01`));
  date.setUTCMonth(date.getUTCMonth() + count);
  return date.toISOString().slice(0, 7);
}

/** The weeks that cover a month, Sunday first, including days of the neighbouring months. */
export function monthWeeks(month: string): string[][] {
  const first = `${month}-01`;
  const last = addDays(`${shiftMonth(month, 1)}-01`, -1);
  const weeks: string[][] = [];
  let day = addDays(first, -new Date(toTime(first)).getUTCDay());
  while (day <= last) {
    const start = day;
    weeks.push(Array.from({ length: 7 }, (_, index) => addDays(start, index)));
    day = addDays(day, 7);
  }
  return weeks;
}
