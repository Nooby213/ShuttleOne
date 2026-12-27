import "server-only";

export type Region = { code: string; name: string; short_name: string };
export type DataMode = "demo" | "live";

const TIMEOUT_MS = 3000;

async function getJson(path: string): Promise<unknown> {
  const baseUrl = process.env.API_BASE_URL ?? "http://localhost:8000";
  const response = await fetch(`${baseUrl}/api/v1${path}`, {
    cache: "no-store",
    signal: AbortSignal.timeout(TIMEOUT_MS),
  });
  if (!response.ok) throw new Error(`API ${path} responded ${response.status}`);
  return response.json();
}

/** Returns null when the API is unavailable, so a page can say so instead of failing. */
export async function getRegions(): Promise<Region[] | null> {
  try {
    const body = (await getJson("/regions")) as { items: Region[] };
    return body.items;
  } catch (error) {
    console.error("failed to load regions", error);
    return null;
  }
}

/** Falls back to "demo", so the demo label can never disappear because of an outage. */
export async function getDataMode(): Promise<DataMode> {
  try {
    const body = (await getJson("/meta")) as { data_mode?: unknown };
    return body.data_mode === "live" ? "live" : "demo";
  } catch (error) {
    console.error("failed to load data mode", error);
    return "demo";
  }
}
