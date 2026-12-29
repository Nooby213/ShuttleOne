import { type NextRequest, NextResponse } from "next/server";

import { isSignedIn, SESSION_COOKIE } from "@/lib/session";

/** Both are route handlers without data. Pages stay closed, because a page also runs actions. */
const OPEN = new Set(["/login", "/healthz", "/icon.svg"]);

export function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  if (OPEN.has(pathname) || isSignedIn(request.cookies.get(SESSION_COOKIE)?.value)) {
    return NextResponse.next();
  }
  if (request.method !== "GET" && request.method !== "HEAD") {
    return new NextResponse("로그인이 필요해요.", { status: 401 });
  }
  const login = request.nextUrl.clone();
  login.pathname = "/login";
  login.search = new URLSearchParams({ next: pathname + search }).toString();
  return NextResponse.redirect(login, 303);
}

// Only the built scripts and styles, which are in the public repository anyway.
export const config = { matcher: "/((?!_next/static/).*)" };
