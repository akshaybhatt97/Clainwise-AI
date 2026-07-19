import type { ClaimStatus } from "../api/client";

export type ClaimFilter = "ALL" | ClaimStatus;

const filters: Array<{ label: string; value: ClaimFilter }> = [
  { label: "All", value: "ALL" },
  { label: "Pending", value: "PENDING" },
  { label: "Human Review Required", value: "HUMAN_REVIEW_REQUIRED" },
  { label: "Approved", value: "APPROVED" },
  { label: "Denied", value: "DENIED" },
  { label: "Adjusted", value: "ADJUSTED" },
];

type FilterTabsProps = {
  activeFilter: ClaimFilter;
  onChange: (filter: ClaimFilter) => void;
};

export function FilterTabs({ activeFilter, onChange }: FilterTabsProps) {
  return (
    <div className="flex flex-wrap gap-3">
      {filters.map((filter) => (
        <button
          key={filter.value}
          type="button"
          onClick={() => onChange(filter.value)}
          className={`rounded-md border px-4 py-2 text-sm font-medium transition ${
            activeFilter === filter.value
              ? "border-slate-300 bg-slate-900 text-white"
              : "border-slate-300 bg-white text-slate-600 hover:bg-slate-50"
          }`}
        >
          {filter.label}
        </button>
      ))}
    </div>
  );
}
