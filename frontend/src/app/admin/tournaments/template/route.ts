import { getTemplate } from "@/lib/admin";

export async function GET(): Promise<Response> {
  const content = await getTemplate();
  if (!content) return new Response(null, { status: 404 });
  const name = encodeURIComponent("셔틀원 대회 등록 양식.xlsx");
  return new Response(content, {
    headers: {
      "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
      "Content-Disposition": `attachment; filename="tournaments.xlsx"; filename*=UTF-8''${name}`,
      "Cache-Control": "no-store",
    },
  });
}
