import "server-only";

import { createHmac, scryptSync, timingSafeEqual } from "node:crypto";
import { cookies } from "next/headers";

/**
 * The login of a private site: one owner, one password (SHUTTLEONE_PASSWORD). Without the variable
 * there is no login, as on a developer's machine. The container refuses to start without it.
 */
export const SESSION_COOKIE = "__Host-session";
export const SESSION_SECONDS = 180 * 24 * 60 * 60;

let cached: { password: string; key: Buffer } | undefined;

/** Slow on purpose, so a stolen cookie does not help to guess the password. */
const derive = (password: string) => scryptSync(password, "shuttleone-session-v1", 32);

/** Changing the password changes the key, which signs every device out. */
function sessionKey(): Buffer | null {
  const password = process.env.SHUTTLEONE_PASSWORD;
  if (!password) return null;
  if (cached?.password !== password) cached = { password, key: derive(password) };
  return cached.key;
}

const sign = (key: Buffer, expires: string) =>
  createHmac("sha256", key).update(`session.${expires}`).digest();

/** Returns a cookie value for the right password, otherwise null. */
export function createSession(password: string, now = Date.now()): string | null {
  const key = sessionKey();
  if (!key || !timingSafeEqual(derive(password), key)) return null;
  const expires = String(Math.floor(now / 1000) + SESSION_SECONDS);
  return `${expires}.${sign(key, expires).toString("base64url")}`;
}

export function isSignedIn(cookie: string | undefined, now = Date.now()): boolean {
  const key = sessionKey();
  if (!key) return true;
  const [, expires, signature] = /^(\d{1,12})\.([\w-]{43})$/.exec(cookie ?? "") ?? [];
  if (!expires || !signature || Number(expires) * 1000 <= now) return false;
  const given = Buffer.from(signature, "base64url");
  const expected = sign(key, expires);
  return given.length === expected.length && timingSafeEqual(given, expected);
}

/** A second check next to the data, in case a request ever gets past proxy.ts. */
export async function requireSession(): Promise<void> {
  if (!process.env.SHUTTLEONE_PASSWORD) return;
  if (!isSignedIn((await cookies()).get(SESSION_COOKIE)?.value)) throw new Error("not signed in");
}

/** Only a path on this site, so a crafted login link cannot lead somewhere else. */
export function safePath(value: unknown): string {
  if (typeof value !== "string" || !value.startsWith("/")) return "/";
  const base = "http://site.invalid";
  const url = URL.parse(value, base);
  return url?.origin === base && !url.pathname.startsWith("//") ? url.pathname + url.search : "/";
}
