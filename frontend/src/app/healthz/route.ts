/**
 * For the host's health check, without a login: the web server answers and reaches the API. It does
 * not ask the database, because constant checks would keep a hosted one from pausing.
 */
export async function GET() {
  const baseUrl = process.env.API_BASE_URL ?? "http://localhost:8000";
  try {
    const { ok } = await fetch(`${baseUrl}/api/v1/health`, {
      cache: "no-store",
      signal: AbortSignal.timeout(5000),
    });
    return new Response(null, { status: ok ? 204 : 503 });
  } catch {
    return new Response(null, { status: 503 });
  }
}
