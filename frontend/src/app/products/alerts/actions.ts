"use server";

import { refresh } from "next/cache";

import { changeAlerts } from "@/lib/alerts";
import { parseWon, type VariantOptions } from "@/lib/products";

const GONE = "이미 바뀐 내용이에요. 화면을 다시 확인해 주세요.";

export async function saveTarget(
  target: VariantOptions & { product_id: string },
  _: string | null,
  form: FormData,
): Promise<string | null> {
  const price = parseWon(String(form.get("price")));
  if (price === null) return "1원부터 1,000만 원까지 숫자로 적어 주세요.";
  const saved = await changeAlerts("PUT", "", {
    product_id: target.product_id,
    weight_class: target.weight_class,
    grip_size: target.grip_size,
    pack: target.pack,
    strung: target.strung,
    target_price: price,
  });
  refresh();
  return saved ? "저장했어요." : GONE;
}

export async function deleteTarget(id: string): Promise<void> {
  await changeAlerts("DELETE", `/${encodeURIComponent(id)}`);
  refresh();
}

export async function markSeen(hitId: string): Promise<void> {
  await changeAlerts("POST", `/hits/${encodeURIComponent(hitId)}/seen`);
  refresh();
}
