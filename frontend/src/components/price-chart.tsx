"use client";

import { type KeyboardEvent, type PointerEvent, useEffect, useRef, useState } from "react";

import { formatDateTime, formatFullDay, kstToday } from "@/lib/dates";
import { formatWon, priceAt, type ShopLine } from "@/lib/products";

// Three hues that stay apart for colour-blind readers. A fourth shop needs another form of chart.
const COLORS = ["#257de0", "#f47230", "#00b894"];
const HEIGHT = 220;
const LEFT = 76;
const RIGHT = 12;
const TOP = 12;
const BOTTOM = 28;

/** Round steps that cover the prices. It does not start at zero: a line shows change, not size. */
export function priceTicks(low: number, high: number): number[] {
  const rough = Math.max((high - low) / 3, 500);
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 5, 10].map((factor) => factor * power).find((value) => value >= rough)!;
  const ticks = [];
  const first = Math.max(0, Math.floor((low - step / 4) / step) * step);
  for (let value = first; value < high + step / 4 + step; value += step) ticks.push(value);
  return ticks;
}

export function PriceChart({ lines, label }: { lines: ShopLine[]; label: string }) {
  const [active, setActive] = useState<number | null>(null);
  // Drawn at its real width, so the labels keep their size on a phone.
  const [width, setWidth] = useState(640);
  const frame = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!frame.current) return;
    const observer = new ResizeObserver(([entry]) => {
      if (entry?.contentRect.width) setWidth(Math.round(entry.contentRect.width));
    });
    observer.observe(frame.current);
    return () => observer.disconnect();
  }, []);
  const shown = lines.slice(0, COLORS.length);
  const times = [
    ...new Set(shown.flatMap((line) => [...line.steps.map((step) => step.time), line.end])),
  ].sort((a, b) => a - b);
  const prices = shown.flatMap((line) => line.steps.flatMap((step) => step.price ?? []));
  const start = times[0];
  const end = times.at(-1);
  if (start === undefined || end === undefined || prices.length === 0) {
    return <p className="text-muted">재고가 있을 때 확인한 가격이 아직 없어요.</p>;
  }
  if (kstToday(new Date(start)) === kstToday(new Date(end))) {
    return (
      <p className="text-muted">
        {formatFullDay(kstToday(new Date(start)))}부터 가격을 기록하고 있어요. 다음에 다시 확인하면
        그래프가 생겨요.
      </p>
    );
  }

  const ticks = priceTicks(Math.min(...prices), Math.max(...prices));
  const bottom = ticks[0]!;
  const top = ticks.at(-1)!;
  const x = (time: number) => LEFT + ((time - start) / (end - start)) * (width - LEFT - RIGHT);
  const y = (price: number) => TOP + ((top - price) / (top - bottom)) * (HEIGHT - TOP - BOTTOM);

  function path(line: ShopLine): string {
    return line.steps
      .map((step, index) => {
        if (step.price === null) return "";
        const until = line.steps[index + 1]?.time ?? line.end;
        const previous = line.steps[index - 1]?.price;
        const command = previous === undefined || previous === null ? "M" : "L";
        return `${command}${x(step.time)} ${y(step.price)}H${x(until)}`;
      })
      .join("");
  }

  function follow(event: PointerEvent<SVGSVGElement>) {
    const box = event.currentTarget.getBoundingClientRect();
    const at = ((event.clientX - box.left) / box.width) * width;
    const nearest = times.reduce((best, time) =>
      Math.abs(x(time) - at) < Math.abs(x(best) - at) ? time : best,
    );
    setActive(times.indexOf(nearest));
  }

  function step(event: KeyboardEvent) {
    const move = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
    if (!move) return;
    event.preventDefault();
    setActive(Math.min(times.length - 1, Math.max(0, (active ?? times.length) + move)));
  }

  const time = times[active ?? times.length - 1] ?? end;
  const day = (value: number) => kstToday(new Date(value)).slice(2).replaceAll("-", ".");
  return (
    <figure>
      {/* The legend also reads out the prices, so nothing covers the lines. */}
      <div role="status" className="mb-2 text-sm">
        <p className="text-muted">{formatDateTime(new Date(time).toISOString())}</p>
        <ul className="flex flex-wrap gap-x-5 gap-y-1">
          {shown.map((line, index) => {
            const price = priceAt(line, time);
            return (
              <li key={line.shop} className="flex items-center gap-2">
                <span className="h-0.5 w-5" style={{ background: COLORS[index] }} />
                {line.shop}
                <strong className="tabular-nums">
                  {price === null ? "재고나 기록 없음" : formatWon(price)}
                </strong>
              </li>
            );
          })}
        </ul>
      </div>
      <div ref={frame}>
        <svg
          viewBox={`0 0 ${width} ${HEIGHT}`}
          className="w-full touch-pan-y"
          role="img"
          aria-label={`${label} 가격 변동 그래프. 좌우 화살표로 날짜를 옮길 수 있어요.`}
          tabIndex={0}
          onPointerMove={follow}
          onPointerLeave={() => setActive(null)}
          onKeyDown={step}
          onBlur={() => setActive(null)}
        >
          {ticks.map((tick) => (
            <g key={tick}>
              <line
                x1={LEFT}
                x2={width - RIGHT}
                y1={y(tick)}
                y2={y(tick)}
                stroke="var(--color-line)"
              />
              <text
                x={LEFT - 8}
                y={y(tick) + 4}
                textAnchor="end"
                fontSize="12"
                fill="var(--color-muted)"
              >
                {formatWon(tick)}
              </text>
            </g>
          ))}
          <text x={LEFT} y={HEIGHT - 6} fontSize="12" fill="var(--color-muted)">
            {day(start)}
          </text>
          <text
            x={width - RIGHT}
            y={HEIGHT - 6}
            textAnchor="end"
            fontSize="12"
            fill="var(--color-muted)"
          >
            {day(end)}
          </text>
          {active !== null && (
            <line
              x1={x(time)}
              x2={x(time)}
              y1={TOP}
              y2={HEIGHT - BOTTOM}
              stroke="var(--color-muted)"
            />
          )}
          {shown.map((line, index) => (
            <path
              key={line.shop}
              d={path(line)}
              fill="none"
              stroke={COLORS[index]}
              strokeWidth="2"
            />
          ))}
          {active !== null &&
            shown.map((line, index) => {
              const price = priceAt(line, time);
              return (
                price !== null && (
                  <circle
                    key={line.shop}
                    cx={x(time)}
                    cy={y(price)}
                    r="4"
                    fill={COLORS[index]}
                    stroke="#fff"
                    strokeWidth="2"
                  />
                )
              );
            })}
        </svg>
      </div>
      <details className="mt-2 text-sm">
        <summary className="cursor-pointer font-bold text-court">표로 보기</summary>
        <table className="mt-2 w-full text-left">
          <thead className="text-muted">
            <tr className="border-b border-line">
              <th scope="col" className="py-1.5 font-normal">
                확인한 때
              </th>
              {shown.map((line) => (
                <th key={line.shop} scope="col" className="py-1.5 text-right font-normal">
                  {line.shop}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {times.toReversed().map((value) => (
              <tr key={value} className="border-b border-line">
                <th scope="row" className="py-1.5 font-normal">
                  {formatDateTime(new Date(value).toISOString())}
                </th>
                {shown.map((line) => {
                  const price = priceAt(line, value);
                  return (
                    <td key={line.shop} className="py-1.5 text-right tabular-nums">
                      {price === null ? "없음" : formatWon(price)}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}
