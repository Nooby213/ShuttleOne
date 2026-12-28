import { type Grade, GRADES } from "@/lib/clubs";
import { field } from "@/lib/ui";

export function GradeSelect({ defaultValue }: { defaultValue?: Grade | null }) {
  return (
    <select aria-label="급수" name="grade" defaultValue={defaultValue ?? ""} className={field}>
      <option value="">급수 없음</option>
      {Object.entries(GRADES).map(([value, label]) => (
        <option key={value} value={value}>
          {label}
        </option>
      ))}
    </select>
  );
}
