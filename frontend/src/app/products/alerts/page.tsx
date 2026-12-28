import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";

import { getPriceAlerts, type PriceAlert } from "@/lib/alerts";
import { formatDateTime } from "@/lib/dates";
import { formatWon, variantLabel } from "@/lib/products";

import { deleteTarget, markSeen } from "./actions";
import { TargetForm } from "./target-form";

export const metadata: Metadata = { title: "목표 가격 알림" };

const secondary = "rounded-lg border border-line bg-white px-4 py-2.5 font-bold hover:border-court";

function currentPrice({ sold, best, target_price }: PriceAlert): string {
  if (!sold) return "지금은 이 옵션을 파는 쇼핑몰이 없어요.";
  if (!best || best.total === null) {
    return "품절이거나 배송비를 알 수 없어서 비교할 가격이 없어요.";
  }
  const gap = best.total - target_price;
  const now = `지금 가장 낮은 가격은 ${best.shop} ${formatWon(best.total)}`;
  return gap > 0 ? `${now}, 목표까지 ${formatWon(gap)} 남았어요.` : `${now}, 목표 가격 이하예요.`;
}

function AlertCard({ alert }: { alert: PriceAlert }) {
  const label = variantLabel(alert, alert.category);
  const name = `${alert.product_name}, ${label}`;
  const { hit } = alert;
  return (
    <li
      aria-label={name}
      className={`rounded-xl border bg-white p-5 ${hit ? "border-2 border-court" : "border-line"}`}
    >
      <h2 className="text-xl font-bold">
        <Link href={`/products/${alert.product_id}`} className="underline">
          {alert.product_name}
        </Link>
      </h2>
      <p>{label}</p>
      {hit && (
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-lg bg-mint/25 p-4">
          <div>
            <p className="font-bold">
              {hit.shop}에서 {formatWon(hit.total)}에 팔아요
            </p>
            <p className="text-sm">{formatDateTime(hit.reached_at)} 확인한 가격</p>
            {hit.option_label && <p className="text-sm">옵션: {hit.option_label}</p>}
            <a
              href={hit.url}
              target="_blank"
              rel="noopener noreferrer"
              className="font-bold text-court-deep underline"
            >
              쇼핑몰에서 보기
            </a>
          </div>
          <form action={markSeen.bind(null, hit.id)}>
            <button aria-label={`${name} 알림 확인`} className={secondary}>
              확인했어요
            </button>
          </form>
        </div>
      )}
      <p className="mt-4 text-muted">{currentPrice(alert)}</p>
      <div className="mt-4 flex flex-wrap items-start justify-between gap-4">
        {alert.sold ? (
          <TargetForm productId={alert.product_id} options={alert} current={alert.target_price} />
        ) : (
          <p className="font-bold">목표 가격 {formatWon(alert.target_price)}</p>
        )}
        <form action={deleteTarget.bind(null, alert.id)} className="self-end">
          <button aria-label={`${name} 목표 가격 지우기`} className={secondary}>
            지우기
          </button>
        </form>
      </div>
    </li>
  );
}

export default async function AlertsPage() {
  await connection();
  const alerts = await getPriceAlerts();
  if (alerts === "off") notFound();
  return (
    <div className="mx-auto max-w-5xl px-5 py-8">
      <h1 className="text-3xl font-extrabold">목표 가격 알림</h1>
      <p className="mt-2 text-muted">
        쇼핑몰 가격을 새로 모을 때마다 확인해서, 배송비를 더한 가격이 목표 이하면 여기에 알려요.
        품절이거나 배송비를 모르는 가격은 알리지 않아요.
      </p>
      {alerts === "unavailable" ? (
        <p role="alert" className="mt-6 rounded-xl border border-line bg-white p-5">
          알림을 불러오지 못했어요. 잠시 후 새로고침해 주세요.
        </p>
      ) : alerts.length === 0 ? (
        <p className="mt-6 rounded-xl border border-line bg-white p-5">
          아직 정한 목표 가격이 없어요.{" "}
          <Link href="/products" className="font-bold text-court underline">
            용품
          </Link>
          에서 상품을 고르고 원하는 옵션에 목표 가격을 적어 주세요.
        </p>
      ) : (
        <ul className="mt-6 space-y-4">
          {alerts
            .toSorted((a, b) => Number(b.hit !== null) - Number(a.hit !== null))
            .map((alert) => (
              <AlertCard key={alert.id} alert={alert} />
            ))}
        </ul>
      )}
    </div>
  );
}
