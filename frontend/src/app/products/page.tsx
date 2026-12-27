import type { Metadata } from "next";
import Link from "next/link";

import { getProducts } from "@/lib/api";
import {
  CATEGORIES,
  type Category,
  formatWon,
  PAGE_SIZE,
  parseProductFilters,
  type ProductFilters,
  productsHref,
  productsQuery,
  type ProductSummary,
  SORTS,
} from "@/lib/products";

export const metadata: Metadata = {
  title: "용품 가격 비교",
  description: "라켓, 스트링, 셔틀콕 가격을 쇼핑몰끼리 비교하세요.",
};

const field = "rounded-lg border border-line bg-white px-3 py-2.5";
const linkStyle = "font-bold text-court underline";

function ProductRow({ product }: { product: ProductSummary }) {
  return (
    <li className="relative flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 px-4 py-4 hover:bg-canvas/60 sm:px-5">
      <div className="min-w-0">
        <h2 className="text-lg leading-snug font-bold">
          <Link href={`/products/${product.id}`} className="after:absolute after:inset-0">
            {product.name}
          </Link>
        </h2>
        <p className="text-sm text-muted">
          {CATEGORIES[product.category]},{" "}
          {product.shop_count === 0
            ? "지금은 모두 품절"
            : `쇼핑몰 ${product.shop_count}곳에서 판매`}
        </p>
      </div>
      {product.lowest_total !== null && (
        <p className="ml-auto text-lg font-extrabold whitespace-nowrap tabular-nums">
          {formatWon(product.lowest_total)}
          <span className="text-sm font-normal text-muted">부터</span>
        </p>
      )}
      {product.lowest_total === null && product.shop_count > 0 && (
        <p className="ml-auto text-sm text-muted">배송비 확인 필요</p>
      )}
    </li>
  );
}

function Search({
  filters,
  brands,
}: {
  filters: ProductFilters;
  brands: { code: string; name: string; count: number }[];
}) {
  return (
    <form
      action="/products"
      role="search"
      aria-label="상품 조건"
      className="flex flex-wrap items-center gap-2 rounded-xl border border-line bg-white p-4 sm:p-5"
    >
      {filters.category && <input type="hidden" name="category" value={filters.category} />}
      <input
        type="search"
        name="q"
        defaultValue={filters.q}
        maxLength={50}
        aria-label="상품 검색어"
        placeholder="모델 이름, 예: 아스트록스 88D"
        className={`${field} w-full placeholder:text-muted sm:w-auto sm:flex-1`}
      />
      <select name="brand" defaultValue={filters.brand} aria-label="브랜드" className={field}>
        <option value="">모든 브랜드</option>
        {brands.map((brand) => (
          <option key={brand.code} value={brand.code}>
            {brand.name} ({brand.count})
          </option>
        ))}
      </select>
      <select name="sort" defaultValue={filters.sort} aria-label="정렬" className={field}>
        {Object.entries(SORTS).map(([value, label]) => (
          <option key={value} value={value}>
            {label}
          </option>
        ))}
      </select>
      <label className="flex items-center gap-2 px-1 py-2.5 font-semibold">
        <input
          type="checkbox"
          name="compare"
          value="1"
          defaultChecked={filters.compare}
          className="size-5 accent-court"
        />
        두 곳 이상 파는 상품만
      </label>
      <button type="submit" className="rounded-lg bg-navy px-5 py-2.5 font-bold text-white">
        상품 찾기
      </button>
    </form>
  );
}

export default async function ProductsPage({ searchParams }: PageProps<"/products">) {
  const filters = parseProductFilters(await searchParams);
  const page = await getProducts(productsQuery(filters));
  const tabs: [Category | "", string][] = [
    ["", "전체"],
    ...(Object.entries(CATEGORIES) as [Category, string][]),
  ];
  return (
    <div className="mx-auto max-w-5xl px-5 py-8">
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-3xl font-extrabold">용품 가격 비교</h1>
        <nav aria-label="상품 종류" className="flex rounded-lg border border-line bg-white p-1">
          {tabs.map(([category, label]) => (
            <Link
              key={label}
              href={productsHref(filters, { category, brand: "" })}
              aria-current={filters.category === category ? "page" : undefined}
              className={`rounded-md px-3 py-2 font-bold sm:px-4 ${filters.category === category ? "bg-navy text-white" : "text-muted hover:text-navy"}`}
            >
              {label}
            </Link>
          ))}
        </nav>
      </div>
      {/* The key resets the inputs when the URL changes through a link or the back button. */}
      <Search key={productsHref(filters)} filters={filters} brands={page?.brands ?? []} />
      {page === null ? (
        <p role="alert" className="mt-8 rounded-xl border border-line bg-white p-5">
          상품 정보를 불러오지 못했어요. 잠시 후 새로고침해 주세요.
        </p>
      ) : (
        <>
          <p className="mt-8 mb-4 text-muted">
            상품 <strong className="text-navy">{page.total}개</strong>. 가격은 무료 배송이 아니면
            배송비를 더했고, 옵션에 따라 달라요.
          </p>
          {page.items.length === 0 ? (
            <p className="rounded-xl border border-line bg-white p-5">
              조건에 맞는 상품이 없어요. 모델 이름만 짧게 검색해 보세요.
            </p>
          ) : (
            <ul className="divide-y divide-line overflow-hidden rounded-xl border border-line bg-white">
              {page.items.map((product) => (
                <ProductRow key={product.id} product={product} />
              ))}
            </ul>
          )}
          <nav aria-label="쪽 이동" className="mt-6 flex justify-center gap-6">
            {filters.page > 1 && (
              <Link href={productsHref(filters, { page: filters.page - 1 })} className={linkStyle}>
                이전 상품 보기
              </Link>
            )}
            {filters.page * PAGE_SIZE < page.total && (
              <Link href={productsHref(filters, { page: filters.page + 1 })} className={linkStyle}>
                다음 상품 보기
              </Link>
            )}
          </nav>
        </>
      )}
    </div>
  );
}
