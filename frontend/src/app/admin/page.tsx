import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import type { ReactNode } from "react";

import {
  type AdminSource,
  type CandidateTournament,
  type CollectionRun,
  getAdminData,
  type MergeCandidate,
} from "@/lib/admin";
import { formatDateTime, formatRange } from "@/lib/dates";

import { ManageForm } from "./manage-form";

export const metadata: Metadata = { title: "관리" };

const RUN_STATUS: Record<CollectionRun["status"], string> = {
  RUNNING: "가져오는 중",
  SUCCEEDED: "성공",
  PARTIAL: "일부 실패",
  FAILED: "실패",
  SKIPPED: "건너뜀",
};

const POLICY: Record<AdminSource["policy_status"], string> = {
  NOT_CHECKED: "허가 확인 전",
  REQUESTED: "허가 요청함",
  APPROVED: "허가받음",
  REJECTED: "거절됨",
  EXPIRED: "허가 만료",
};

function sourceKind(source: AdminSource): string {
  if (source.code.startsWith("demo")) return "가상 데이터";
  return source.code === "manual" ? "내가 등록한 대회" : POLICY[source.policy_status];
}

const primary = "rounded-lg bg-navy px-4 py-2.5 font-bold text-white";
const secondary = "rounded-lg border border-line bg-white px-4 py-2.5 font-bold hover:border-court";
const panel = "rounded-xl border border-line bg-white";

function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section aria-labelledby={id}>
      <h2 id={id} className="mb-4 text-2xl font-bold">
        {title}
      </h2>
      {children}
    </section>
  );
}

const COMPARED: [label: string, value: (tournament: CandidateTournament) => string | null][] = [
  ["출처", (t) => t.sources.join(", ")],
  ["대회 날짜", (t) => formatRange(t.start_date, t.end_date)],
  [
    "접수 기간",
    (t) =>
      t.registration_open_on && t.registration_close_on
        ? formatRange(t.registration_open_on, t.registration_close_on)
        : null,
  ],
  ["대회 취소", (t) => (t.status_override === "CANCELLED" ? "취소됨" : "취소 소식 없음")],
  ["지역", (t) => t.region],
  ["장소", (t) => t.venue],
  ["주최", (t) => t.organizer],
  ["종목 수", (t) => (t.division_count ? `${t.division_count}개` : null)],
];

