import { beforeEach, expect, test, vi } from "vitest";

import { getDataMode, getRegions } from "./api";

const fetchMock = vi.fn<typeof fetch>();

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
  vi.stubEnv("API_BASE_URL", "http://api.test");
  vi.spyOn(console, "error").mockImplementation(() => {});
});

test("loads regions from the configured API", async () => {
  const seoul = { code: "seoul", name: "서울특별시", short_name: "서울" };
  fetchMock.mockResolvedValue(Response.json({ items: [seoul] }));

  expect(await getRegions()).toEqual([seoul]);
  expect(fetchMock.mock.calls[0]?.[0]).toBe("http://api.test/api/v1/regions");
});

test("reports unavailable regions as null, not as an empty list", async () => {
  fetchMock.mockResolvedValue(new Response(null, { status: 503 }));
  expect(await getRegions()).toBeNull();
});

test.each([
  ["live", Response.json({ data_mode: "live" }), "live"],
  ["demo", Response.json({ data_mode: "demo" }), "demo"],
  ["an unknown value", Response.json({}), "demo"],
  ["a server error", new Response(null, { status: 500 }), "demo"],
])("data mode for %s is safe", async (_, response, expected) => {
  fetchMock.mockResolvedValue(response);
  expect(await getDataMode()).toBe(expected);
});

test("keeps the demo label when the API cannot be reached", async () => {
  fetchMock.mockRejectedValue(new TypeError("fetch failed"));
  expect(await getDataMode()).toBe("demo");
});
