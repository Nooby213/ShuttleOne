import { beforeEach, expect, test, vi } from "vitest";

import { getAllTournaments, getDataMode, getRegions, getTournament } from "./api";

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

test("tells a missing tournament apart from an outage", async () => {
  const id = "0b0e7a52-0000-5000-8000-000000000001";
  expect(await getTournament("not-a-uuid")).toBe("not-found");
  expect(fetchMock).not.toHaveBeenCalled();

  fetchMock.mockResolvedValue(new Response(null, { status: 404 }));
  expect(await getTournament(id)).toBe("not-found");

  fetchMock.mockResolvedValue(new Response(null, { status: 503 }));
  expect(await getTournament(id)).toBe("unavailable");
});

test("collects a month across pages and says when it stopped early", async () => {
  fetchMock.mockResolvedValueOnce(Response.json({ items: [1], next_cursor: "n" }));
  fetchMock.mockResolvedValueOnce(Response.json({ items: [2], next_cursor: null }));
  expect(await getAllTournaments(new URLSearchParams())).toEqual({ items: [1, 2], complete: true });
  expect(String(fetchMock.mock.calls[1]?.[0])).toContain("cursor=n");

  fetchMock.mockImplementation(async () => Response.json({ items: [1], next_cursor: "n" }));
  expect((await getAllTournaments(new URLSearchParams()))?.complete).toBe(false);
});
