import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";

import { ActionForm } from "@/components/action-form";
import { getClubs } from "@/lib/clubs-api";
import { field, panel, primary } from "@/lib/ui";

import { createClub } from "./actions";

export const metadata: Metadata = { title: "동호회" };

export default async function ClubsPage() {
  await connection();
  const clubs = await getClubs();
  if (clubs === "off") notFound();
  return (
    <div className="mx-auto max-w-5xl px-5 py-8">
      <h1 className="text-3xl font-extrabold">동호회</h1>
      <p className="mt-2 text-muted">
        회원 명단은 이 컴퓨터의 데이터베이스에만 저장돼요. 다른 사이트로 보내지 않아요.
      </p>
      {clubs === "unavailable" ? (
        <p role="alert" className={`mt-6 ${panel}`}>
          동호회를 불러오지 못했어요. 잠시 후 새로고침해 주세요.
        </p>
      ) : (
        <>
          {clubs.length > 0 && (
            <ul className="mt-6 divide-y divide-line rounded-xl border border-line bg-white">
              {clubs.map((club) => (
                <li key={club.id} className="relative px-5 py-4 hover:bg-canvas/60">
                  <h2 className="text-xl font-bold">
                    <Link href={`/clubs/${club.id}`} className="after:absolute after:inset-0">
                      {club.name}
                    </Link>
                  </h2>
                  <p className="text-muted">
                    회원 {club.member_count}명, 모임 {club.session_count}번
                  </p>
                </li>
              ))}
            </ul>
          )}
          <section aria-labelledby="new" className={`mt-6 ${panel}`}>
            <h2 id="new" className="text-xl font-bold">
              {clubs.length === 0 ? "첫 동호회 만들기" : "동호회 더 만들기"}
            </h2>
            <div className="mt-3">
              <ActionForm action={createClub} className="flex flex-wrap items-end gap-3">
                <label className="min-w-0 flex-1 basis-56">
                  <span className="block font-bold">이름</span>
                  <input
                    name="name"
                    required
                    maxLength={60}
                    autoComplete="off"
                    className={`mt-1 w-full ${field}`}
                  />
                </label>
                <button className={primary}>만들기</button>
              </ActionForm>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
