"use client";

export default function ErrorPage({ reset }: { reset: () => void }) {
  return (
    <div role="alert" className="mx-auto max-w-5xl px-5 py-20">
      <h1 className="text-3xl font-bold">화면을 표시하지 못했어요</h1>
      <p className="mt-3 text-muted">잠시 후 다시 시도해 주세요.</p>
      <button
        type="button"
        onClick={reset}
        className="mt-6 rounded-lg bg-navy px-5 py-3 font-bold text-white"
      >
        다시 시도
      </button>
    </div>
  );
}
