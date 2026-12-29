import { beforeEach, expect, test, vi } from "vitest";

import { createSession, isSignedIn, safePath, SESSION_SECONDS } from "./session";

const NOW = Date.UTC(2027, 0, 1);

beforeEach(() => vi.stubEnv("SHUTTLEONE_PASSWORD", "correct horse battery"));

test("only the right password opens a session, until it expires", () => {
  expect(createSession("wrong", NOW)).toBeNull();
  const session = createSession("correct horse battery", NOW) ?? "";
  expect(isSignedIn(session, NOW)).toBe(true);
  expect(isSignedIn(session, NOW + SESSION_SECONDS * 1000)).toBe(false);
});

test("a session cannot be extended, made up or kept after a password change", () => {
  const session = createSession("correct horse battery", NOW) ?? "";
  const [expires, signature] = session.split(".");
  expect(isSignedIn(`${Number(expires) + 1}.${signature}`, NOW)).toBe(false);
  for (const cookie of [undefined, "", ".", `${expires}.`, `${expires}.${"A".repeat(43)}`]) {
    expect(isSignedIn(cookie, NOW)).toBe(false);
  }
  vi.stubEnv("SHUTTLEONE_PASSWORD", "another long password");
  expect(isSignedIn(session, NOW)).toBe(false);
});

test("without a password there is no login", () => {
  vi.stubEnv("SHUTTLEONE_PASSWORD", "");
  expect(isSignedIn(undefined)).toBe(true);
  expect(createSession("")).toBeNull();
});

test.each([
  ["/draws/1?club=a%20b", "/draws/1?club=a%20b"],
  ["//evil.test", "/"],
  ["/\\evil.test", "/"],
  ["/\t/evil.test", "/"],
  ["/.//evil.test", "/"],
  ["https://evil.test", "/"],
  [null, "/"],
])("after the login %s leads to %s", (given, expected) => {
  expect(safePath(given)).toBe(expected);
});
