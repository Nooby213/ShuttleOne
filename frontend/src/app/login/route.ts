import { createSession, safePath, SESSION_COOKIE, SESSION_SECONDS } from "@/lib/session";

const MAX_FAILURES = 10;
const WINDOW_MS = 10 * 60 * 1000;
const MAX_BODY = 4096;
/** Of everyone together: there is one owner, and devices that are signed in are not affected. */
let failures: number[] = [];

const escape = (text: string) =>
  text.replace(/[&<>"']/g, (character) => `&#${character.charCodeAt(0)};`);

/** Plain HTML instead of a page, so nothing of the site is rendered before the login. */
function form(next: string, message: string, status: number): Response {
  const html = `<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#101b2d">
<title>로그인 | 셔틀원</title>
<link rel="icon" href="/icon.svg">
<style>
body { margin: 0; min-height: 100dvh; display: grid; place-items: center; background: #101b2d; color: #fff; font-family: Pretendard, system-ui, sans-serif; }
main { box-sizing: border-box; width: 100%; max-width: 22rem; padding: 1.5rem; }
h1 { margin: 0 0 1.5rem; font-size: 1.75rem; }
label { display: block; margin-bottom: .5rem; font-weight: 700; }
input, button { box-sizing: border-box; width: 100%; padding: .875rem 1rem; border: 0; border-radius: .5rem; font: inherit; color: #101b2d; }
button { margin-top: .75rem; background: #40d6a0; font-weight: 700; }
:focus-visible { outline: 3px solid #f59e0b; outline-offset: 2px; }
p { margin: 1rem 0 0; font-weight: 700; color: #fbbf24; }
</style>
</head>
<body>
<main>
<h1>셔틀원</h1>
<form method="post" action="/login">
<input type="hidden" name="next" value="${escape(next)}">
<input type="text" name="username" value="shuttleone" autocomplete="username" hidden>
<label for="password">비밀번호</label>
<input id="password" name="password" type="password" autocomplete="current-password" maxlength="200" required autofocus>
<button type="submit">들어가기</button>
</form>
${message && `<p role="alert">${message}</p>`}
</main>
</body>
</html>`;
  return new Response(html, {
    status,
    headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store" },
  });
}

export function GET(request: Request) {
  return form(safePath(new URL(request.url).searchParams.get("next")), "", 200);
}

export async function POST(request: Request) {
  if (!(Number(request.headers.get("content-length")) <= MAX_BODY)) {
    return new Response(null, { status: 413 });
  }
  const data = await request.formData().catch(() => null);
  const next = safePath(data?.get("next"));
  const password = data?.get("password");

  const now = Date.now();
  failures = failures.filter((time) => now - time < WINDOW_MS);
  if (failures.length >= MAX_FAILURES) {
    return form(next, "여러 번 틀려서 잠시 막았어요. 10분 뒤에 다시 해 주세요.", 429);
  }
  const session = typeof password === "string" ? createSession(password, now) : null;
  if (!session) {
    failures.push(now);
    return form(next, "비밀번호가 맞지 않아요.", 401);
  }
  return new Response(null, {
    status: 303,
    headers: {
      Location: next,
      "Set-Cookie": `${SESSION_COOKIE}=${session}; Path=/; Max-Age=${SESSION_SECONDS}; HttpOnly; Secure; SameSite=Lax`,
    },
  });
}
