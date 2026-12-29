import { callApi } from "@/lib/api";

/** For the host's health check: the web server answers and reaches an API with a database. */
export async function GET() {
  try {
    await callApi("/health/ready");
    return new Response("ok");
  } catch {
    return new Response("unavailable", { status: 503 });
  }
}
