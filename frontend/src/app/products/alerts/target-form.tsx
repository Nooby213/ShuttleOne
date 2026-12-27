"use client";

import { useActionState, useId } from "react";

import type { VariantOptions } from "@/lib/products";

import { saveTarget } from "./actions";

/** Sets the target price of one variant, or changes it. */
export function TargetForm({
  productId,
  options: { weight_class, grip_size, pack, strung },
  current,
}: {
  productId: string;
  options: VariantOptions;
  current: number | null;
}) {
  const target = { product_id: productId, weight_class, grip_size, pack, strung };
  const [message, action, pending] = useActionState(saveTarget.bind(null, target), null);
  const id = useId();
  return (
    <form action={action}>
      <label htmlFor={id} className="font-bold">
        목표 가격 (배송비 포함)
      </label>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <input
          // Remounts with the saved price, because React clears a form after its action.
          key={current}
          id={id}
          name="price"
          inputMode="numeric"
          autoComplete="off"
          required
          maxLength={12}
          defaultValue={current?.toLocaleString("ko-KR") ?? ""}
          placeholder="예: 150,000"
          className="w-36 rounded-lg border border-line bg-white px-3 py-2.5 text-right tabular-nums"
        />
        <span>원</span>
        <button
          disabled={pending}
          className="rounded-lg bg-navy px-4 py-2.5 font-bold text-white disabled:opacity-60"
        >
          {current === null ? "알림 받기" : "바꾸기"}
        </button>
      </div>
      <p role="status" className="mt-1 text-sm font-bold">
        {message}
      </p>
    </form>
  );
}
