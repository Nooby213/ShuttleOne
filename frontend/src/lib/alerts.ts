import "server-only";

import { ApiError, callApi } from "./api";
import type { Category, Offer, VariantOptions } from "./products";

export type PriceAlert = VariantOptions & {
  id: string;
  product_id: string;
  product_name: string;
  category: Category;
  target_price: number;
  /** False when no shop lists this option any more. Sold out still counts as listed. */
  sold: boolean;
  best: Offer | null;
  hit: {
    id: string;
    total: number;
    shop: string;
    url: string;
    option_label: string;
    reached_at: string;
  } | null;
};

const HEADERS = { "X-ShuttleOne-Admin": "1", "Content-Type": "application/json" };

/** Returns "off" when local management is switched off, which is the default. */
async function get<T>(path: string): Promise<T | "off" | "unavailable"> {
  try {
    return (await (await callApi(`/price-alerts${path}`, { headers: HEADERS })).json()) as T;
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return "off";
    console.error("failed to load price alerts", error);
    return "unavailable";
  }
}

export async function getPriceAlerts(): Promise<PriceAlert[] | "off" | "unavailable"> {
  const body = await get<{ items: PriceAlert[] }>("");
  return typeof body === "string" ? body : body.items;
}

/** The number for the menu. Null hides the menu entry. */
export async function countUnseenAlerts(): Promise<number | null> {
  const body = await get<{ count: number }>("/unseen");
  return typeof body === "string" ? null : body.count;
}

/** Returns false when the product, option or notification is gone. */
export async function changeAlerts(
  method: "PUT" | "POST" | "DELETE",
  path: string,
  body?: object,
): Promise<boolean> {
  try {
    await callApi(`/price-alerts${path}`, {
      method,
      headers: HEADERS,
      body: body && JSON.stringify(body),
    });
    return true;
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return false;
    throw error;
  }
}
