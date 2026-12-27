import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { cache } from "react";

import { TargetForm } from "@/app/products/alerts/target-form";
import { PriceChart } from "@/components/price-chart";
import { getPriceAlerts, type PriceAlert } from "@/lib/alerts";
import { getPriceHistory, getProduct } from "@/lib/api";
import { formatDateTime } from "@/lib/dates";
import {
  type Category,
  formatWon,
  groupOffers,
  type Offer,
  type PriceSeries,
  sameOptions,
  shopLines,
  type Variant,
  variantLabel,
} from "@/lib/products";

const loadProduct = cache(getProduct);

export async function generateMetadata({ params }: PageProps<"/products/[id]">): Promise<Metadata> {
  const product = await loadProduct((await params).id);
  return { title: typeof product === "string" ? "용품" : product.name };
}

function shippingText(offer: Offer): string {
  if (offer.shipping_fee === null) return "배송비 미확인";
  return offer.shipping_fee === 0 ? "무료 배송" : `배송비 ${formatWon(offer.shipping_fee)} 포함`;
}

function OfferRow({ offer, options }: { offer: Offer; options: string[] }) {
  const dimmed = !offer.in_stock || offer.stale;
  return (
    <li className="flex flex-wrap items-start justify-between gap-x-6 gap-y-2 py-4">
      <div className="min-w-0 flex-1 basis-64">
        <p className="font-bold">
          {offer.shop}
          {offer.lowest && (
            <span className="ml-2 rounded-md bg-mint/25 px-2 py-0.5 text-sm text-court-deep">
              최저가
            </span>
          )}
          {!offer.in_stock && (
            <span className="ml-2 rounded-md bg-canvas px-2 py-0.5 text-sm text-muted">품절</span>
          )}
        </p>
        <a
          href={offer.url}
          target="_blank"
          rel="noopener noreferrer"
          className="text-court underline"
        >
          {offer.title} (쇼핑몰)
        </a>
        {options.length > 0 && <p className="text-sm">옵션: {options.join(", ")}</p>}
        <p className="text-sm text-muted">
          {formatDateTime(offer.observed_at)} 확인
          {offer.stale && ", 오래된 가격이라 최저가에서 뺐어요"}
        </p>
      </div>
      <div className={`ml-auto text-right ${dimmed ? "text-muted" : ""}`}>
        <p className="text-xl font-extrabold whitespace-nowrap tabular-nums">
          {formatWon(offer.total ?? offer.price)}
        </p>
        <p className="text-sm text-muted">{shippingText(offer)}</p>
        {offer.list_price !== null && (
          <p className="text-sm text-muted">
            정가 <s className="tabular-nums">{formatWon(offer.list_price)}</s>
          </p>
        )}
      </div>
    </li>
  );
}

function VariantSection({
  productId,
  variant,
  category,
  history,
  alerts,
}: {
  productId: string;
  variant: Variant;
  category: Category;
  history: PriceSeries[] | null;
  /** Null when alerts are switched off or cannot be loaded. */
  alerts: PriceAlert[] | null;
}) {
  const label = variantLabel(variant, category);
  const lines = history && shopLines(variant.offers, history);
  return (
    <section aria-label={label} className="rounded-xl border border-line bg-white p-5">
      <h2 className="text-xl font-bold">{label}</h2>
      <ul className="mt-2 divide-y divide-line">
        {groupOffers(variant.offers).map(({ offer, options }) => (
          <OfferRow key={offer.id} offer={offer} options={options} />
        ))}
      </ul>
      <h3 className="mt-4 mb-3 font-bold">가격 변동 (배송비 제외)</h3>
      {lines ? (
        <PriceChart lines={lines} label={label} />
      ) : (
        <p role="alert">가격 기록을 불러오지 못했어요.</p>
      )}
      {alerts && (
        <div className="mt-5 border-t border-line pt-4">
          <TargetForm
            productId={productId}
            options={variant}
            current={
              alerts.find((alert) => alert.product_id === productId && sameOptions(alert, variant))
                ?.target_price ?? null
            }
          />
        </div>
      )}
    </section>
  );
}

export default async function ProductPage({ params }: PageProps<"/products/[id]">) {
  const { id } = await params;
  const product = await loadProduct(id);
  if (product === "not-found") notFound();
  if (product === "unavailable") {
    return (
      <div role="alert" className="mx-auto max-w-5xl px-5 py-20">
        <h1 className="text-3xl font-bold">상품 정보를 불러오지 못했어요</h1>
        <p className="mt-3 text-muted">잠시 후 새로고침해 주세요.</p>
      </div>
    );
  }
  const [history, alerts] = await Promise.all([getPriceHistory(id), getPriceAlerts()]);
  const unknownWeight =
    product.category === "RACKET" &&
    product.variants.some((variant) => variant.weight_class === null);
  return (
    <article className="mx-auto max-w-5xl px-5 py-8">
      <Link href="/products" className="font-bold text-court underline">
        상품 목록
      </Link>
      <h1 className="mt-6 text-3xl font-extrabold">{product.name}</h1>
      <p className="mt-2 text-muted">
        조건이 같은 상품을 두 곳 이상 팔 때만 최저가를 표시해요. 색상과 그립은 다를 수 있으니 옵션을
        확인하세요.
      </p>
      {unknownWeight && (
        <p role="note" className="mt-4 rounded-xl border-2 border-deadline bg-white p-4 font-bold">
          무게(U)를 밝히지 않은 상품이 있어요. 가격이 싸도 무게가 다를 수 있으니 사기 전에
          확인하세요.
        </p>
      )}
      <div className="mt-6 space-y-6">
        {product.variants.map((variant) => (
          <VariantSection
            key={variantLabel(variant, product.category)}
            productId={product.id}
            variant={variant}
            category={product.category}
            history={history}
            alerts={typeof alerts === "string" ? null : alerts}
          />
        ))}
      </div>
    </article>
  );
}