function Candidate({ candidate }: { candidate: MergeCandidate }) {
  const { id, tournaments } = candidate;
  return (
    <li className={`${panel} p-4 sm:p-5`}>
      <ManageForm>
        <p className="text-muted">
          이름이 {candidate.title_similarity}% 비슷하고{" "}
          {candidate.same_venue ? "장소가 같아요." : "날짜가 겹쳐요."}
        </p>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full min-w-xl table-fixed text-left">
            <thead>
              <tr className="align-top">
                <td className="w-24" />
                {tournaments.map((tournament) => (
                  <th key={tournament.id} scope="col" className="py-2 pr-4">
                    <Link href={`/tournaments/${tournament.id}`} className="underline">
                      {tournament.title}
                    </Link>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {COMPARED.map(([label, read]) => {
                const values = tournaments.map(read);
                const differs = label !== "출처" && values[0] !== values[1];
                return (
                  <tr key={label} className="border-t border-line align-top">
                    <th scope="row" className="py-2 font-normal text-muted">
                      {label}
                    </th>
                    {values.map((value, index) => (
                      <td
                        key={tournaments[index]?.id}
                        className={`py-2 pr-4 ${differs ? "font-bold" : ""}`}
                      >
                        {value ?? "미확인"}
                      </td>
                    ))}
                  </tr>
                );
              })}
              <tr className="border-t border-line align-top">
                <td />
                {tournaments.map((tournament) => (
                  <td key={tournament.id} className="py-3 pr-4">
                    <button
                      name="do"
                      value={`approve/${id}/${tournament.id}`}
                      aria-label={`합치고 ${tournament.sources.join(", ")} 정보 보여주기`}
                      className={primary}
                    >
                      합치고 이 정보 보여주기
                    </button>
                  </td>
                ))}
              </tr>
            </tbody>
          </table>
        </div>
        <button name="do" value={`reject/${id}`} className={secondary}>
          서로 다른 대회예요
        </button>
      </ManageForm>
    </li>
  );
}

function Decided({ candidates, result }: { candidates: MergeCandidate[]; result: string }) {
  return candidates.map(({ id, tournaments }) => (
    <li key={id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
      <div>
        <strong>{result}</strong>
        {tournaments.map((tournament) => (
          <span key={tournament.id} className="block text-muted">
            {tournament.title} ({tournament.sources.join(", ")})
          </span>
        ))}
      </div>
      <ManageForm>
        <button name="do" value={`reopen/${id}`} className={secondary}>
          되돌리기
        </button>
      </ManageForm>
    </li>
  ));
}

export default async function AdminPage() {
  await connection();
  const data = await getAdminData();
  if (!data) notFound();
  const { sources, runs, pending, approved, rejected } = data;

  return (
    <div className="mx-auto max-w-5xl space-y-12 px-5 py-8">
      <header>
        <h1 className="text-3xl font-extrabold">관리</h1>
        <p className="mt-2 text-muted">로그인이 없는 개발용 화면이라 내 컴퓨터에서만 켜세요.</p>
        <Link href="/admin/tournaments" className={`${primary} mt-5 inline-block`}>
          대회 직접 등록
        </Link>
      </header>

      <Section id="candidates" title={`같은 대회인지 확인 (${pending.length})`}>
        {pending.length === 0 ? (
          <p className={`${panel} p-5`}>확인할 대회가 없어요.</p>
        ) : (
          <ul className="space-y-4">
            {pending.map((candidate) => (
              <Candidate key={candidate.id} candidate={candidate} />
            ))}
          </ul>
        )}
      </Section>

      {approved.length + rejected.length > 0 && (
        <Section id="decided" title="결정한 내용">
          <ul className={`${panel} divide-y divide-line`}>
            <Decided candidates={approved} result="합쳤어요" />
            <Decided candidates={rejected} result="서로 다른 대회예요" />
          </ul>
        </Section>
      )}

      <Section id="sources" title="출처">
        <ul className={`${panel} divide-y divide-line`}>
          {sources.map((source) => (
            <li
              key={source.code}
              className="flex flex-wrap items-center justify-between gap-3 px-4 py-3"
            >
              <div>
                <strong>{source.name}</strong>
                <span className="block text-sm text-muted">
                  {sourceKind(source)}
                  {source.last_success_at &&
                    `, ${formatDateTime(source.last_success_at)}에 마지막으로 가져옴`}
                </span>
              </div>
              {source.can_collect && (
                <ManageForm>
                  <button
                    name="do"
                    value={`collect/${source.code}`}
                    aria-label={`${source.name} 다시 가져오기`}
                    className={secondary}
                  >
                    다시 가져오기
                  </button>
                </ManageForm>
              )}
            </li>
          ))}
        </ul>
      </Section>

      <Section id="runs" title="가져온 기록">
        {runs.length === 0 ? (
          <p className={`${panel} p-5`}>아직 가져온 적이 없어요.</p>
        ) : (
          <div className={`${panel} overflow-x-auto`}>
            <table className="w-full min-w-2xl text-left">
              <thead className="text-sm text-muted">
                <tr>
                  {["시각", "출처", "결과", "새 대회", "바뀜", "그대로", "실패"].map((label) => (
                    <th key={label} scope="col" className="px-4 py-3">
                      {label}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {runs.map((run) => (
                  <tr key={run.id} className="border-t border-line tabular-nums">
                    <td className="px-4 py-2.5">{formatDateTime(run.started_at)}</td>
                    <td className="px-4 py-2.5">{run.source_name}</td>
                    <td className="px-4 py-2.5 font-bold">{RUN_STATUS[run.status]}</td>
                    <td className="px-4 py-2.5">{run.created}</td>
                    <td className="px-4 py-2.5">{run.updated}</td>
                    <td className="px-4 py-2.5">{run.unchanged}</td>
                    <td className="px-4 py-2.5">{run.failed}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Section>
    </div>
  );
}
