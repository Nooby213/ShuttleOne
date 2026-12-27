import type { Region } from "@/lib/api";

export function RegionList({ regions }: { regions: Region[] | null }) {
  if (regions === null) {
    return (
      <p role="alert" className="rounded-xl border border-line bg-white p-5">
        지역 정보를 불러오지 못했어요. 잠시 후 새로고침해 주세요.
      </p>
    );
  }
  if (regions.length === 0) {
    return <p className="rounded-xl border border-line bg-white p-5">아직 등록된 지역이 없어요.</p>;
  }
  return (
    <ul className="grid grid-cols-4 gap-2 sm:grid-cols-8">
      {regions.map((region) => (
        <li
          key={region.code}
          className="rounded-lg border border-line bg-white py-3 text-center text-sm font-semibold"
        >
          <abbr title={region.name} className="no-underline">
            {region.short_name}
          </abbr>
        </li>
      ))}
    </ul>
  );
}
