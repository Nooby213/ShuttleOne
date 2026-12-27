import Link from "next/link";

export default function NotFound() {
  return (
    <div className="mx-auto max-w-5xl px-5 py-20">
      <h1 className="text-3xl font-bold">페이지를 찾을 수 없어요</h1>
      <p className="mt-3 text-muted">주소가 바뀌었거나 아직 준비 중인 페이지예요.</p>
      <Link href="/" className="mt-6 inline-block font-bold text-court underline">
        홈으로 가기
      </Link>
    </div>
  );
}
